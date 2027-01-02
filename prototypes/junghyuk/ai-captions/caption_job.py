"""서버가 자막을 만들 때 부르는 입구. 영상 하나를 자막으로 바꾸고, 실패하면 다시 해 볼 것인지까지 알려 준다.

팀 작업 규칙(I4, docs/interfaces/ai-job.md)에서 처리하는 쪽만 맡는다. 작업을 가져오기, 세 번까지 다시 하기, 1분 쉬기, 저장하기는 작업 목록이 한다.

    got = run(영상 파일, "v_8f3k2m", "게임", beat=신호_보내기, log=비용_적기)
    first를 주면 자막이 처음 나왔을 때 first(자막)를 부르고, 이어서 다듬은 뒤 got["track"]으로 돌려준다.
    AWS를 쓰면 빨리 받아쓴 대사로 먼저 한 번(약 15초), 제대로 받아쓴 대사로 또 한 번(약 1분) first를 부른다. 앞의 것이 저장됐으면 뒤의 것은 저장하지 않게 first는 이미 있는 자막을 바꾸지 않아야 한다(worker.py의 replace=False). 보는 사람에게는 빠른 자막이 다듬은 자막으로 한 번만 바뀐다.
    better도 주면 얼굴 자리만 빼고 다 다듬었을 때 better(자막)를 부른다. 얼굴 자리는 [말하는 사람 옆]을 고른 사람에게만 쓰이는데 찾는 데는 가장 오래 걸려서(8분 영상에 80초, 2027-01-02) 나중에 붙인다.
    그래서 저장하는 쪽은 세 번 저장한다.
    AWS를 쓰면 대사를 기다리는 1분 동안 놀고 있는 CPU로, 다듬을 때 쓸 소리 모델(sure_sfx.py)을 미리 돌린다. 하는 일의 양은 같다.
    다듬기는 사투리 영상의 대사 다시 받아쓰기(dialect.py), 빠진 소리 더하기(sure_sfx.py, maybe_sfx.py, boil_sfx.py), 박수의 박자(clap_beats.py), 효과음의 움직임(word_motion.py)과 이름표, 가사, 번역(dialogue.py), 말하는 사람의 자리(speaker_spot.py)이고 1~3분 걸린다. 실패해도 처음 자막은 남는다.
    got["track"]이 있으면 저장하고, 없으면 got["error"]와 got["again"]을 보고 다시 하거나 failed로 바꾼다.

환경 변수: CAPTION_AI(bedrock이면 AWS만 쓴다. 이때 소리를 들어야 하는 dialect.py와 maybe_sfx.py는 건너뛴다), MEDIA_BUCKET(AWS가 받아쓸 소리를 잠깐 둘 S3), CAPTION_QUICK(빠른 첫 자막: on, off, 15 같은 분. 안 적으면 on), GEMINI_API_KEY(구글을 쓸 때의 키), CAPTION_DATA(잠깐 쓰는 폴더), CAPTION_MODEL(얌넷과 ATST-F 모델 폴더). 한 프로그램에서 한 번에 한 편만 만든다.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

import vod_captions as V
from dialogue import linger, within

G, D = V.G, V.D
PATIENCE = 600  # 다듬는 단계 하나를 기다리는 가장 긴 시간(초). 보통 1~3분이다
SPARE = 90  # Claude에게는 이만큼(초) 일찍 그만 묻는다. 마지막 답을 받고 만든 것을 적을 시간이다
NEED_EAR = {"dialect.py", "maybe_sfx.py"}  # 소리를 듣고 답하는 AI가 있어야 하는 단계. Bedrock의 Claude는 소리를 듣지 못해 건너뛴다
BEAT = 30  # 신호를 보내는 사이(초). I4의 값이다
# 관리자에게 보일 글. 키, 주소, 파일 위치 같은 서버 안쪽 정보는 넣지 않는다
SAY = {
    "no_audio": "소리가 없는 영상입니다.",
    "bad_video": "영상 파일을 읽을 수 없습니다.",
    "ai_daily_limit": "AI의 하루 사용 한도를 다 썼습니다. 한도가 찬 뒤에 다시 요청하세요.",
    "ai_unavailable": "AI가 응답하지 않았습니다.",
    "server_setup": "서버의 AI 설정이 잘못되었습니다.",
    "failed": "자막을 만들지 못했습니다.",
}


def polish(video: Path, out: Path, category: str | None = None) -> None:
    """만든 자막 파일을 그 자리에서 다듬는다. 얼굴 자리(speaker_spot.py)는 run이 따로 붙인다."""
    said, kind = G.DATA / f"{video.stem}.transcribe.json", category or ""
    steps(video, out, [["dialect.py", video, out, said], ["sure_sfx.py", video, out, kind], ["music_bars.py", video, out, kind], ["maybe_sfx.py", video, out, kind], ["boil_sfx.py", video, out, kind], ["clap_beats.py", video, out], ["word_motion.py", video, out], ["dialogue.py", video, out, said]])


def steps(video: Path, out: Path, todo: list[list]) -> None:
    """단계를 차례로 돌린다. 다른 프로세스에서 돌려야 끝난 뒤 램이 비워진다. 한쪽이 실패하면 그 단계만 빠진다."""
    bill = out.with_name(out.name + ".spent")  # 다듬으면서 AI를 부른 기록이다
    sound = out.with_name(f"{video.stem}.pcm")  # 처음 자막을 만들 때 꺼낸 소리. 단계마다 영상에서 다시 꺼내지 않는다
    for step in todo:
        if V.Q.A.ON and step[0] in NEED_EAR:
            continue
        env = os.environ | {"CAPTION_SPENT": str(bill), "CAPTION_UNTIL": str(time.time() + PATIENCE - SPARE)}  # bedrock.py의 late
        if sound.exists():
            env["CAPTION_SOUND"] = str(sound)  # gemini.py의 sound_file
        try:
            done = subprocess.run([sys.executable, "-X", "utf8", "-B", Path(__file__).with_name(step[0]), *step[1:]], capture_output=True, encoding="utf-8", errors="replace", timeout=PATIENCE, env=env)
            print(f"{step[0]}: {(done.stdout if not done.returncode else done.stderr).strip()[-300:]}", flush=True)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"{step[0]}을 끝내지 못함: {type(e).__name__}", flush=True)
    for line in bill.read_text(encoding="utf-8").splitlines() if G.log and bill.exists() else []:
        with suppress(ValueError):  # 적다가 꺼진 단계가 남긴 반쪽 줄
            G.log(*json.loads(line))
    bill.unlink(missing_ok=True)  # 다음에 부를 때 같은 비용을 두 번 적지 않게 지운다


def neat(track: dict) -> dict:
    """내보낼 모양으로 줄과 단어의 시각을 다듬는다"""
    linger([c for c in track["cues"] if c["cueType"] == "dialogue"])
    within(track["cues"])
    return track


def read(out: Path) -> dict:
    """내보낼 자막. 파일은 고치지 않는다. dialogue.py가 단어의 원래 시각으로 말한 사람을 찾기 때문이다."""
    return neat(json.loads(out.read_text(encoding="utf-8")))


def run(video: Path, video_id: str, category: str | None, beat: Callable[[], None] | None = None, log: Callable | None = None, first: Callable[[dict], None] | None = None, better: Callable[[dict], None] | None = None) -> dict:
    """{"track": 자막} 또는 {"error": {"code", "message"}, "again": 다시 해 볼 것인지, "why": 서버 기록에만 남길 까닭}. 오류를 밖으로 던지지 않는다."""
    done = threading.Event()

    def pulse() -> None:
        while not done.wait(BEAT):
            try:
                beat()
            except Exception as e:  # noqa: BLE001  신호 한 번이 실패해도 다음 것을 보낸다. 2분 동안 없으면 작업 목록이 알아챈다
                print(f"신호를 보내지 못함: {type(e).__name__}", flush=True)

    if beat:
        threading.Thread(target=pulse, daemon=True).start()
    keep, meal, early = (D.SOUNDS, D.AFTER, D.W.SOON, G.log), [], []

    def swift(sound: Path, *a, **k) -> dict:
        got = V.swift(sound, *a, **k)
        meal.append(got.get("meal", False))
        if first and V.Q.A.ON and not meal[-1] and V.Q.rule_of(category).sounds:  # 대사를 기다리는 동안 다듬을 때 쓸 소리를 미리 듣는다. 기다려 주지 않으므로 첫 자막은 늦어지지 않는다
            early.append(subprocess.Popen([sys.executable, "-X", "utf8", "-B", Path(__file__).with_name("sure_sfx.py"), "--hear", sound], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        return got

    def soon(words: list[dict]) -> None:
        first(neat(D.join(D.talk(video_id, D.W.smooth(words)), [])))

    D.SOUNDS, D.AFTER, D.W.SOON, G.log = swift, V.finish, soon if first else None, log
    try:
        G.DATA.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=G.DATA) as folder:
            out = Path(folder, "track.json")
            try:
                D.make({"id": video_id, "video": str(video), "out": str(out), "category": category, "sound": str(Path(folder, f"{video.stem}.pcm"))})
                if first:
                    first(read(out))
                    for one in early:
                        try:
                            one.wait(PATIENCE)
                        except subprocess.TimeoutExpired:
                            one.kill()  # 다듬을 때 처음부터 듣는다. 둘이 같이 듣지 않게 끈다
                        if one.returncode != 0:
                            print("소리를 미리 듣지 못해 다듬을 때 들음", flush=True)
                    polish(video, out, "요리" if any(meal) else category)  # 먹방으로 보이면 다듬을 때도 대사만 낸다. 요리와 같은 규칙이다
                    if better:
                        better(read(out))
                    steps(video, out, [["speaker_spot.py", video, out]])
            finally:
                for one in early:  # 받아쓰기가 실패했으면 더 듣지 않는다. 이미 끝났으면 아무 일도 없다
                    one.kill()
                    one.wait()
            return {"track": read(out)}
    except G.Stop as e:
        return {"error": {"code": e.code, "message": SAY.get(e.code, SAY["failed"])}, "again": e.again, "why": str(e)}
    except (Exception, SystemExit) as e:  # noqa: BLE001  무엇이 나도 처리하는 서버는 꺼지지 않아야 한다
        return {"error": {"code": "failed", "message": SAY["failed"]}, "again": True, "why": f"{type(e).__name__}: {e}"}
    finally:
        done.set()
        D.SOUNDS, D.AFTER, D.W.SOON, G.log = keep
