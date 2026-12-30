"""시간표를 영상과 함께 보는 화면: python server.py  →  http://127.0.0.1:8790

이 PC에서만 열린다. out/에 있는 결과를 보여 주고, 화면에서 넣은 영상을 videos/에 저장해 timeline.py로 처리한다.
"""

import argparse
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "narration-editor" / "data"
VIDEO_DIRS = [DATA / "samples", DATA / "mtg-ad", HERE / "videos"]  # 넣은 영상은 마지막 폴더에 저장한다
OUT = HERE / "out"
PYTHON = HERE.parent / "live-narration" / "small" / "claude" / ".venv" / "Scripts" / "python.exe"
TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".mkv": "video/x-matroska",
         ".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav"}
MAX_SIZE = 2 << 30
SPARE = 1 << 30  # 영상을 저장한 뒤에도 디스크에 남겨 둘 크기
CHUNK = 1 << 20

LOCK = threading.Lock()  # 이름을 정하고 JOBS를 고칠 때 잡는다
JOBS = []  # 서버를 끄면 사라진다
QUEUE = queue.Queue()


def results():
    """이름 → (결과 JSON, 영상). 영상을 찾은 결과만 보여 준다."""
    found = {}
    for path in sorted(OUT.glob("*.json")):
        try:
            name = json.loads(path.read_text(encoding="utf-8"))["file"]
        except (OSError, ValueError, KeyError):
            continue  # 다른 프로그램이 쓰는 중인 결과
        video = next((d / name for d in VIDEO_DIRS if (d / name).is_file()), None)
        if video:
            found[path.stem] = (path, video)
    return found


def stems():
    """영상 이름 → {나눈 방법: {대사·음악·효과음: 파일}}. 셋이 다 있는 것만."""
    out = {}
    for name in results():
        for method, mark in (("Bandit v2", "분리"), ("AV-CASS", "AV-CASS")):
            files = {k: HERE / "videos" / f"{name} ({mark} {k}).wav" for k in ("대사", "음악", "효과음")}
            if all(f.is_file() for f in files.values()):
                out.setdefault(name, {})[method] = files
    return out


def clean_name(raw):
    """올린 파일 이름 → (안전한 이름, 확장자). 받지 않는 확장자면 ValueError."""
    name = unicodedata.normalize("NFC", raw).replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join("_" if c in '<>:"|?*' else c for c in name if not unicodedata.category(c).startswith("C"))
    stem, ext = os.path.splitext(name.strip())
    ext = ext.lower()
    if ext not in TYPES:
        raise ValueError("넣을 수 있는 파일은 mp4, mov, webm, mkv, m4a, mp3, wav입니다.")
    stem = stem[:80].strip(" .") or "영상"
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", stem, re.I):
        stem = "_" + stem  # Windows가 장치 이름으로 쓰는 말
    return stem, ext


def free_stem(stem):
    """영상 폴더와 결과 폴더 어디에도 없는 이름. 겹치면 번호를 붙인다."""
    key = lambda s: unicodedata.normalize("NFC", s).casefold()
    used = {key(f.stem) for d in [*VIDEO_DIRS, OUT] if d.is_dir() for f in d.iterdir()}
    name, n = stem, 2
    while key(name) in used:
        name, n = f"{stem} ({n})", n + 1
    return name


def command(video, out, speakers, language, model, hint):
    cmd = [str(PYTHON), str(HERE / "timeline.py"), str(video), "-o", str(out)]
    if speakers:
        cmd += ["--speakers", speakers]
    if language:
        cmd += ["--language", language]
    if model:
        cmd += ["--model", model]
    if hint:
        cmd.append("--hint=" + hint)  # 줄표로 시작하는 글도 설명으로 읽히게 붙여 쓴다
    return cmd


