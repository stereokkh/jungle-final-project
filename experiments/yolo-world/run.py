"""영상에서 글로 알려 준 물건을 YOLO-World로 찾고 FastTrack으로 따라간다.

사용법: .venv\\Scripts\\python run.py 영상.mp4 [--words words/game.txt] [--fps 10] [--size 960]
결과는 out/ 에 json으로 남고, server.py 화면에서 원본과 나란히 본다.
"""

import argparse
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import torch
from ultralytics import YOLOWorld, settings

HERE = Path(__file__).parent


def middle(values):
    return sorted(values)[len(values) // 2]


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("video")
    ask.add_argument("--words", default=str(HERE / "words/game.txt"))
    ask.add_argument("--fps", type=float, default=10)
    ask.add_argument("--size", type=int, default=960)
    ask.add_argument("--start", type=float, default=0)
    ask.add_argument("--seconds", type=float, default=1e9)
    ask.add_argument("--name", default="game")
    ask.add_argument("--half", action="store_true", help="절반 정밀도. MX450에서는 좌표가 깨질 수 있다")
    ask = ask.parse_args()

    # CLIP 파일을 models/ 에서 찾게 한다.
    settings.update({"weights_dir": str(HERE / "models"), "sync": False})
    words = [w.strip() for w in Path(ask.words).read_text(encoding="utf-8").splitlines() if w.strip()]

    began = time.perf_counter()
    model = YOLOWorld(HERE / "models/yolov8s-worldv2.pt")
    model.set_classes(words)
    model.to("cuda")
    loaded = time.perf_counter() - began
    print(f"모델 켜기와 단어 넣기 {loaded:.1f}초, 단어 {len(words)}개", flush=True)

    source = cv2.VideoCapture(ask.video)
    rate = source.get(cv2.CAP_PROP_FPS)
    step = max(1, round(rate / ask.fps))
    first, last = int(ask.start * rate), int((ask.start + ask.seconds) * rate)
    source.set(cv2.CAP_PROP_POS_FRAMES, first)

    out = HERE / "out"
    out.mkdir(exist_ok=True)
    took, rows, broken = [], [], 0
    at = first
    while at < last and source.grab():
        if (at - first) % step == 0:
            _, image = source.retrieve()
            tick = time.perf_counter()
            found = model.track(
                image, persist=True, tracker="fasttrack.yaml", imgsz=ask.size, half=ask.half, conf=0.1, verbose=False
            )[0]
            took.append(time.perf_counter() - tick)
            broken += not torch.isfinite(found.boxes.data).all()
            if found.boxes.id is not None:
                for box, kind, score, number in zip(
                    found.boxes.xyxy.tolist(), found.boxes.cls.tolist(), found.boxes.conf.tolist(), found.boxes.id.tolist()
                ):
                    if not all(map(math.isfinite, box)):
                        continue
                    rows.append(
                        {
                            "t": round(at / rate, 2),
                            "id": int(number),
                            "word": words[int(kind)],
                            "score": round(score, 2),
                            "box": [round(v) for v in box],
                        }
                    )
        at += 1

    took = took[5:]  # 처음 몇 장은 준비 때문에 느리다
    lives = defaultdict(set)
    for row in rows:
        lives[row["id"]].add(row["t"])
    summary = {
        "frames": len(took) + 5,
        "size": ask.size,
        "half": ask.half,
        "broken_frames": int(broken),
        "ms_middle": round(middle(took) * 1000, 1),
        "ms_slow5%": round(sorted(took)[int(len(took) * 0.95)] * 1000, 1),
        "gpu_mb": round(torch.cuda.max_memory_reserved() / 2**20),
        "ids": len(lives),
        "ids_under_half_second": sum(len(v) < ask.fps / 2 for v in lives.values()),
        "boxes_by_word": dict(Counter(r["word"] for r in rows).most_common()),
    }
    (out / f"{ask.name}.json").write_text(
        json.dumps({"summary": summary, "found": rows}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
