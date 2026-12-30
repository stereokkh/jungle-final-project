"""고른 화면을 실시간으로 탐지·추적한다. 화면은 브라우저가 받아 이 PC 안의 이 서버로만 보내고, 저장하지 않는다.

사용법: .venv\\Scripts\\python live.py [--model yoloe26-s] [--words words/compare.txt]   →  Chrome에서 http://localhost:8820
"""

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np
import torch
from ultralytics import settings

from compare import HERE, MODELS

BIGGEST = 8 * 2**20


class Eye:
    """모델 하나를 켜 두고 프레임을 한 장씩 차례로 본다."""

    def __init__(self, name, words, size):
        settings.update({"weights_dir": str(HERE / "models"), "sync": False})
        kind, file = MODELS[name]
        self.name, self.size, self.words, self.lock = name, size, [], threading.Lock()
        self.model = kind(HERE / "models" / file)
        self.model.to("cuda")
        self.start(words)
        for _ in range(3):  # 처음 몇 장은 느려서 미리 돌려 둔다
            self.look(np.zeros((540, 960, 3), np.uint8))
        self.start(words)

    def start(self, words):
        """단어를 바꾸고 추적 번호를 처음부터 다시 매긴다."""
        with self.lock:
            if words != self.words:
                self.model.set_classes(words)
                self.model.to("cuda")
                self.words = words
            self.model.predictor = None

    def look(self, image):
        with self.lock:
            tick = time.perf_counter()
            boxes = self.model.track(
                image, persist=True, tracker="fasttrack.yaml", imgsz=self.size, conf=0.1, verbose=False
            )[0].boxes.cpu()
            took = (time.perf_counter() - tick) * 1000
            found = []
            if boxes.id is not None and torch.isfinite(boxes.data).all():
                for box, kind, score, number in zip(
                    boxes.xyxyn.tolist(), boxes.cls.tolist(), boxes.conf.tolist(), boxes.id.tolist()
                ):
                    found.append({"id": int(number), "word": self.words[int(kind)], "score": round(score, 2), "box": box})
            return {"ms": round(took, 1), "found": found}


class Page(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def safe(self):
        """다른 웹사이트가 이 서버를 부르지 못하게 한다."""
        port = self.server.server_address[1]
        hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or origin in {f"http://{h}" for h in hosts})

    def do_GET(self):
        if not self.safe():
            return self.answer(403, {"error": "허용하지 않는 요청입니다."})
        if self.path == "/":
            return self.answer(200, (HERE / "live.html").read_bytes(), "text/html; charset=utf-8")
        if self.path == "/state":
            return self.answer(200, {"model": self.server.eye.name, "words": self.server.eye.words})
        self.answer(404, {"error": "없는 주소입니다."})

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if not self.safe() or not 0 < size <= BIGGEST:
            self.close_connection = True
            return self.answer(400, {"error": "받을 수 없는 요청입니다."})
        body = self.rfile.read(size)
        if self.path == "/start":
            try:
                words = list(dict.fromkeys(w.strip() for w in json.loads(body)["words"] if w.strip()))
            except (ValueError, KeyError, TypeError, AttributeError):
                words = []
            if not 0 < len(words) <= 100:
                return self.answer(400, {"error": "찾을 단어를 1~100개 적어 주세요."})
            self.server.eye.start(words)
            return self.answer(200, {"words": words})
        if self.path == "/frame":
            image = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
            if image is None:
                return self.answer(400, {"error": "그림을 읽지 못했습니다."})
            return self.answer(200, self.server.eye.look(image))
        self.answer(404, {"error": "없는 주소입니다."})

    def answer(self, code, body, kind="application/json; charset=utf-8"):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def serve(page=Page):
    ask = argparse.ArgumentParser()
    ask.add_argument("--model", default="yoloe26-s", choices=list(MODELS))
    ask.add_argument("--words", default=str(HERE / "words/compare.txt"))
    ask.add_argument("--size", type=int, default=960)
    ask.add_argument("--port", type=int, default=8820)
    ask = ask.parse_args()
    words = [w.strip() for w in Path(ask.words).read_text(encoding="utf-8").splitlines() if w.strip()]
    if not words:
        raise SystemExit(f"단어 파일이 비어 있습니다: {ask.words}")
    server = ThreadingHTTPServer(("127.0.0.1", ask.port), page)
    print("모델을 켜는 중입니다.", flush=True)
    server.eye = Eye(ask.model, words, ask.size)
    print(f"준비됐습니다. Chrome에서 http://localhost:{ask.port} 을 여세요. 끄려면 Ctrl+C", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    serve()
