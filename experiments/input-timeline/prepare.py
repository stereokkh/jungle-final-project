"""영상 하나로 화면에 필요한 결과 세 가지를 만든다: 소리 시간표, 화면 글자, 고른 프레임.

이미 있는 결과는 건너뛴다. 모두 이 PC에서 돌고 유료 API는 부르지 않는다.
실행: python prepare.py 영상.mp4 [영상2.mp4 ...]   (peek-poc를 돌릴 수 있는 파이썬으로 실행한다)
"""

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from server import HERE, OUT, TYPES, Library, frame_dir, read_json

FRAME_WIDTH = 640


def shrink(folder: Path) -> None:
    from PIL import Image

    for path in folder.glob("[0-9]*.jpg"):
        if path.stem.endswith("_s"):
            continue
        with Image.open(path) as image:
            image.thumbnail((FRAME_WIDTH, FRAME_WIDTH))
            buffer = io.BytesIO()
            image.save(buffer, "JPEG", quality=88)
        path.write_bytes(buffer.getvalue())


def has_audio(video: Path) -> bool:
    import av

    with av.open(str(video)) as box:
        return bool(box.streams.audio)


def pick_frames(video: Path, peek: Path, weights: Path, interval: int, method: str, sound: bool) -> None:
    sys.path.insert(0, str(peek))
    from extract import Peek, extract

    (OUT / "frames").mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".work-", dir=OUT))  # 끝까지 됐을 때만 제자리로 옮긴다
    try:
        made = extract(video, work, interval, Peek(weights) if method == "peek" else None)
        shrink(work)
        info = {"video": video.name, "method": method, "interval": interval, "has_audio": sound,
                "duration": made["duration"],
                "frames": [{"name": f["name"], "time": f["time"]} for f in made["frames"]]}
        (work / "frames.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        place, old = frame_dir(video), work.with_name(work.name + "-old")
        if place.exists():
            place.rename(old)  # 누가 읽는 중이면 여기서 멈추고, 옛 결과는 그대로 남는다
        try:
            work.rename(place)
        except OSError:
            if old.exists():
                old.rename(place)
            raise
        shutil.rmtree(old, ignore_errors=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def keep_copy(video: Path) -> None:
    """복사하다 끊긴 파일이 진짜 영상처럼 남지 않게 한다."""
    folder = HERE / "videos"
    folder.mkdir(exist_ok=True)
    part = folder / (video.name + ".part")
    try:
        shutil.copy2(video, part)
        part.replace(folder / video.name)
    finally:
        part.unlink(missing_ok=True)


def clash(video: Path, library: Library) -> str | None:
    """소리와 글자 결과는 확장자를 뺀 이름으로 저장된다. 덮어쓰게 될 다른 영상의 이름을 준다."""
    for name in library.videos():
        if name != video.name and Path(name).stem.casefold() == video.stem.casefold():
            return name
    for folder, key in ((library.audio_dir, "file"), (library.ocr_dir, "video")):
        data = read_json(folder / f"{video.stem}.json")
        if data and data.get(key) != video.name:
            return data.get(key) or f"{video.stem}.json"
    return None


def run_together(name: str, steps: list[tuple]) -> list[str]:
    """서로의 결과를 쓰지 않는 작업들을 동시에 돌린다. 하나가 안 돼도 나머지는 뽑고, 뽑지 못한 것을 준다."""
    left, broken = [step for step, _ in steps], []
    with ThreadPoolExecutor(max(1, len(steps))) as pool:
        running = {pool.submit(make): step for step, make in steps}
        print(f"{name}: {', '.join(left)}", flush=True)
        for done in as_completed(running):
            left.remove(running[done])
            if error := done.exception():
                traceback.print_exception(error)
                broken.append(running[done])
            if left:
                print(f"{name}: {', '.join(left)}", flush=True)
    return broken


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("videos", nargs="+", type=Path)
    p.add_argument("--experiments", type=Path, default=HERE.parent)
    p.add_argument("--peek", type=Path, help="peek-poc 폴더 (기본: experiments/peek-poc)")
    p.add_argument("--weights", type=Path, default=Path(os.environ.get("PEEK_WEIGHTS", Path.home() / "Downloads")))
    p.add_argument("--interval", type=int, choices=(1, 2, 5, 10), default=2, help="몇 초마다 한 장")
    p.add_argument("--method", choices=("peek", "even"), default="peek", help="even은 PEEK 없이 일정하게")
    p.add_argument("--redo-frames", action="store_true", help="프레임을 다시 고른다")
    a = p.parse_args()
    experiments = a.experiments.resolve()
    peek = (a.peek or experiments / "peek-poc").resolve()
    library = Library(experiments, peek)
    python = experiments / "live-narration" / "small" / "claude" / ".venv" / "Scripts" / "python.exe"
    env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"}
    failed = []

    def run_tool(folder: str, script: str, video: Path) -> None:
        subprocess.run([python, script, video], cwd=experiments / folder, env=env, check=True, stdout=subprocess.DEVNULL)

    for video in (v.resolve() for v in a.videos):
        if not video.is_file() or video.suffix.lower() not in TYPES:
            p.error(f"영상이 아니거나 없는 파일입니다: {video}")
        known = library.videos().get(video.name)
        if known and not known.samefile(video) and known.stat().st_size != video.stat().st_size:
            p.error(f"이름이 같은 다른 영상이 있습니다. 이름을 바꿔 주세요: {known}")
        if other := clash(video, library):
            p.error(f"결과가 겹치는 다른 영상이 있습니다. {video.name}의 이름을 바꿔 주세요: {other}")
        if known is None:
            keep_copy(video)
        item = library.index()[video.name]
        sound = has_audio(video)
        steps = []
        if sound and not item["audio"]:
            steps.append(("소리", lambda: run_tool("audio-timeline", "timeline.py", video)))
        if not item["ocr"]:
            steps.append(("화면 글자", lambda: run_tool("screen-text", "screen_text.py", video)))
        if a.redo_frames or not item["frames"]:
            steps.append(("프레임", lambda: pick_frames(video, peek, a.weights, a.interval, a.method, sound)))
        broken = run_together(video.name, steps)
        if broken:
            failed.append(f"{video.name}: 뽑지 못한 것 - {', '.join(broken)}")
        else:
            print(f"{video.name}: 끝", flush=True)
    if failed:
        sys.exit("\n".join(failed))


if __name__ == "__main__":
    main()
