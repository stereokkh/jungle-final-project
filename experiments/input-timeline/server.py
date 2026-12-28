"""합친 입력 데이터를 영상과 함께 보는 화면: python server.py  →  http://127.0.0.1:8800

이 PC에서만 열린다. 올린 영상은 videos/에 저장하고 prepare.py로 처리한다.
"""

import argparse
import filecmp
import hashlib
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


def same(a: Path, b: Path) -> bool:
    return a.stat().st_size == b.stat().st_size and filecmp.cmp(a, b, shallow=False)


class Library:
    """영상 파일 이름을 열쇠로 세 실험의 결과를 모은다."""

    def __init__(self, experiments: Path, peek: Path) -> None:
        self.editor = data = experiments / "narration-editor" / "data"
        self.peek_out, self.pick_out = peek / "out", experiments / "frame-select" / "out"
        self.wav_dir = experiments / "audio-timeline" / "videos"
        self.uploaded = HERE / "videos"
        # 영상이 있는 폴더 → 그 영상을 함께 쓰는 실험
        self.video_dirs = {data / "samples": "해설 고치기와 소리 시간표", data / "mtg-ad": "해설 고치기와 소리 시간표",
                           self.wav_dir: "소리 시간표",
                           experiments / "vlm-caption" / "out" / "clips": "VLM 캡션", self.uploaded: ""}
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

    def results(self, name: str) -> list[Path]:
        """이 영상에서 뽑은 소리와 화면 글자 파일. 이름이 비슷한 다른 영상의 것이 섞이지 않게 안에 적힌 이름을 본다."""
        return [file for folder, key in ((self.audio_dir, "file"), (self.ocr_dir, "video"))
                for path in folder.glob("*.json") if (read_json(path) or {}).get(key) == name
                for file in (path, path.with_suffix(".txt"))]

    def namesake(self, video: Path) -> Path | None:
        """다른 폴더에 있는, 이름만 같고 내용이 다른 영상. 결과는 이름으로 저장되므로 누구 것인지 알 수 없다."""
        return next((other for folder in self.video_dirs if (other := folder / video.name) != video
                     and other.is_file() and not same(other, video)), None)

    def made_from(self, name: str) -> list[Path]:
        """이 영상에서 나온 파일과 폴더. 영상을 지울 때 함께 지운다."""
        videos = self.videos()
        video = videos.pop(name)
        found = [*self.results(name), frame_dir(video), video.with_suffix(".json")]  # json은 샘플에 딸린 해설
        found += [p.parent for p in self.pick_out.glob("*/result.json") if (read_json(p) or {}).get("video") == name]
        # 나눈 소리는 이름으로만 알 수 있다. a.mp4와 a.mov가 다 있으면 누구 것인지 몰라 남긴다
        if all(other.stem != video.stem for other in videos.values()):
            wav = re.compile(re.escape(video.stem) + r" \((?:[^()]+ )?(?:대사|음악|효과음)\)\.wav")
            for path in self.wav_dir.glob("*.wav"):
                if wav.fullmatch(path.name):
                    found += [*self.results(path.name), path]
        # PEEK와 해설 고치기는 영상을 복사해 둔다. 이름이 같아도 다른 영상일 수 있어 내용을 견준다
        twin = any(same(video, other) for other in videos.values())  # 똑같은 영상이 또 있으면 이름까지 같아야 이 영상의 것이다
        for path in self.peek_out.glob("*/result.json"):
            data = read_json(path) or {}
            copy = path.parent / data.get("video", "")
            if copy.is_file() and same(copy, video) and (not twin or data.get("name") == name):
                found.append(path.parent)
        with video.open("rb") as f:
            project = self.editor / "projects" / f"{hashlib.file_digest(f, 'sha256').hexdigest()[:16]}.json"
        if project.exists() and (not twin or (read_json(project) or {}).get("name") == name):
            found += [*(self.editor / "videos").glob(f"{project.stem}.*"), project]
        return [path for path in found if path.exists()]

    def untrain(self, gone: set[str]) -> None:
        """해설 고치기의 학습 파일에서 지울 작업의 줄을 뺀다. 작업이 있으면 다시 만들 수 있는 줄이다."""
        file = self.editor / "train.jsonl"
        if not gone or not file.exists():
            return
        rows = [row for row in file.read_text(encoding="utf-8").split("\n") if row and json.loads(row)["id"] not in gone]
        temp = file.with_suffix(".part")
        try:
            temp.write_text("".join(row + "\n" for row in rows), encoding="utf-8", newline="\n")
            os.replace(temp, file)
        except PermissionError:
            raise Refused(409, "해설 고치기의 train.jsonl이 다른 프로그램에서 열려 있습니다. 닫고 다시 해 주세요.") from None
        finally:
            temp.unlink(missing_ok=True)

    def used_stems(self) -> set[str]:
        return {Path(name).stem for name in self.videos()} | {
            path.stem for folder in (self.audio_dir, self.ocr_dir) for path in folder.glob("*.json")} | {
            Path(folder.name).stem for folder in (OUT / "frames").glob("*")}


def silent(item: dict) -> bool:
    return bool(item["frames"] and not item["frames"]["has_audio"])


def managed(items: dict[str, dict], dirs: dict[Path, str], jobs: list[dict]) -> list[dict]:
    """'영상 관리' 목록. 처리 중인 것 다음에 최근에 넣은 것이 온다."""
    states, rows = {j["name"]: j for j in jobs}, []
    for name, item in items.items():
        frames = item["frames"] or {}
        try:
            file = item["path"].stat()
        except FileNotFoundError:
            continue  # 목록을 만드는 사이에 지웠다
        done = {"소리": item["audio"] or silent(item), "화면 글자": item["ocr"], "프레임": frames}
        rows.append({"state": "", "step": "", "error": "", "seconds": 0, **states.get(name, {}),
                     "name": name, "shared": dirs[item["path"].parent], "missing": [k for k, v in done.items() if not v],
                     "size": file.st_size, "added": getattr(file, "st_birthtime", file.st_ctime),
                     "duration": next((s["duration"] for s in (item["frames"], *item["audio"].values(), item["ocr"])
                                       if s and s.get("duration")), None),
                     "thumb": next((f["name"] for f in frames.get("frames", [])), None)})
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
        if kind == "manage":
            return self.reply(managed(items, self.library.video_dirs, self.jobs.view()))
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
                self.jobs.remove(name)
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
    peek = (a.peek or experiments / "peek-poc").resolve()
    options = ["--experiments", str(experiments), "--peek", str(peek)]
    Handler.library = Library(experiments, peek)
    Handler.jobs = Jobs(Handler.library, Handler.library.uploaded, options)
    server = Server(("127.0.0.1", a.port), Handler)
    print(f"http://127.0.0.1:{a.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
