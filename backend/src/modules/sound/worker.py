"""자막 작업을 하나씩 맡아 만들고 DB에 저장해요. 규칙은 docs/interfaces/ai-job.md예요.

python -m src.modules.sound.worker             작업을 기다리며 계속 돌아요
python -m src.modules.sound.worker add <영상 id>  그 영상의 작업을 줄 세워요
python -m src.modules.sound.worker check       DB, AWS 권한, 자막 코드가 됐는지만 봐요

API와 다른 컨테이너에서 돌아요(infra/captions). 자막 코드는 CAPTION_CODE 폴더에 있어요.
"""

import os
import shutil
import sys
import tempfile
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from zoneinfo import ZoneInfo

from src.config import settings
from src.db import connect
from src.modules.cost.log import log_ai_call
from src.modules.jobs import queue
from src.modules.live import replay_file
from src.modules.sound.load_captions import load
from src.modules.sound.sources import ALLOWED
from src.modules.upload.convert import aws

IDLE = 5  # 할 일이 없을 때 쉬는 시간(초)
LIMIT = "ai_daily_limit"  # 구글의 하루 한도를 다 썼다는 오류 이름
SETUP = "server_setup"  # AWS 권한(구글이면 키)이 없거나 막혔다는 오류 이름
# 고칠 때까지 쉬는 시간(초). 안 쉬면 남은 작업이 모두 실패해요.
# 고친 뒤 captions.sh on을 다시 하면 기다리지 않고 바로 이어서 해요.
FIXING = 3600
GOOGLE = ZoneInfo("America/Los_Angeles")  # 하루 한도는 이곳의 자정에 다시 차요
FAILED = {"code": "failed", "message": "자막을 만들지 못했습니다."}


def program():
    """자막을 만드는 코드. 시험에서는 부르지 않아요."""
    sys.path.insert(0, os.environ["CAPTION_CODE"])
    import caption_job

    return caption_job


def download(raw_key: str, to: Path) -> None:
    aws("s3").download_file(settings.media_bucket, raw_key, str(to))


def spent(video_id: str, job_key: str, model: str, usage: dict | None, ok: bool):
    usage = usage or {}
    if os.environ.get("CAPTION_AI") == "bedrock":  # captions.sh on. 돈이 들어요
        audio = "audio_ms" in usage
        log_ai_call(
            part="sound",
            provider="aws",
            model=model,
            unit="audio_ms" if audio else "token",
            input_amount=usage.get("audio_ms" if audio else "total_input_tokens"),
            output_amount=usage.get("total_output_tokens"),
            video_id=video_id,
            job_key=job_key,
            ok=ok,
        )
        return
    log_ai_call(
        part="sound",
        provider="google",
        model=model,
        unit="token",
        input_amount=usage.get("total_input_tokens"),
        output_amount=usage.get("total_output_tokens"),
        video_id=video_id,
        job_key=job_key,
        ok=ok,
        cost_usd=0,  # 결제를 연결하지 않은 키만 써요
    )


def until_refill(now: datetime) -> float:
    """하루 한도가 다시 찰 때까지 남은 시간(초). 바로 안 찰 수 있어 5분을 더해요."""
    here = now.astimezone(GOOGLE)
    refill = here.replace(hour=0, minute=5, second=0, microsecond=0)
    if refill <= here:
        refill += timedelta(days=1)
    # 서머타임이 바뀌는 날은 하루가 24시간이 아니라서 UTC로 바꿔서 빼요.
    return (refill.astimezone(UTC) - now).total_seconds()


def beat(job_key: str, worker_id: str) -> None:
    with connect() as conn:
        queue.heartbeat(conn, job_key, worker_id)


def show(
    name: str, replace: bool, video_id: str, job_key: str, worker_id: str, track: dict
) -> None:
    """작업이 끝나기 전에 지금까지 만든 자막을 저장해요. 오래 걸려도 바로 볼 수 있어요.

    처음 자막(replace=False)은 이미 있는 자막을 바꾸지 않아요. 다시 하는 작업이 전에
    다듬어 둔 자막을 되돌리면 안 돼요. 여기서 실패해도 다음 단계는 이어서 해요."""
    if not track["cues"]:  # 다듬으면서 소리가 더해질 수 있어요
        return
    try:
        with connect() as conn:
            if queue.heartbeat(conn, job_key, worker_id):  # 아직 내가 맡은 작업일 때만
                said = load(conn, video_id, track, replace=replace)
                print(job_key, f"{name}:", said, flush=True)
    except (Exception, SystemExit) as error:
        print(job_key, f"{name} 저장 못 함:", type(error).__name__, flush=True)


