"""같은 영상, 같은 단어로 여러 모델을 비교한다. 영상은 한 번만 읽고 프레임마다 모델을 차례로 돌린다.

사용법: .venv\\Scripts\\python compare.py 영상.mp4 [--start 110 --seconds 30] [--tag try]
결과는 out/모델이름[-tag].json 으로 남고, server.py 화면에서 모델을 골라 본다.
"""

import argparse
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
import torch
from ultralytics import YOLOE, YOLOWorld, settings

HERE = Path(__file__).parent
MODELS = {
    "world-s": (YOLOWorld, "yolov8s-worldv2.pt"),
    "yoloe26-s": (YOLOE, "yoloe-26s-seg.pt"),
    "yoloe26-l": (YOLOE, "yoloe-26l-seg.pt"),
}


def middle(values):
    return sorted(values)[len(values) // 2]


def summary(name, took, rows, frames, broken, args):
    took = took[5:]  # 처음 몇 장은 준비 때문에 느리다
    tracks = defaultdict(list)
    for row in rows:
        tracks[row["id"]].append(row["word"])
    changes = [sum(a != b for a, b in zip(w, w[1:])) for w in tracks.values()]
    return {
        "model": name,
        "words": args.words_list,
        "frames": frames,
        "size": args.size,
        "fps": args.fps,
        "broken_frames": broken,
        "ms_middle": round(middle(took) * 1000, 1),
        "ms_slow5%": round(sorted(took)[int(len(took) * 0.95)] * 1000, 1),
        "frames_with_any": len({r["t"] for r in rows}),
        "ids": len(tracks),
        "ids_under_half_second": sum(len(w) < args.fps / 2 for w in tracks.values()),
        "name_changes": sum(changes),
        "ids_name_changed": sum(c > 0 for c in changes),
        "boxes_by_word": dict(Counter(r["word"] for r in rows).most_common()),
    }


def teach(model, video, pictures, size):
    """글 대신 예시 장면의 상자로 찾을 물건을 알려 준다. YOLOE만 된다."""
    words = sorted({word for p in pictures for word in p["boxes"]})
    source, images, boxes, kinds = cv2.VideoCapture(video), [], [], []
    for picture in pictures:
        source.set(cv2.CAP_PROP_POS_MSEC, picture["t"] * 1000)
        ok, image = source.read()
        if not ok:
            raise SystemExit(f"예시 장면을 읽지 못했습니다: {picture['t']}초")
        images.append(image)
        boxes.append(np.array(list(picture["boxes"].values()), dtype=float))
        kinds.append(np.array([words.index(word) for word in picture["boxes"]]))
    prompts = {"bboxes": boxes, "cls": kinds}
    model.predict(images[0], refer_image=images, visual_prompts=prompts, imgsz=size, verbose=False)
    model.predictor = None  # 추적은 새로 시작한다
    return words


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("video")
    ask.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    ask.add_argument("--words", default=str(HERE / "words/compare.txt"))
    ask.add_argument("--pictures", help="예시 그림 파일(json). 넣으면 단어 대신 그림으로 찾는다")
    ask.add_argument("--fps", type=float, default=10)
    ask.add_argument("--size", type=int, default=960)
    ask.add_argument("--start", type=float, default=0)
    ask.add_argument("--seconds", type=float, default=1e9)
    ask.add_argument("--tag", default="")
    ask = ask.parse_args()
    settings.update({"weights_dir": str(HERE / "models"), "sync": False})
    words = [w.strip() for w in Path(ask.words).read_text(encoding="utf-8").splitlines() if w.strip()]
    if not words:
        raise SystemExit(f"단어 파일이 비어 있습니다: {ask.words}")
    ask.words_list = words

    models = {}
    for name in ask.models:
        kind, file = MODELS[name]
        models[name] = kind(HERE / "models" / file)
        if ask.pictures:
            models[name].to("cuda")
            pictures = json.loads(Path(ask.pictures).read_text(encoding="utf-8"))
            ask.words_list = words = teach(models[name], ask.video, pictures, ask.size)
        else:
            models[name].set_classes(words)
            models[name].to("cuda")
    torch.cuda.empty_cache()

    source = cv2.VideoCapture(ask.video)
    rate = source.get(cv2.CAP_PROP_FPS)
    step = max(1, round(rate / ask.fps))
    first, last = int(ask.start * rate), int((ask.start + ask.seconds) * rate)
    source.set(cv2.CAP_PROP_POS_FRAMES, first)
    took, rows, broken = defaultdict(list), defaultdict(list), Counter()
    at, frames = first, 0
    while at < last and source.grab():
        if (at - first) % step == 0:
            _, image = source.retrieve()
            frames += 1
            for name, model in models.items():
                tick = time.perf_counter()
                boxes = model.track(
                    image, persist=True, tracker="fasttrack.yaml", imgsz=ask.size, conf=0.1, verbose=False
                )[0].boxes.cpu()
                took[name].append(time.perf_counter() - tick)
                broken[name] += int(not torch.isfinite(boxes.data).all())
                if boxes.id is None:
                    continue
                for box, kind, score, number in zip(
                    boxes.xyxy.tolist(), boxes.cls.tolist(), boxes.conf.tolist(), boxes.id.tolist()
                ):
                    if all(map(math.isfinite, box)):
                        rows[name].append(
                            {
                                "t": round(at / rate, 2),
                                "id": int(number),
                                "word": words[int(kind)],
                                "score": round(score, 2),
                                "box": [round(v) for v in box],
                            }
                        )
        at += 1

    (HERE / "out").mkdir(exist_ok=True)
    for name in models:
        result = summary(name, took[name], rows[name], frames, broken[name], ask)
        file = HERE / "out" / f"{name}{'-' + ask.tag if ask.tag else ''}.json"
        file.write_text(json.dumps({"summary": result, "found": rows[name]}, ensure_ascii=False), encoding="utf-8")
        result.pop("words")
        print(json.dumps(result, ensure_ascii=False))
    print("그래픽카드 메모리(모두 합쳐)", torch.cuda.max_memory_reserved() // 2**20, "MB")


if __name__ == "__main__":
    main()
