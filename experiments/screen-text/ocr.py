"""PP-OCRv5 모바일 모델로 화면 한 장에서 글자와 위치를 읽는다. 전부 PC 안에서 돈다."""

import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / ".cache" / "models"
sys.path.insert(0, str(ROOT / ".cache" / "deps"))

import cv2
import numpy as np
import onnxruntime as ort
import yaml

LONG = 960  # 아래 값은 모델과 함께 배포된 det.yml을 따른다
PIXEL = 0.3
BOX = 0.6
UNCLIP = 1.5
SCORE = 0.7  # 이보다 자신 없는 줄은 버린다
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def session(name):
    options = ort.SessionOptions()
    options.log_severity_level = 3
    options.intra_op_num_threads = 4
    return ort.InferenceSession(str(MODELS / name), options, providers=["CPUExecutionProvider"])


def corners(rect):
    """돌아간 네모의 꼭짓점을 왼쪽 위부터 시계 방향으로 준다."""
    p = cv2.boxPoints(rect)
    p = p[np.argsort(p[:, 0], kind="stable")]
    left, right = p[:2][np.argsort(p[:2, 1])], p[2:][np.argsort(p[2:, 1])]
    return np.array([left[0], right[0], right[1], left[1]], np.float32)


def tidy(text):
    """따로 떨어진 자음·모음(ㅋㅋㅋ)을 키보드로 치는 글자와 같은 코드로 바꾼다."""
    out = ""
    for c in unicodedata.normalize("NFC", text):
        if "\u1100" <= c <= "\u11ff":
            letter = "HANGUL LETTER " + unicodedata.name(c).split(" ", 2)[2]
            try:
                c = unicodedata.lookup(letter)
            except KeyError:
                pass
        out += c
    return out.strip()


def decode(probs, chars):
    """글자마다 나온 확률을 문장으로 바꾼다. 0번은 빈칸이고, 이어진 같은 글자는 하나로 친다."""
    best = probs.argmax(1)
    keep = (best != 0) & np.concatenate([[True], best[1:] != best[:-1]])
    text = "".join(chars[i] for i in best[keep])
    score = float(probs.max(1)[keep].mean()) if keep.any() else 0.0
    return tidy(text), score


class Reader:
    def __init__(self):
        self.det, self.rec = session("det.onnx"), session("rec.onnx")
        config = yaml.safe_load((MODELS / "rec.yml").read_text(encoding="utf-8"))
        self.chars = ["", *map(str, config["PostProcess"]["character_dict"]), " "]

    def find(self, image):
        h, w = image.shape[:2]
        scale = LONG / max(h, w)
        nh, nw = (max(32, round(n * scale / 32) * 32) for n in (h, w))
        x = (cv2.resize(image, (nw, nh)).astype(np.float32) / 255 - MEAN) / STD
        heat = self.det.run(None, {"x": x.transpose(2, 0, 1)[None]})[0][0, 0]
        shapes, _ = cv2.findContours((heat > PIXEL).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for shape in shapes:
            (cx, cy), (a, b), angle = cv2.minAreaRect(shape)
            if min(a, b) < 3:
                continue
            mask = np.zeros(heat.shape, np.uint8)
            cv2.fillPoly(mask, [shape], 1)
            if cv2.mean(heat, mask)[0] < BOX:
                continue
            grow = 2 * a * b * UNCLIP / (2 * (a + b))
            yield corners(((cx, cy), (a + grow, b + grow), angle)) * [w / nw, h / nh]

    def read(self, image):
        """BGR 이미지에서 [{text, score, box: [왼쪽, 위, 오른쪽, 아래]}]를 위에서 아래 순서로 준다."""
        h, w = image.shape[:2]
        lines = []
        for quad in self.find(image):
            quad = quad.astype(np.float32)
            cw = round(max(np.linalg.norm(quad[0] - quad[1]), np.linalg.norm(quad[3] - quad[2])))
            ch = round(max(np.linalg.norm(quad[0] - quad[3]), np.linalg.norm(quad[1] - quad[2])))
            if min(cw, ch) < 4:
                continue
            flat = np.array([[0, 0], [cw, 0], [cw, ch], [0, ch]], np.float32)
            crop = cv2.warpPerspective(image, cv2.getPerspectiveTransform(quad, flat), (cw, ch),
                                       flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            crop = cv2.resize(crop, (min(3200, max(16, round(48 * cw / ch))), 48)).astype(np.float32)
            x = np.zeros((1, 3, 48, max(320, crop.shape[1])), np.float32)
            x[0, :, :, : crop.shape[1]] = (crop / 127.5 - 1).transpose(2, 0, 1)
            text, score = decode(self.rec.run(None, {"x": x})[0][0], self.chars)
            if text and score >= SCORE:
                x0, y0 = np.clip(quad.min(0), 0, [w, h])
                x1, y1 = np.clip(quad.max(0), 0, [w, h])
                lines.append({"text": text, "score": round(score, 3), "box": [round(float(v)) for v in (x0, y0, x1, y1)]})
        return sorted(lines, key=lambda n: (n["box"][1], n["box"][0]))