def make(run: Callable, video: dict, job_key: str, worker_id: str) -> dict:
    """영상을 받아 자막을 만들어요. 결과의 모양은 caption_job.run과 같아요."""
    with tempfile.TemporaryDirectory() as folder:
        # 자막 코드가 파일 이름을 영상 id로 써요.
        path = Path(folder, f"{video['video_id']}.mp4")
        if video["raw_key"]:
            download(video["raw_key"], path)
        else:  # 다시보기에는 원본 파일이 없고 조각만 있어요
            alive = partial(beat, job_key, worker_id)
            replay_file.join(video["playback_url"], path, alive)
        beat(job_key, worker_id)
        mine = (video["video_id"], job_key, worker_id)
        return run(
            path,
            video["video_id"],
            video["category"],
            beat=partial(beat, job_key, worker_id),
            log=partial(spent, video["video_id"], job_key),
            # 넘겨야 이름표와 번역까지 만들어요.
            first=partial(show, "처음 자막", False, *mine),
            # 얼굴 자리만 빼고 다 됐을 때예요. 그 자리는 1~2분 더 걸려서 나중에 붙여요.
            better=partial(show, "다듬은 자막", True, *mine),
        )


def work(run: Callable, worker_id: str) -> str | None:
    """작업 하나를 끝내고 결과를 알려 줘요: done, lost, 오류 이름. 없으면 None"""
    with connect() as conn:
        job = queue.claim(conn, "captions", worker_id, ALLOWED)
        if job is None:
            return None
        query = """SELECT video_id, category, raw_key, playback_url
                   FROM videos WHERE video_id = %s"""
        video = conn.execute(query, [job["video_id"]]).fetchone()
    key = job["job_key"]
    try:
        got = make(run, video, key, worker_id)
        if "track" in got:
            # 끝냄 표시와 저장을 함께 해요. 저장에 실패하면 끝냄도 취소돼요.
            with connect() as conn:
                if not queue.finish(conn, key, worker_id):
                    return "lost"
                print(key, load(conn, job["video_id"], got["track"], replace=True))
            return "done"
    except (Exception, SystemExit) as error:
        got = {"error": FAILED, "again": True, "why": f"{type(error).__name__}"}
    print(key, got["error"]["code"], got.get("why", ""), flush=True)
    with connect() as conn:
        if got["error"]["code"] in (LIMIT, SETUP):  # 영상 탓이 아니에요
            queue.put_back(conn, key, worker_id)
            return got["error"]["code"]
        queue.fail(conn, key, worker_id, **got["error"], retry=got["again"])
    return got["error"]["code"]


def waiting() -> bool:
    """맡을 자막 작업이 남았는지. 한도 때문에 돌려놓은 것도 들어가요."""
    query = f"""SELECT 1 FROM ai_jobs JOIN videos v USING (video_id)
                WHERE type = 'captions' AND ai_jobs.status = 'queued' AND {ALLOWED}
                LIMIT 1"""
    with connect() as conn:
        return conn.execute(query).fetchone() is not None


def clean(folder: Path) -> None:
    """만들면서 저장한 소리, 대사, AI의 답을 지워요."""
    for path in folder.iterdir():
        shutil.rmtree(path) if path.is_dir() else path.unlink()


def main(words: list[str]) -> None:
    if words[:1] == ["add"]:
        with connect() as conn:
            query = f"SELECT 1 FROM videos v WHERE video_id = %s AND {ALLOWED}"
            if not conn.execute(query, [words[1]]).fetchone():
                print("자막을 만들지 않는 영상이에요(sound/sources.py)")
                return
            job = queue.request(conn, words[1], "captions")
        print("줄 세웠어요" if job else "이미 있거나 소리가 없어요")
        return
    code = program()
    code.G.read_key()  # 구글 키가 없으면 작업을 맡기 전에 멈춰요
    if words == ["check"] and os.environ.get("CAPTION_AI") == "bedrock":
        # 권한이 없으면 여기서 멈춰서, 돌던 자막 프로그램이 그대로 남아요.
        code.V.Q.A.ready()
    with connect() as conn:
        conn.execute("SELECT 1 FROM caption_tracks, ai_jobs LIMIT 1")
    print("준비됐어요", flush=True)
    if words == ["check"]:
        return
    worker_id = str(uuid.uuid4())
    while True:
        try:
            result = work(code.run, worker_id)
            # 돌려놓은 영상이 저장한 답부터 이어서 하도록 다 끝난 뒤에 지워요.
            if result == "done" and not waiting():
                clean(code.G.DATA)
        except Exception as error:  # DB가 잠깐 끊겨도 계속 돌아요
            print("작업을 처리하지 못했어요:", type(error).__name__, flush=True)
            result = None
        if result is None:
            time.sleep(IDLE)
        elif result == LIMIT:
            time.sleep(until_refill(datetime.now(UTC)))
        elif result == SETUP:
            time.sleep(FIXING)


if __name__ == "__main__":
    main(sys.argv[1:])
