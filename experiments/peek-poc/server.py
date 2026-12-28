"""PEEK 핵심 프레임 확인 사이트: python server.py  →  http://127.0.0.1:8780

이 PC에서만 열린다. 넣은 영상과 결과는 out/ 아래에만 저장한다.
"""

import argparse
import json
import os
import re
import shutil
import sys
import threading
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import av

from extract import INTERVALS, Peek, Scorer, extract

HERE = Path(__file__).resolve().parent
MAX_UPLOAD = 4 << 30
METHODS = ("peek", "even")  # even은 PEEK 없이 일정한 간격
TYPES = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
}


class BadInput(Exception):
    """사용자에게 그대로 보여 줄 수 있는 오류."""


class Library:
    """영상마다 폴더 하나: video.확장자, frames/*.jpg, 다 끝나면 result.json."""

    def __init__(self, root: Path, scorer: Scorer) -> None:
        self.root = root
        self.scorer = scorer
        self.jobs: dict[str, dict] = {}  # 진행 중이거나 실패한 작업. 서버를 끄면 사라진다
        self.model_lock = threading.Lock()  # GPU 메모리가 작아 한 번에 영상 하나만 처리한다

    def view(self, video_id: str) -> dict:
        job = self.jobs.get(video_id)
        if job:
            return job
        result = self.root / video_id / "result.json"
        if not result.is_file():
            raise KeyError(video_id)
        return json.loads(result.read_text(encoding="utf-8"))

    def finished(self) -> list[dict]:
        results = sorted(
            self.root.glob("*/result.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        items = [json.loads(path.read_text(encoding="utf-8")) for path in results]
        return [
            {key: item[key] for key in ("id", "name", "interval", "duration")}
            | {"method": item.get("method", "peek"), "count": len(item["frames"])}
            for item in items
        ]

    def add(self, name: str, interval: int, method: str, source, size: int) -> dict:
        suffix = Path(name).suffix.lower()
        if suffix not in TYPES:
            raise BadInput(f"{', '.join(TYPES)} 파일만 넣을 수 있습니다.")
        video_id = uuid.uuid4().hex[:16]
        folder = self.root / video_id
        folder.mkdir(parents=True)
        video = folder / f"video{suffix}"
        try:
            with video.open("wb") as file:
                left = size
                while left and (chunk := source.read(min(left, 1 << 20))):
                    file.write(chunk)
                    left -= len(chunk)
            if left:
                raise BadInput("영상이 끝까지 올라오지 않았습니다. 다시 넣어 주세요.")
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        job = {"id": video_id, "name": name, "interval": interval, "state": "running"}
        job |= {"method": method, "progress": 0, "waiting": True}
        self.jobs[video_id] = job
        threading.Thread(target=self.run, args=(job, video), daemon=True).start()
        return dict(job)

    def run(self, job: dict, video: Path) -> None:
        folder = video.parent
        try:
            with self.model_lock:
                job["waiting"] = False
                result = extract(
                    video,
                    folder / "frames",
                    job["interval"],
                    self.scorer if job["method"] == "peek" else None,
                    lambda ratio: job.update(progress=ratio),
                )
            head = {key: job[key] for key in ("id", "name", "interval", "method")}
            data = {**head, "state": "done", "video": video.name, **result}
            temporary = folder / "result.tmp"
            temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            temporary.replace(folder / "result.json")
            del self.jobs[job["id"]]
        except Exception as error:
            traceback.print_exc()
            known = isinstance(error, ValueError) and not isinstance(error, av.FFmpegError)
            unknown = "영상을 처리하지 못했습니다. 이유는 서버 창에 있습니다."
            message = str(error) if known else unknown
            job.update(state="error", error=message)
            shutil.rmtree(folder, ignore_errors=True)


class Server(ThreadingHTTPServer):
    # Windows에서는 이 값이 켜져 있으면 이미 쓰는 포트에도 켜지고, 요청은 먼저 켠 서버로 간다
    allow_reuse_address = os.name != "nt"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    library: Library

    def send(self, status: int, kind: str, body: bytes, cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def reply(self, status: int, data: object) -> None:
        self.send(status, "application/json; charset=utf-8", json.dumps(data).encode())

    def fail(self, status: int, message: str) -> None:
        self.close_connection = True  # 아직 안 읽은 본문이 다음 요청으로 읽히지 않게 한다
        self.reply(status, {"error": message})

    def allowed(self) -> bool:
        """다른 사이트가 이 PC의 서버를 몰래 부르지 못하게 한다."""
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (
            origin is None or origin in {f"http://{host}" for host in hosts}
        )

    def handle_request(self) -> None:
        if not self.allowed():
            return self.fail(403, "이 PC에서 연 화면에서만 쓸 수 있습니다.")
        try:
            self.route(self.command, urlsplit(self.path))
        except BadInput as error:
            self.fail(400, str(error))
        except (KeyError, FileNotFoundError):
            self.fail(404, "찾을 수 없습니다.")
        except ConnectionError:
            self.close_connection = True  # 재생 위치를 옮기면 브라우저가 받던 것을 끊는다
        except Exception:
            traceback.print_exc()
            self.fail(500, "서버에서 오류가 났습니다.")

    do_GET = do_POST = handle_request

    def route(self, method: str, url) -> None:
        path = url.path
        if method == "GET" and path == "/":
            page = (HERE / "index.html").read_bytes()
            return self.send(200, "text/html; charset=utf-8", page)
        if path == "/api/videos":
            if method == "GET":
                return self.reply(200, self.library.finished())
            return self.upload(parse_qs(url.query))
        found = re.fullmatch(
            r"/api/videos/([0-9a-f]{16})(/file|/frames/(\d{6}(?:_s)?\.jpg))?", path
        )
        if method != "GET" or not found:
            return self.fail(404, "없는 주소입니다.")
        video_id, action, image = found.groups()
        if action is None:
            return self.reply(200, self.library.view(video_id))
        folder = self.library.root / video_id
        if image:
            body = (folder / "frames" / image).read_bytes()
            return self.send(200, "image/jpeg", body, cache="max-age=86400")
        self.send_video(folder / self.library.view(video_id)["video"])

    def upload(self, query: dict[str, list[str]]) -> None:
        interval = query.get("interval", [""])[0]
        if interval not in map(str, INTERVALS):
            raise BadInput("간격이 잘못됐습니다.")
        method = query.get("method", ["peek"])[0]
        if method not in METHODS:
            raise BadInput("고르는 방법이 잘못됐습니다.")
        length = self.headers.get("Content-Length", "")
        size = int(length) if length.isdecimal() else 0
        if not size:
            raise BadInput("빈 파일입니다.")
        if size > MAX_UPLOAD:
            raise BadInput(f"너무 큽니다. {MAX_UPLOAD >> 30}GB까지 넣을 수 있습니다.")
        name = Path(unquote(self.headers.get("X-File-Name", ""))).name
        self.reply(201, self.library.add(name, int(interval), method, self.rfile, size))

    def send_video(self, path: Path) -> None:
        """재생 위치를 옮길 수 있게 파일의 일부만 달라는 요청(Range)을 받는다."""
        size = path.stat().st_size
        start, end, status = 0, size - 1, 200
        asked = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if asked and any(asked.groups()):
            first, last = asked.groups()
            if first:
                start, end = int(first), min(int(last or end), end)
            else:
                start = max(0, size - int(last))
            status = 206
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
        self.send_response(status)
        self.send_header("Content-Type", TYPES[path.suffix])
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with path.open("rb") as file:
            file.seek(start)
            left = end - start + 1
            while left and (chunk := file.read(min(left, 1 << 18))):
                self.wfile.write(chunk)
                left -= len(chunk)

    def log_message(self, *args: object) -> None:
        pass


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="PEEK 핵심 프레임 확인 사이트")
    parser.add_argument("--port", type=int, default=8780)
    parser.add_argument(
        "--weights",
        type=Path,
        default=Path(os.environ.get("PEEK_WEIGHTS", Path.home() / "Downloads")),
        help="mobileclip2_s0.pt와 peek_base.safetensors가 있는 폴더",
    )
    args = parser.parse_args()
    try:
        server = Server(("127.0.0.1", args.port), Handler)
    except OSError:
        sys.exit(f"{args.port}번 포트를 이미 쓰고 있습니다. 켜 둔 서버를 끄거나 --port로 바꾸세요.")
    print("모델을 읽는 중입니다...", flush=True)
    peek = Peek(args.weights)
    Handler.library = Library(HERE / "out", peek)
    print(f"http://127.0.0.1:{args.port}  장치 {peek.device}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
