"""영상 하나를 넣으면 화면 글자, 말·소리를 뽑고 build.py로 VLM에 보낼 묶음까지 만든다. 유료 API는 부르지 않는다.

사용법: ..\\live-narration\\small\\claude\\.venv\\Scripts\\python prepare.py 영상.mp4 --name 이름 [--every 2]
이미 뽑은 글자·말은 다시 뽑지 않는다. 진행 상황은 한 줄에 하나씩 "단계: ..."로 적는다.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent
LISTEN = EXPERIMENTS / "live-narration" / "small" / "claude" / ".venv" / "Scripts" / "python.exe"  # 글자와 말
LOOK = EXPERIMENTS / "yolo-world" / ".venv" / "Scripts" / "python.exe"  # 물건과 막대


def say(text):
    print(f"단계: {text}", flush=True)


def check(video):
    """(화면이 있나, 소리가 있나)"""
    import av

    try:
        with av.open(str(video)) as box:
            return bool(box.streams.video) and next(box.decode(video=0), None) is not None, bool(box.streams.audio)
    except av.FFmpegError:
        return False, False


def run(command, cwd):
    """다른 실험의 프로그램을 돌린다. 실패하면 마지막 줄을 까닭으로 준다."""
    done = subprocess.run([str(c) for c in command], cwd=cwd, env={**os.environ, "PYTHONUTF8": "1"},
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if done.returncode:
        text = done.stderr.decode("utf-8", "replace")
        print(text, file=sys.stderr, flush=True)
        raise RuntimeError(next((x.strip() for x in reversed(text.splitlines()) if x.strip()), "까닭을 남기지 않고 멈췄습니다."))


def read_texts(video, target):
    # 두 프로그램 모두 영상 이름으로 저장하므로, 빈 폴더에 만들게 한 뒤 끝까지 됐을 때만 제자리로 옮긴다
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        run([LISTEN, "screen_text.py", video, "--out", work], EXPERIMENTS / "screen-text")
        (Path(work) / f"{video.stem}.json").replace(target)


def read_sounds(video, target):
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        made = Path(work) / "audio.json"
        run([LISTEN, "timeline.py", video, "--language", "ko", "-o", made], EXPERIMENTS / "audio-timeline")
        made.replace(target)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ask = argparse.ArgumentParser(description=__doc__)
    ask.add_argument("video", type=Path)
    ask.add_argument("--name", required=True)
    ask.add_argument("--every", type=float, default=2.0)
    ask = ask.parse_args()
    video = ask.video.resolve()
    if not video.is_file():
        raise SystemExit("영상 파일이 없습니다.")
    picture, sound = check(video)
    if not picture:
        raise SystemExit("화면을 읽을 수 없는 파일입니다. 깨졌거나 영상이 아닙니다.")

    parts = HERE / "parts" / ask.name
    parts.mkdir(parents=True, exist_ok=True)
    texts, sounds = parts / "texts.json", parts / "sounds.json"
    if not sound:
        sounds.write_text(json.dumps({"timeline": [], "speaker_turns": []}), encoding="utf-8")
    steps = [(label, make, target) for label, make, target in (
        ("화면 글자 읽기", read_texts, texts), ("말과 소리 듣기", read_sounds, sounds)) if not target.exists()]
    left = [label for label, _, _ in steps]
    with ThreadPoolExecutor(2) as pool:  # 서로의 결과를 쓰지 않으므로 함께 돌린다
        running = {pool.submit(make, video, target): label for label, make, target in steps}
        if left:
            say(" + ".join(left))
        for done in as_completed(running):
            left.remove(running[done])
            if done.exception():
                raise SystemExit(f"{running[done]}에 실패했습니다: {done.exception()}")
            if left:
                say(" + ".join(left))

    say("물건·체력바·버프바 보고 묶기")
    # build.py의 마지막 오류 줄이 그대로 이 프로그램의 오류가 된다
    raise SystemExit(subprocess.run(
        [str(LOOK), "build.py", str(video), f"--name={ask.name}", "--texts", str(texts), "--audio", str(sounds),
         "--every", str(ask.every)], cwd=HERE, env={**os.environ, "PYTHONUTF8": "1"}, stdin=subprocess.DEVNULL).returncode)


if __name__ == "__main__":
    main()
