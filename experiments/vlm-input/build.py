"""영상을 처음부터 흘려보내며 VLM에 보낼 묶음을 out/<이름>/에 만든다. 환경변수 VLM=gemini일 때만 VLM을 부른다.

사용법: ..\\yolo-world\\.venv\\Scripts\\python build.py 영상.mp4 --name 이름 --texts 글자.json --audio 소리.json
        [--every 2] [--limit 8] [--start 초 --seconds 길이]
"""

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np

from bundle import Bundler
from common import DATA, frames, measure, save
from flow import DELAY, THINK
from vlm import TIMEOUT, teller


def heard(audio):
    """audio-timeline 결과를 (말, 소리, 목소리가 들린 구간)으로 나눈다."""
    speech, sounds = [], []
    for x in audio["timeline"]:
        if x["type"] == "speech":
            who = f"화자 {x['speaker']}" if x.get("speaker") else "화자 모름"
            speech.append({"start": x["start"], "end": x["end"], "who": who, "text": x["text"]})
        else:
            sounds.append({"start": x["start"], "end": x["end"], "text": ", ".join([x["label"], *x.get("also", [])]),
                           **{k: x[k] for k in ("group", "score") if k in x}})
    return speech, sounds, [{"start": x["start"], "end": x["end"]} for x in audio.get("speaker_turns", [])]


