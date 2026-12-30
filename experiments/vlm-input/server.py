"""화면을 공유하거나 영상을 넣으면 VLM에 넘길 묶음을 만들고 보여 주는 화면. 이 PC에서만 열린다.

사용법: ..\\yolo-world\\.venv\\Scripts\\python server.py [--name 이름] [--vlm]   →  http://localhost:8830
"""

import argparse
import json
import os
import queue
import re
import signal
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote

from custom import Customs
from jobs import BIGGEST, Jobs, Refused
from share import Share
from vlm import has_key, model, wanted

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
VIDEOS = {".mp4": "video/mp4", ".mov": "video/mp4", ".mkv": "video/x-matroska", ".webm": "video/webm"}
KINDS = {".json": "application/json; charset=utf-8", ".txt": "text/plain; charset=utf-8", ".jpg": "image/jpeg"}
LIVE = {"/live/frame": (b"J", 8 << 20), "/live/sound": (b"S", 4 << 20), "/live/alive": (b"P", 0)}  # 종류와 가장 큰 크기
# out/<이름>/ 아래에서 내보내는 파일은 이 모양뿐이다
FILES = re.compile(r"index\.json|\d{3,}/((bundle|answer)\.json|send\.txt|\d+(\.\d+)?\.jpg)", re.ASCII)


def results():
    """out/ 에 있는 결과 이름. 여기 있는 것만 보낸다."""
    return sorted(file.parent.name for file in OUT.glob("*/index.json"))


def find(name, rest):
    """내보내도 되는 파일이면 경로, 아니면 None."""
    if name not in results() or not FILES.fullmatch(rest):
        return None
    file = (OUT / name / rest).resolve()  # 바로가기(링크)로 out/ 밖을 가리키는 것도 막는다
    return file if file.is_relative_to(OUT.resolve()) and file.is_file() else None


def video_of(name):
    """index.json에 적힌 원본 영상."""
    index = find(name, "index.json")
    try:
        file = Path(json.loads(index.read_text(encoding="utf-8"))["video"])
        return file if file.suffix.lower() in VIDEOS and file.is_file() else None
    except (AttributeError, OSError, ValueError, KeyError, TypeError):
        return None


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
        path, _, query = self.path.partition("?")
        if path == "/":
            return self.answer(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/names.json":
            return self.answer(200, {"names": results(), "first": self.server.first, "vlm": model() if wanted() else ""})
        if path == "/jobs.json":
            return self.answer(200, {"jobs": self.server.jobs.view()})
        if path == "/custom.json":
            return self.customs(lambda _: None)
        if path == "/live.json":
            return self.answer(200, self.server.share.view())
        if path == "/video":
            file = video_of(parse_qs(query).get("name", [""])[0])
            return self.part(file) if file else self.answer(404, {"error": "원본 영상이 없습니다."})
        if path.startswith("/out/"):
            name, _, rest = path[5:].partition("/")
            file = find(unquote(name), unquote(rest))
            if file:
                return self.answer(200, file.read_bytes(), KINDS[file.suffix])
        self.answer(404, {"error": "없는 주소입니다."})

    def do_POST(self):
        sizes = self.headers.get_all("Content-Length", [])
        known = "Transfer-Encoding" not in self.headers and len(sizes) == 1 and re.fullmatch(r"\d{1,15}", sizes[0], re.ASCII)
        # 브라우저는 POST에 늘 Origin을 붙인다. 없거나 이 화면의 주소가 아니면 받지 않는다
        if not self.safe() or self.headers.get("Origin") != f"http://{self.headers.get('Host')}":
            return self.refuse(403, "이 화면에서 보낸 요청만 받습니다.")
        path, _, query = self.path.partition("?")
        if path not in LIVE and path not in ("/upload", "/live/start", "/live/stop", "/live/custom", "/custom", "/custom/delete"):
            return self.refuse(404, "없는 주소입니다.")
        if not known:
            return self.refuse(411, "파일 크기를 알 수 없는 요청입니다.")
        ask = {k: v[0] for k, v in parse_qs(query).items()}
        try:
            every = float(ask.get("every", 2))
        except ValueError:
            every = float("nan")  # 까닭은 Jobs와 Share가 말해 준다
        if path.startswith("/custom"):
            return self.edit(path, ask, int(sizes[0]))
        if path != "/upload":
            return self.live(path, ask, every, int(sizes[0]))
        self.connection.settimeout(60)  # 보내다 멈춘 연결을 붙들고 있지 않는다
        try:
            custom = self.server.customs.find(ask.get("custom"))
            name = self.server.jobs.save(ask.get("name", ""), self.rfile, int(sizes[0]), every, custom)
        except Refused as why:
            return self.refuse(why.status, str(why))
        except (ConnectionError, TimeoutError):
            self.close_connection = True
            return
        except OSError as why:
            return self.refuse(500, f"저장하지 못했습니다: {why.strerror}")
        self.connection.settimeout(None)
        self.answer(200, {"name": name})

    def customs(self, act):
        """탐지 범위 설정에 할 일을 하고, 저장된 설정 전부를 답한다."""
        try:
            made = act(self.server.customs)
            self.answer(200, {"customs": self.server.customs.all(), "saved": made and made["name"]})
        except Refused as why:
            self.answer(why.status, {"error": str(why)})
        except OSError as why:
            self.answer(500, {"error": f"저장하지 못했습니다: {why.strerror}"})

    def edit(self, path, ask, size):
        if size > 64 << 10:
            return self.refuse(413, "너무 큰 요청입니다.")
        self.connection.settimeout(60)
        try:
            body = self.rfile.read(size)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
            return None
        if path == "/custom/delete":
            return self.customs(lambda c: c.remove(ask.get("name", "")))
        try:
            one = json.loads(body)
        except (ValueError, RecursionError):
            return self.answer(400, {"error": "설정을 읽을 수 없습니다."})
        return self.customs(lambda c: c.save(one, ask.get("was", "")))

    def live(self, path, ask, every, size):
        """화면 공유를 시작하고, 그림과 소리를 넘기고, 탐지 범위를 바꾸고, 멈춘다."""
        name = ask.get("name", "")
        kind, most = LIVE.get(path, (None, 0))
        if size > most:
            return self.refuse(413, "너무 큰 요청입니다.")
        share = self.server.share
        self.connection.settimeout(60)
        try:
            body = self.rfile.read(size)
            if len(body) < size:
                self.close_connection = True
                return None
            if path == "/live/start":
                name = share.start(every, self.server.customs.find(ask.get("custom")))
            elif path == "/live/custom":
                share.change(name, self.server.customs.find(ask.get("custom")))
            elif path == "/live/stop":
                share.stop(name)
            else:
                share.give(name, kind, body)
        except Refused as why:
            return self.answer(why.status, {"error": str(why)})
        except (ConnectionError, TimeoutError):
            self.close_connection = True
            return None
        self.answer(200, {"name": name})

    def refuse(self, code, text):
        """거절하고 연결을 닫는다. 안 읽은 본문이 있는데 끊으면 브라우저가 까닭을 못 받으므로, 상대가 끊을 때까지 읽어서 버린다."""
        self.close_connection = True
        self.answer(code, {"error": text})
        try:
            self.connection.settimeout(5)
            left = BIGGEST
            while left > 0 and (part := self.rfile.read1(1 << 20)):
                left -= len(part)
        except OSError:
            pass

    def answer(self, code, body, kind=KINDS[".json"]):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if self.close_connection:
            self.send_header("Connection", "close")
        try:
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            self.close_connection = True

    def part(self, file):
        """앞뒤로 넘길 수 있게 영상의 필요한 부분만 보낸다."""
        size = file.stat().st_size
        want = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""), re.ASCII)
        if want and not (want[1] or want[2]):
            want = None
        if want and not want[1]:  # bytes=-500 은 끝에서 500바이트
            start, end = max(0, size - int(want[2])), size - 1
        else:
            start = int(want[1]) if want else 0
            end = min(int(want[2]), size - 1) if want and want[2] else size - 1
        if want and start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        self.send_response(206 if want else 200)
        self.send_header("Content-Type", VIDEOS[file.suffix.lower()])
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


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # 윈도우에서는 켜 두면 같은 포트에 서버가 둘 떠도 오류가 안 난다

    def __init__(self, address, page, jobs=None, first=None, share=None, customs=None):
        super().__init__(address, page)
        self.jobs, self.first = jobs or Jobs(), first  # 포트를 연 다음에 만든다
        self.share = share or Share(self.jobs.gpu)
        self.customs = customs or Customs()


