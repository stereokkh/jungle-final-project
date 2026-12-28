"""합친 입력 데이터를 영상과 함께 보는 화면: python server.py  →  http://127.0.0.1:8800

이 PC에서만 열린다. 올린 영상은 videos/에 저장하고 prepare.py로 처리한다.
"""

import argparse
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import input_data
from jobs import CHUNK, MAX_SIZE, Body, Jobs, Refused

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
PAGES = {"": ("index.html", "text/html"), "videos": ("videos.html", "text/html"),
         "common.css": ("common.css", "text/css"), "common.js": ("common.js", "text/javascript")}
TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".mkv": "video/x-matroska"}


def frame_dir(video: Path) -> Path:
    """확장자까지 쓴다. 점으로 끝나는 폴더 이름은 Windows가 바꿔 버리고, a.mp4와 a.mov도 갈라야 한다."""
    return OUT / "frames" / video.name


def read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None  # 없거나 다른 프로그램이 쓰는 중인 결과
    return data if isinstance(data, dict) else None


class Library:
    """영상 파일 이름을 열쇠로 세 실험의 결과를 모은다."""

    def __init__(self, experiments: Path) -> None:
        data = experiments / "narration-editor" / "data"
        self.uploaded = HERE / "videos"
        self.video_dirs = [data / "samples", data / "mtg-ad", experiments / "audio-timeline" / "videos",
                           experiments / "vlm-caption" / "out" / "clips", self.uploaded]
        self.audio_dir = experiments / "audio-timeline" / "out"
        self.ocr_dir = experiments / "screen-text" / "out"

    def videos(self) -> dict[str, Path]:
        found = {}
        for folder in self.video_dirs:
            for path in sorted(folder.glob("*")):
                if path.suffix.lower() in TYPES:
                    found.setdefault(path.name, path)
        return found

    @staticmethod
    def by_video(folder: Path, key: str) -> dict[str, dict[str, dict]]:
        """영상 이름 → {결과 이름: 결과}. 한 영상을 여러 방법으로 처리한 결과가 있을 수 있다."""
        found = {}
        for path in sorted(folder.glob("*.json")):
            data = read_json(path)
            if data and data.get(key):
                found.setdefault(data[key], {})[path.stem] = data
        return found

    def index(self) -> dict[str, dict]:
        audio, ocr = self.by_video(self.audio_dir, "file"), self.by_video(self.ocr_dir, "video")
        items = {}
        for name, path in self.videos().items():
            stem = path.stem
            frames = read_json(frame_dir(path) / "frames.json")
            item = {"path": path, "audio": audio.get(name, {}), "ocr": ocr.get(name, {}).get(stem),
                    "frames": frames}
            items[name] = item
        return items

    def uploads(self) -> dict[str, Path]:
        """이 화면으로 넣은 영상. 다른 실험 폴더의 영상은 지우지 못하게 뺀다."""
        return {name: path for name, path in self.videos().items() if path.parent == self.uploaded}

    def results(self, name: str) -> list[Path]:
        """이 영상에서 뽑은 소리와 화면 글자 파일. 이름이 비슷한 다른 영상의 것이 섞이지 않게 안에 적힌 이름을 본다."""
        return [file for folder, key in ((self.audio_dir, "file"), (self.ocr_dir, "video"))
                for path in folder.glob("*.json") if (read_json(path) or {}).get(key) == name
                for file in (path, path.with_suffix(".txt"))]

    def used_stems(self) -> set[str]:
        return {Path(name).stem for name in self.videos()} | {
            path.stem for folder in (self.audio_dir, self.ocr_dir) for path in folder.glob("*.json")} | {
            Path(folder.name).stem for folder in (OUT / "frames").glob("*")}


def silent(item: dict) -> bool:
    return bool(item["frames"] and not item["frames"]["has_audio"])