def clean(out):
    """전에 만든 같은 이름의 결과만 지운다. 묶음 수가 줄면 옛 묶음가 섞여 남기 때문이다."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.json").unlink(missing_ok=True)
    for old in out.iterdir():
        if old.is_dir() and old.name.isdecimal() and (old / "bundle.json").exists():
            shutil.rmtree(old)


def build(video, out, objects, pixels, texts, audio, every=2.0, limit=8, start=0.0, seconds=None, think=THINK, custom=None):
    duration, size = measure(video)
    if (wide := texts.get("width", size[0])) != size[0]:
        raise SystemExit(f"화면 글자를 뽑은 영상의 크기가 다릅니다: 가로 {wide}, 이 영상은 {size[0]}")
    stop = duration if seconds is None else min(duration, start + seconds)
    clean(out)
    bundler = Bundler(out, size, every, limit, start, think)
    # 구간만 볼 때는 그 구간에 걸친 것만 넣는다. 끝까지 볼 때는 영상 길이보다 조금 뒤에 적힌 것도 넣는다
    inside = lambda x: x["end"] > start and (seconds is None or x["start"] < stop)  # noqa: E731
    speech, sounds, voices = heard(audio)
    bundler.texts = [x for x in texts["texts"] if inside(x)]
    bundler.speech, bundler.sounds = [x for x in speech if inside(x)], [x for x in sounds if inside(x)]
    bundler.voices = [x for x in voices if inside(x)]

    told = teller(out)

    def ask(done):
        """파일은 급하지 않으므로 답을 받고 나서 다음으로 간다. 그래야 다음 묶음이 앞의 해설을 안다."""
        if told:
            told.ask(done)
            told.take(bundler, TIMEOUT + 2)

    took = {"read": [], "objects": [], "pixels": [], "bundle": []}
    begun = tick = time.perf_counter()

    def lap(name):
        nonlocal tick
        now = time.perf_counter()
        took[name].append((now - tick) * 1000)
        tick = now

    def keep(**more):
        """묶음이 끝날 때마다 적는다. 뒤에서 멈춰도 거기까지는 볼 수 있다."""
        index = {"video": str(Path(video).resolve()), "duration": round(duration, 2), "every": every, "delay": DELAY, "think": think,
                 "asked": sum(b["asked"] for b in bundler.buffers), **more, "custom": custom, "buffers": bundler.buffers}
        save(out / "index.json", index)
        return index

    def tell(b):
        state = f"요청, 글 {b['chars']:,}자" if b["asked"] else f"건너뜀({b['skip']})"
        print(f"{b['n']:03d}  {b['start']:.1f}~{b['end']:.1f}초  {b['cut']}  프레임 {b['frames']}장(더한 것 {b['extra']}, "
              f"못 넣은 것 {b['dropped']}, 넘어온 것 {b['carried']})  {state}", flush=True)
        # 사이트가 이 줄을 읽어 진행 상황으로 보여 준다
        print(f"단계: 물건·픽셀 보고 묶기 {min(100, round((b['sent'] - start) / (stop - start) * 100))}%", flush=True)

    for t, image in frames(video, start=start, seconds=seconds):
        lap("read")
        events = list(objects.feed(t, image))
        lap("objects")
        events += pixels.feed(t, image)
        lap("pixels")
        done = bundler.feed(t, image, objects.found, events, objects.changed)
        lap("bundle")
        if done:
            tell(done)
            ask(done)
            keep()
            tick = time.perf_counter()
    if not took["bundle"]:
        raise SystemExit("이 구간에서 프레임을 읽지 못했습니다.")
    if done := bundler.finish(max(stop, t)):  # 적힌 길이보다 그림이 더 있는 파일도 있다
        tell(done)
        ask(done)
    if told:
        told.close()

    timing = {k: {"median": round(float(np.median(v)), 1), "p95": round(float(np.percentile(v, 95)), 1)}
              for k, v in took.items() if v}
    timing |= {"unit": "프레임당 ms", "looked": len(took["bundle"]), "seconds": round(time.perf_counter() - begun, 1)}
    return keep(timing=timing)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("video", type=Path)
    ask.add_argument("--name", required=True, help="out/ 아래 폴더 이름")
    ask.add_argument("--texts", type=Path, required=True, help="screen-text/screen_text.py 결과")
    ask.add_argument("--audio", type=Path, required=True, help="audio-timeline/timeline.py 결과")
    ask.add_argument("--every", type=float, default=2.0, help="기본 프레임 간격(초), 2~3")
    ask.add_argument("--limit", type=int, default=8, help="묶음당 더 넣는 프레임 수")
    ask.add_argument("--think", type=float, default=THINK, help="VLM에 넘긴 뒤 해설이 나올 때까지 걸리는 시간(초)")
    ask.add_argument("--start", type=float, default=0.0)
    ask.add_argument("--seconds", type=float)
    ask.add_argument("--custom", type=json.loads, help="탐지 범위 설정 하나(JSON). 모양은 custom.py에 있다")
    ask = ask.parse_args()
    if not 2 <= ask.every <= 3:
        raise SystemExit("--every는 2에서 3 사이여야 합니다.")
    if not 0 <= ask.think <= DELAY:
        raise SystemExit(f"--think는 0에서 {DELAY:.0f} 사이여야 합니다.")
    if ask.limit < 0 or ask.start < 0 or (ask.seconds is not None and ask.seconds <= 0):
        raise SystemExit("--limit과 --start는 0 이상, --seconds는 0보다 커야 합니다.")
    if ask.name in ("", ".", "..") or Path(ask.name).name != ask.name:
        raise SystemExit("--name에는 폴더 이름만 적어 주세요.")
    for file in (ask.video, ask.texts, ask.audio):
        if not file.is_file():
            raise SystemExit(f"파일이 없습니다: {file}")

    from objects import Objects
    from pixels import Pixels

    custom = ask.custom or {}
    objects = Objects()
    objects.area = custom.get("object")
    index = build(ask.video, DATA / "out" / ask.name, objects, Pixels(custom.get("pixel", [])),
                  json.loads(ask.texts.read_text(encoding="utf-8")),
                  json.loads(ask.audio.read_text(encoding="utf-8")),
                  ask.every, ask.limit, ask.start, ask.seconds, ask.think, ask.custom)
    buffers = index["buffers"]
    print(f"묶음 {len(buffers)}개(요청 {index['asked']}개), 프레임 {sum(b['frames'] for b in buffers)}장(더한 것 {sum(b['extra'] for b in buffers)}), "
          f"못 넣은 것 {sum(b['dropped'] for b in buffers)}건")
    print("  ".join(f"{k} {v['median']}/{v['p95']}ms" for k, v in index["timing"].items() if isinstance(v, dict)),
          f"(프레임당 가운데값/95%), 모두 {index['timing']['seconds']}초")


if __name__ == "__main__":
    main()
