"""원본 영상과 탐지·추적 결과를 나란히 보는 화면. 이 PC에서만 열린다.

사용법: .venv\\Scripts\\python server.py 영상.mp4 [--name game]   →  http://localhost:8810
"""

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

HERE = Path(__file__).parent


def results():
    """out/ 에 있는 결과 이름. 여기 있는 것만 보낸다."""
    return sorted(file.stem for file in (HERE / "out").glob("*.json"))


class Page(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        port = self.server.server_address[1]
        if self.headers.get("Host") not in {f"localhost:{port}", f"127.0.0.1:{port}"}:
            return self.send_error(403)  # 다른 웹사이트가 이 서버를 부르지 못하게 한다
        path, _, query = self.path.partition("?")
        if path == "/":
            self.whole(HERE / "index.html", "text/html; charset=utf-8")
        elif path == "/found.json":
            name = parse_qs(query).get("name", [self.server.ask.name])[0]
            if name not in results():
                return self.send_error(404)
            self.whole(HERE / "out" / f"{name}.json", "application/json; charset=utf-8")
        elif path == "/names.json":
            self.text(json.dumps({"names": results(), "first": self.server.ask.name}, ensure_ascii=False).encode())
        elif path == "/video":
            self.part(Path(self.server.ask.video))
        else:
            self.send_error(404)

    def whole(self, file, kind):
        if not file.exists():
            return self.send_error(404)
        self.text(file.read_bytes(), kind)

    def text(self, body, kind="application/json; charset=utf-8"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def part(self, file):
        """앞뒤로 넘길 수 있게 영상의 필요한 부분만 보낸다."""
        size = file.stat().st_size
        want = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        start = int(want[1]) if want else 0
        end = min(int(want[2]) if want and want[2] else size - 1, size - 1)
        if start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        self.send_response(206 if want else 200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if want:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with file.open("rb") as video:
            video.seek(start)
            left = end - start + 1
            try:
                while left > 0 and (piece := video.read(min(left, 1 << 20))):
                    self.wfile.write(piece)
                    left -= len(piece)
            except ConnectionError:
                self.close_connection = True

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    ask = argparse.ArgumentParser()
    ask.add_argument("video")
    ask.add_argument("--name", default="game")
    ask.add_argument("--port", type=int, default=8810)
    ask = ask.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", ask.port), Page)
    server.ask = ask
    print(f"http://localhost:{ask.port}", flush=True)
    server.serve_forever()