def listing(items: dict[str, dict]) -> list[dict]:
    """세 가지가 다 있는 영상을 먼저 보여 준다."""
    rows = [{"name": n, "ready": bool(i["audio"] or silent(i)) + bool(i["ocr"]) + bool(i["frames"])}
            for n, i in items.items()]
    return sorted(rows, key=lambda r: -r["ready"])


def managed(items: dict[str, dict], uploads: dict[str, Path], jobs: list[dict]) -> list[dict]:
    """'내 영상' 목록. 다른 실험의 영상은 이 화면에서 처리시켰을 때만 넣는다. 처리 중인 것 다음에 최근에 올린 것이 온다."""
    states, rows = {j["name"]: j for j in jobs}, []
    for name, item in items.items():
        if name not in uploads and name not in states:
            continue
        frames = item["frames"] or {}
        try:
            file = item["path"].stat()
        except FileNotFoundError:
            continue  # 목록을 만드는 사이에 지웠다
        done = {"소리": item["audio"] or silent(item), "화면 글자": item["ocr"], "프레임": frames}
        rows.append({"state": "", "step": "", "error": "", "seconds": 0, **states.get(name, {}),
                     "name": name, "mine": name in uploads, "missing": [k for k, v in done.items() if not v],
                     "size": file.st_size, "added": getattr(file, "st_birthtime", file.st_ctime),
                     "duration": frames.get("duration"), "thumb": next((f["name"] for f in frames.get("frames", [])), None)})
    return sorted(rows, key=lambda r: (r["state"] not in ("run", "wait"), -r["added"]))