def stop(jobs, wait=10):
    """돌던 처리를 그 아래 프로그램까지 끝낸다. 그냥 두면 서버를 꺼도 뒤에서 계속 돈다."""
    jobs.stopping = True
    jobs.lock.acquire()  # 돌려주지 않는다. 끄는 동안 올라온 영상이 새로 시작하지 못하게 한다
    until = time.monotonic() + wait
    while time.monotonic() < until:
        try:
            while True:
                jobs.queue.get_nowait()
        except queue.Empty:
            pass
        if not any(job["state"] == "run" for job in jobs.jobs):
            return
        run = jobs.now
        if run and run.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(run.pid)], capture_output=True)
            else:
                run.kill()
        time.sleep(0.05)


def serve():
    ask = argparse.ArgumentParser()
    ask.add_argument("--name", help="처음에 열 결과 이름 (out/ 아래 폴더)")
    ask.add_argument("--port", type=int, default=8830)
    ask.add_argument("--vlm", action="store_true", help="묶음을 Gemini에 보내 해설을 받는다. 화면이 구글로 전송된다")
    ask = ask.parse_args()
    if ask.vlm:
        if not has_key():
            raise SystemExit("환경변수 GEMINI_API_KEY가 없습니다. README의 'VLM 연결'을 봐 주세요.")
        os.environ["VLM"] = "gemini"  # 아래에서 켜는 live.py와 build.py가 물려받는다
    else:
        os.environ.pop("VLM", None)
    if ask.name and ask.name not in results():
        raise SystemExit(f"결과가 없습니다: {ask.name}\n있는 것: {', '.join(results()) or '없음'}")
    try:
        server = Server(("127.0.0.1", ask.port), Page, first=ask.name)
    except OSError as why:
        raise SystemExit(f"{ask.port} 포트를 열지 못했습니다. 이미 켜 둔 서버가 있는지 확인해 주세요. ({why})")
    print(f"http://localhost:{ask.port}", flush=True)
    for name in ("SIGTERM", "SIGBREAK"):  # Ctrl+C가 아닌 방법으로 꺼도 아래 정리를 거친다
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.default_int_handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.share.kill()
        stop(server.jobs)


if __name__ == "__main__":
    serve()