def reason(stderr):
    """오류 출력의 마지막 줄을 화면에 보일 이유로 바꾼다."""
    last = next((x.strip() for x in reversed(stderr.splitlines()) if x.strip()), "")
    if "Invalid data" in last:
        return "파일을 읽을 수 없습니다. 깨졌거나 영상·소리 파일이 아닙니다."
    if re.search(r"MemoryError|bad.?alloc|allocate|BrokenProcessPool", last):
        return "처리하다가 멈췄습니다. 메모리가 모자랐을 수 있습니다."
    return re.sub(r"^[\w.]*(Error|Exception): ", "", last)[:200] or "이유를 남기지 않고 멈췄습니다."


def process(job):
    """결과를 임시 폴더에 만들고, 끝까지 됐을 때만 out/으로 옮긴다."""
    OUT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".work-", dir=OUT))
    try:
        made = work / (job["name"] + ".json")
        env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"}
        done = subprocess.run(command(job["video"], made, job["speakers"], job["language"], job["model"], job["hint"]), cwd=HERE, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if done.returncode:
            return reason(done.stderr.decode("utf-8", "replace"))
        if not made.is_file():
            return "처리는 끝났지만 결과가 없습니다."
        for f in (made.with_suffix(".txt"), made):
            if (OUT / f.name).exists():
                return "같은 이름의 결과가 이미 있어 덮어쓰지 않았습니다."
            if f.is_file():
                f.rename(OUT / f.name)
    except Exception as e:
        return f"처리하지 못했습니다: {e}"
    finally:
        shutil.rmtree(work, ignore_errors=True)


def worker():
    """메모리가 적으므로 한 번에 하나만 처리한다."""
    while True:
        job = QUEUE.get()
        job.update(state="run", started=time.monotonic())
        error = process(job)
        job.update(state="fail" if error else "done", error=error)
        QUEUE.task_done()


def job_list():
    with LOCK:
        return [{"id": j["id"], "name": j["name"], "state": j["state"], "error": j["error"],
                 "seconds": int(time.monotonic() - j["started"]) if j["state"] == "run" else 0} for j in JOBS]


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Windows에서는 이 값이 켜져 있으면 같은 포트로 서버가 두 개 켜진다
    allow_reuse_address = os.name != "nt"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def send(self, status, kind, body, extra=()):
        self.send_response(status)
        for k, v in [("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), *extra]:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        kind, _, name = path.strip("/").partition("/")
        if path == "/":
            return self.send(200, "text/html; charset=utf-8", (HERE / "index.html").read_bytes())
        if path == "/bandit":
            return self.send(200, "text/html; charset=utf-8", (HERE / "bandit.html").read_bytes())
        if path == "/list":
            return self.send(200, "application/json", json.dumps(list(results())).encode())
        if path == "/jobs":
            return self.send(200, "application/json", json.dumps(job_list()).encode())
        if path == "/stems":
            return self.send(200, "application/json", json.dumps({n: list(m) for n, m in stems().items()}).encode())
        if kind == "stem":  # /stem/방법/소리/영상 이름
            method, _, rest = name.partition("/")
            sound, _, title = rest.partition("/")
            file = stems().get(title, {}).get(method, {}).get(sound)
            return self.video(file) if file else self.send(404, "text/plain; charset=utf-8", "없습니다".encode())
        item = results().get(name)
        if item and kind == "result":
            return self.send(200, "application/json", item[0].read_bytes())
        if item and kind == "video":
            return self.video(item[1])
        self.send(404, "text/plain; charset=utf-8", "없습니다".encode())

    def do_POST(self):
        self.connection.settimeout(60)  # 보내다 멈춘 연결을 붙들고 있지 않는다
        length = self.headers.get("Content-Length", "")
        self.length = int(length) if re.fullmatch(r"[0-9]{1,15}", length) else 0
        hosts = [f"{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost")]
        if self.headers.get("Host") not in hosts or self.headers.get("Origin") not in ["http://" + h for h in hosts]:
            return self.refuse(403, "이 화면에서 보낸 요청만 받습니다.")
        url = urlsplit(self.path)
        ask = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/upload":
            return self.upload(ask)
        if url.path == "/dismiss":
            with LOCK:
                JOBS[:] = [j for j in JOBS if j["id"] != ask.get("id") or j["state"] in ("wait", "run")]
            return self.refuse(200, "")
        self.refuse(404, "없습니다")

    def refuse(self, status, text):
        """본문을 다 읽지 않고 답하므로 연결을 닫는다."""
        if self.length <= CHUNK:
            self.rfile.read(self.length)
        self.close_connection = True
        self.send(status, "text/plain; charset=utf-8", text.encode(), [("Connection", "close")])

    def upload(self, ask):
        speakers, language = ask.get("speakers", ""), ask.get("language", "")
        model, hint = ask.get("model", ""), " ".join(ask.get("hint", "").split())
        try:
            stem, ext = clean_name(ask.get("name", ""))
        except ValueError as e:
            return self.refuse(400, str(e))
        if not re.fullmatch(r"([1-9]|1[0-9]|20)?", speakers) or language not in ("", "ko", "en"):
            return self.refuse(400, "사람 수는 1~20, 언어는 자동·한국어·영어만 됩니다.")
        if model not in ("", "qwen3", "komixv2", "small") or len(hint) > 300:
            return self.refuse(400, "없는 모델이거나 장면 설명이 300자를 넘습니다.")
        if not self.length:
            return self.refuse(400, "빈 파일입니다.")
        if self.length > MAX_SIZE:
            return self.refuse(413, "2GB보다 큰 파일은 넣을 수 없습니다.")
        folder, temp = VIDEO_DIRS[-1], None
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(folder).free < self.length + SPARE:
                return self.refuse(507, "디스크에 남은 공간이 모자랍니다.")
            fd, temp = tempfile.mkstemp(prefix=".upload-", suffix=".part", dir=folder)
            with open(fd, "wb") as f:
                while self.length:
                    part = self.rfile.read(min(CHUNK, self.length))
                    if not part:
                        raise ConnectionError("올리다가 끊겼습니다.")
                    f.write(part)
                    self.length -= len(part)
            with LOCK:
                stem = free_stem(stem)
                video = folder / (stem + ext)
                os.rename(temp, video)
                job = {"id": os.urandom(8).hex(), "name": stem, "video": video, "speakers": speakers,
                       "language": language, "model": model, "hint": hint, "state": "wait", "started": 0, "error": None}
                JOBS.append(job)
                QUEUE.put(job)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
            return
        except OSError as e:
            return self.refuse(500, f"저장하지 못했습니다: {e.strerror}")
        finally:
            if temp:
                Path(temp).unlink(missing_ok=True)
        self.connection.settimeout(None)
        self.send(200, "application/json", json.dumps({"id": job["id"], "name": stem}).encode())

    def video(self, path):
        """영상의 원하는 곳으로 건너뛸 수 있게 요청한 부분만 보낸다."""
        size = path.stat().st_size
        want = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        start = int(want[1]) if want else 0
        if start >= size:
            return self.send(416, "text/plain", b"", [("Content-Range", f"bytes */{size}")])
        end = min(int(want[2]) if want and want[2] else size - 1, size - 1, start + (4 << 20) - 1 if want else size - 1)
        self.send_response(206 if want else 200)
        self.send_header("Content-Type", TYPES.get(path.suffix.lower(), "application/octet-stream"))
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
    global OUT
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8790)
    p.add_argument("--videos", type=Path, default=VIDEO_DIRS[-1], help="넣은 영상을 저장할 폴더")
    p.add_argument("--out", type=Path, default=OUT, help="결과 폴더")
    a = p.parse_args()
    VIDEO_DIRS[-1], OUT = a.videos.resolve(), a.out.resolve()
    server = Server(("127.0.0.1", a.port), Handler)
    threading.Thread(target=worker, daemon=True).start()
    print(f"http://127.0.0.1:{a.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