def assemble(name: str, item: dict, variant: str | None) -> dict:
    """화면에 보낼 값"""
    variants = list(item["audio"])
    if variant not in variants:
        stem = item["path"].stem
        variant = stem if stem in variants else next(iter(variants), None)
    audio, ocr, picked = item["audio"].get(variant), item["ocr"], item["frames"]
    # 화면 글자의 길이는 0.5초 단위로 세서 실제보다 길 수 있으므로 마지막에 쓴다
    duration = next((s["duration"] for s in (picked, audio, ocr) if s and s.get("duration")), 0.0)
    events, fixed = input_data.read_events(audio, ocr)
    sections = input_data.make_sections((picked or {}).get("frames", []), events, duration)
    return {
        "name": name, "sections": sections, "fixed_count": len(fixed), "fixed_text": input_data.fixed_text(fixed),
        "texts": [input_data.section_text(s) for s in sections],
        "sources": {
            "audio": {"done": bool(audio), "silent": silent(item),
                      "variants": variants, "variant": variant},
            "ocr": {"done": bool(ocr)},
            "frames": {"done": bool(picked), "method": (picked or {}).get("method"),
                       "interval": (picked or {}).get("interval")},
        },
    }


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Windows에서는 이 값이 켜져 있으면 같은 포트로 서버가 두 개 켜진다
    allow_reuse_address = os.name != "nt"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    library: Library
    jobs: Jobs

    def send(self, status, kind, body, extra=()):
        self.send_response(status)
        for k, v in [("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), *extra]:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def missing(self):
        self.send(404, "text/plain; charset=utf-8", "없습니다".encode())

    def reply(self, data):
        self.send(200, "application/json; charset=utf-8", json.dumps(data, ensure_ascii=False).encode())

    def do_GET(self):
        # 다른 사이트가 도메인을 이 PC로 돌려 영상을 읽어 가지 못하게 한다
        if self.headers.get("Host") not in [f"{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost")]:
            return self.send(403, "text/plain; charset=utf-8", "이 PC에서만 열 수 있습니다".encode())
        url = urlsplit(self.path)
        kind, _, rest = url.path.strip("/").partition("/")
        if kind in PAGES and not rest:
            file, type_ = PAGES[kind]
            return self.send(200, f"{type_}; charset=utf-8", Path(__file__).with_name(file).read_bytes())
        items = self.library.index()
        if kind == "list":
            return self.reply(listing(items))
        if kind == "uploads":
            return self.reply(managed(items, self.library.uploads(), self.jobs.view()))
        name, _, file = rest.partition("/")
        item = items.get(unquote(name))
        if not item:
            return self.missing()
        if kind == "video":
            return self.video(item["path"])
        if kind == "frame" and re.fullmatch(r"\d{6}(_s)?", file):
            path = frame_dir(item["path"]) / f"{file}.jpg"
            return self.send(200, "image/jpeg", path.read_bytes()) if path.is_file() else self.missing()
        if kind == "item":
            return self.reply(assemble(unquote(name), item, parse_qs(url.query).get("audio", [None])[0]))
        self.missing()

    def do_POST(self):
        self.connection.settimeout(60)  # 보내다 멈춘 연결을 붙들고 있지 않는다
        self.close_connection = True
        length = self.headers.get("Content-Length", "")
        body = Body(self.rfile, int(length) if re.fullmatch(r"[0-9]{1,15}", length) else 0)
        hosts = [f"{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost")]
        url = urlsplit(self.path)
        name = parse_qs(url.query).get("name", [""])[0]
        try:
            if self.headers.get("Host") not in hosts or self.headers.get("Origin") not in ["http://" + h for h in hosts]:
                raise Refused(403, "이 화면에서 보낸 요청만 받습니다.")
            if url.path == "/upload":
                return self.reply({"name": self.jobs.save(name, body, TYPES)})
            if url.path == "/delete":
                self.jobs.remove(name, frame_dir(Path(name)))
                return self.reply({"name": name})
            video = self.library.videos().get(name)
            if url.path != "/prepare" or not video:
                raise Refused(404, "없습니다")
            self.jobs.add(video)
            self.reply({"name": name})
        except Refused as error:
            self.refuse(body, error.status, str(error))
        except TimeoutError:
            pass
        except OSError as error:
            if isinstance(error, ConnectionError):
                return
            self.refuse(body, 500, f"저장하지 못했습니다: {error.strerror}")

    def refuse(self, body, status, text):
        """본문을 마저 읽고 버려야 브라우저가 까닭을 받는다. 안 읽고 끊으면 연결 오류로만 보인다."""
        try:
            while 0 < body.left <= MAX_SIZE and body.read():
                pass
            self.send(status, "text/plain; charset=utf-8", text.encode())
        except OSError:
            pass  # 브라우저가 먼저 끊었다

    def video(self, path):
        """영상의 원하는 곳으로 건너뛸 수 있게 요청한 부분만 보낸다."""
        size = path.stat().st_size
        want = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        start = int(want[1]) if want else 0
        if start >= size:
            return self.send(416, "text/plain", b"", [("Content-Range", f"bytes */{size}")])
        end = min(int(want[2]) if want and want[2] else size - 1, size - 1, start + (4 << 20) - 1 if want else size - 1)
        self.send_response(206 if want else 200)
        self.send_header("Content-Type", TYPES[path.suffix.lower()])
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Accept-Ranges", "bytes")
        if want:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with path.open("rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0 and (part := f.read(min(CHUNK, left))):
                self.wfile.write(part)
                left -= len(part)

    def handle(self):
        try:
            super().handle()
        except ConnectionError:
            pass  # 영상을 건너뛰면 브라우저가 받던 연결을 끊는다

    def log_message(self, *args):
        pass


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8800)
    p.add_argument("--experiments", type=Path, default=HERE.parent,
                   help="audio-timeline, screen-text 등이 있는 폴더 (기본: 이 폴더의 위)")
    p.add_argument("--peek", type=Path, help="peek-poc 폴더 (기본: experiments/peek-poc)")
    a = p.parse_args()
    experiments = a.experiments.resolve()
    options = ["--experiments", str(experiments)]
    if a.peek:
        options += ["--peek", str(a.peek.resolve())]
    Handler.library = Library(experiments)
    Handler.jobs = Jobs(Handler.library, Handler.library.uploaded, options)
    server = Server(("127.0.0.1", a.port), Handler)
    print(f"http://127.0.0.1:{a.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
