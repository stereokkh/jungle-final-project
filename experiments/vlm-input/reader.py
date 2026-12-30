"""화면 글자를 읽는다. 사용자가 칸을 정했으면 그 칸만, 추가한 차례대로 읽는다. listen.py(라이브)와 prepare.py(파일)가 쓴다.

사용법: ..\\live-narration\\small\\claude\\.venv\\Scripts\\python reader.py 영상.mp4 --custom 설정(JSON) --out 글자.json
"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import EXPERIMENTS, cut, frames, group_areas

sys.path.append(str(EXPERIMENTS / "screen-text"))
import ocr  # noqa: E402  (cv2가 있는 곳은 ocr.py가 알려 준다)
import cv2  # noqa: E402
from screen_text import FPS  # noqa: E402

EDGE = 32  # 칸 둘레에 덧대는 픽셀. 글자가 칸 가장자리에 닿으면 모델이 놓친다


class Reader(ocr.Reader):
    """줄을 네 개씩 함께 읽는다. 한 줄을 네 갈래로 읽는 것보다 두 배 빠르고 글은 같다."""

    def __init__(self):
        super().__init__()
        options = ocr.ort.SessionOptions()
        options.log_severity_level, options.intra_op_num_threads = 3, 1
        self.rec = ocr.ort.InferenceSession(str(ocr.MODELS / "rec.onnx"), options, providers=["CPUExecutionProvider"])
        self.pool = ThreadPoolExecutor(4)
        self.whole = ocr.LONG

    def read(self, image, places=()):
        """places가 없으면 화면 전체. 있으면 줄마다 어느 칸(area)이고 몇 번째로 추가한 칸(order)인지 적는다."""
        if not places:
            return self.lines(image, self.whole)
        out = []
        for order, p in enumerate(places):
            part, (left, top) = cut(image, p["box"])
            high, wide = part.shape[:2]
            part = cv2.copyMakeBorder(part, EDGE, EDGE, EDGE, EDGE, cv2.BORDER_REPLICATE)
            # 작은 칸을 화면 전체만큼 늘려 찾으면 빨라지지 않는다. 원래 크기까지만 본다(화면 전체는 절반으로 줄여 본다)
            for one in self.lines(part, min(self.whole, max(part.shape[:2]))):
                x0, y0, x1, y1 = (min(max(v - EDGE, 0), most) for v, most in zip(one["box"], (wide, high, wide, high)))
                out.append({**one, "box": [x0 + left, y0 + top, x1 + left, y1 + top], "area": p["name"], "order": order})
        return out

    def lines(self, image, long):
        ocr.LONG = long  # find가 이 값에 맞춰 줄인다
        found = list(self.find(image))
        rows = self.pool.map(lambda quad: self.line(image, quad), found)
        return sorted((r for r in rows if r), key=lambda n: (n["box"][1], n["box"][0]))

    def line(self, image, quad):
        """ocr.Reader.read가 한 줄에 하는 일을 그대로 부른다."""
        return next(iter(ocr.Reader.read(OneLine(self, quad), image)), None)


class OneLine:
    def __init__(self, reader, quad):
        self.rec, self.chars, self.quad = reader.rec, reader.chars, quad

    def find(self, _):
        return [self.quad]


def main():
    ask = argparse.ArgumentParser(description=__doc__)
    ask.add_argument("video", type=Path)
    ask.add_argument("--custom", required=True, type=json.loads)
    ask.add_argument("--out", required=True, type=Path)
    ask = ask.parse_args()
    reader, shots, size, t, before, lines = Reader(), [], (0, 0), 0.0, None, []
    for t, image in frames(ask.video, FPS):
        if image is not before:  # 멈춘 그림을 되풀이한 것은 또 읽지 않는다
            before, size = image, image.shape[1::-1]
            lines = reader.read(image, ask.custom["ocr"])
        shots.append((t, lines))
    length = t + 1 / FPS
    ask.out.write_text(json.dumps({"video": ask.video.name, "width": size[0], "height": size[1], "duration": round(length, 2),
                                   "fps": FPS, "texts": group_areas(shots, 1 / FPS, length)}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
