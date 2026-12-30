"""영상 하나를 넣으면 화면 글자, 말·소리를 뽑고 build.py로 VLM에 보낼 묶음까지 만든다. VLM=gemini가 아니면 유료 API는 부르지 않는다.

사용법: ..\\live-narration\\small\\claude\\.venv\\Scripts\\python prepare.py 영상.mp4 --name 이름 [--every 2]
이미 뽑은 글자·말은 다시 뽑지 않는다. 진행 상황은 한 줄에 하나씩 "단계: ..."로 적는다.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
from pathlib import Path

from common import kill

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent
LISTEN = EXPERIMENTS / "live-narration" / "small" / "claude" / ".venv" / "Scripts" / "python.exe"  # 글자와 말
LOOK = EXPERIMENTS / "yolo-world" / ".venv" / "Scripts" / "python.exe"  # 물건과 막대
RUNNING = []


class Stopped(Exception):
    """함께 돌던 것이 실패해서 끝낸 것. 까닭은 먼저 실패한 쪽이 알린다."""


def say(text):
    print(f"단계: {text}", flush=True)


def check(video):
    """(화면이 있나, 소리가 있나, 소리가 몇 초 늦게 시작하나)"""
    import av

    try:
        with av.open(str(video)) as box:
            late = 0.0
            if box.streams.audio and (first := box.streams.audio[0]).start_time is not None:
                late = float(first.start_time * first.time_base) - (box.start_time or 0) / av.time_base
            return bool(box.streams.video) and next(box.decode(video=0), None) is not None, bool(box.streams.audio), late
    except av.FFmpegError:
        return False, False, 0.0


def run(command, cwd):
    """다른 실험의 프로그램을 돌린다. 하나가 실패하면 함께 돌던 것도 끝낸다."""
    one = subprocess.Popen([str(c) for c in command], cwd=cwd, env={**os.environ, "PYTHONUTF8": "1"},
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    RUNNING.append(one)
    text = one.communicate()[1].decode("utf-8", "replace")
    if one.returncode:
        if one not in RUNNING:
            raise Stopped
        others, RUNNING[:] = [r for r in RUNNING if r is not one], []
        for other in others:
            kill(other)
        print(text, file=sys.stderr, flush=True)  # 자세한 까닭은 서버 창에 남긴다
        raise RuntimeError


def read_texts(video, target, custom=None):
    # 두 프로그램 모두 영상 이름으로 저장하므로, 빈 폴더에 만들게 한 뒤 끝까지 됐을 때만 제자리로 옮긴다
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        if custom:
            made = Path(work) / "texts.json"
            run([LISTEN, "reader.py", video, "--custom", json.dumps(custom), "--out", made], HERE)
            made.replace(target)
            return
        run([LISTEN, "screen_text.py", video, "--out", work], EXPERIMENTS / "screen-text")
        (Path(work) / f"{video.stem}.json").replace(target)


def shift(found, late):
    """timeline.py는 소리가 0초에 시작한다고 보므로, 늦게 시작한 만큼 시각을 민다."""
    for x in [*found["timeline"], *found.get("speaker_turns", [])]:
        x["start"], x["end"] = round(x["start"] + late, 2), round(x["end"] + late, 2)
    return found


def read_sounds(video, target):
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        made = Path(work) / "audio.json"
        run([LISTEN, "timeline.py", video, "--language", "ko", "-o", made], EXPERIMENTS / "audio-timeline")
        if (late := check(video)[2]) > 0.05:
            found = shift(json.loads(made.read_text(encoding="utf-8")), late)
            made.write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
        made.replace(target)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ask = argparse.ArgumentParser(description=__doc__)
    ask.add_argument("video", type=Path)
    ask.add_argument("--name", required=True)
    ask.add_argument("--every", type=float, default=2.0)
    ask.add_argument("--custom", type=json.loads, help="탐지 범위 설정 하나(JSON). 모양은 custom.py에 있다")
    ask = ask.parse_args()
    video = ask.video.resolve()
    if not video.is_file():
        raise SystemExit("영상 파일이 없습니다.")
    picture, sound, _ = check(video)
    if not picture:
        raise SystemExit("화면을 읽을 수 없는 파일입니다. 깨졌거나 영상이 아닙니다.")

    parts = HERE / "parts" / ask.name
    parts.mkdir(parents=True, exist_ok=True)
    custom = ask.custom if ask.custom and ask.custom["ocr"] else None  # 글자 칸이 없으면 화면 전체를 읽는다
    mark = "-" + hashlib.sha256(json.dumps(custom["ocr"], sort_keys=True).encode()).hexdigest()[:12] if custom else ""
    texts, sounds = parts / f"texts{mark}.json", parts / "sounds.json"
    if not sound:
        sounds.write_text(json.dumps({"timeline": [], "speaker_turns": []}), encoding="utf-8")
    steps = [(label, make, target) for label, make, target in (
        ("화면 글자 읽기", partial(read_texts, custom=custom) if custom else read_texts, texts), ("말과 소리 듣기", read_sounds, sounds)) if not target.exists()]
    left = [label for label, _, _ in steps]
    with ThreadPoolExecutor(2) as pool:  # 서로의 결과를 쓰지 않으므로 함께 돌린다
        running = {pool.submit(make, video, target): label for label, make, target in steps}
        if left:
            say(" + ".join(left))
        for done in as_completed(running):
            left.remove(running[done])
            if done.exception():
                if isinstance(done.exception(), Stopped):
                    continue
                if not isinstance(done.exception(), RuntimeError):
                    raise done.exception()
                raise SystemExit(f"{running[done]}에 실패했습니다. 파일의 일부가 깨졌을 수 있으니 다시 저장해서 넣어 주세요. 자세한 까닭은 서버 창에 있습니다.")
            if left:
                say(" + ".join(left))

    say("물건·막대·픽셀 보고 묶기")
    # build.py의 마지막 오류 줄이 그대로 이 프로그램의 오류가 된다
    raise SystemExit(subprocess.run(
        [str(LOOK), "build.py", str(video), f"--name={ask.name}", "--texts", str(texts), "--audio", str(sounds),
         "--every", str(ask.every), *(["--custom", json.dumps(ask.custom)] if ask.custom else [])], cwd=HERE, env={**os.environ, "PYTHONUTF8": "1"}, stdin=subprocess.DEVNULL).returncode)


if __name__ == "__main__":
    main()
