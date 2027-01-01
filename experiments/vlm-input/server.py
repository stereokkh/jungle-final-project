"""화면을 공유하거나 영상을 넣어 해설을 시험하고, 무엇을 보고 들어 만들었는지 돌아보는 화면. 이 PC에서만 열린다.

사용법: ..\\yolo-world\\.venv\\Scripts\\python server.py [--name 이름] [--vlm]   →  http://localhost:8830
"""

import argparse
import json
import os
import queue
import re
import shutil
import signal
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote

import api
import pack
import view
from common import DATA, kill
from custom import Customs, check
from host import BIG, Hosts
from jobs import BIGGEST, Jobs, Refused
from share import Share
from shelf import Shelf
from vlm import has_key, model, wanted

HERE = Path(__file__).resolve().parent
OUT, WEB = DATA / "out", HERE / "web"
VIDEOS = {".mp4": "video/mp4", ".mov": "video/mp4", ".mkv": "video/x-matroska", ".webm": "video/webm"}
KINDS = {".json": "application/json; charset=utf-8", ".txt": "text/plain; charset=utf-8", ".jpg": "image/jpeg", ".wav": "audio/wav",
         ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
LIVE = {"/live/frame": (b"J", 8 << 20), "/live/sound": (b"S", 4 << 20), "/live/alive": (b"P", 0), "/live/start": (None, 64 << 10)}  # 종류와 가장 큰 크기
# out/<이름>/ 아래에서 내보내는 파일은 이 모양뿐이다
FILES = re.compile(r"(index|asked)\.json|voice/\d{3,}(-\d)?\.wav|\d{3,}/((bundle|answer)\.json|send\.txt|\d+(\.\d+)?\.jpg)", re.ASCII)


def results():
    """out/ 에 있는 결과 이름. 여기 있는 것만 보낸다."""
    return sorted(file.parent.name for file in OUT.glob("*/index.json"))


def find(name, rest):
    """내보내도 되는 파일이면 경로, 아니면 None."""
    if name not in results() or not FILES.fullmatch(rest):
        return None
    file = (OUT / name / rest).resolve()  # 바로가기(링크)로 out/ 밖을 가리키는 것도 막는다
    return file if file.is_relative_to(OUT.resolve()) and file.is_file() else None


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
            return self.answer(200, (WEB / "index.html").read_bytes(), "text/html; charset=utf-8")
        if re.fullmatch(r"/web/[a-z]+\.(js|css)", path, re.ASCII) and (file := WEB / path[5:]).is_file():
            return self.answer(200, file.read_bytes(), KINDS[file.suffix])
        if path == "/tests.json":
            return self.answer(200, {"tests": self.server.shelf.list()})
        if path == "/api.json":
            return self.answer(200, {"on": wanted(), "model": model(), "tts": api.default_tts(), "key": has_key(), "known": api.KNOWN, "windows": api.WINDOWS})
        name = parse_qs(query).get("name", [""])[0]
        if path == "/test/export":
            return self.export(name)
        if path.startswith("/test/"):
            return self.test(name, path[6:].removesuffix(".json"))
        if path == "/thumb":
            file = self.server.shelf.folder(name) and self.server.shelf.thumb(name)
            return self.answer(200, file.read_bytes(), KINDS[".jpg"]) if file else self.answer(404, {"error": "아직 그림이 없습니다."})
        if path == "/names.json":
            return self.answer(200, {"names": results(), "first": self.server.first, "vlm": model() if wanted() else ""})
        if path == "/jobs.json":
            return self.answer(200, {"jobs": self.server.jobs.view()})
        if path == "/custom.json":
            return self.customs(lambda _: None)
        if path == "/live.json":
            return self.answer(200, self.server.share.view())
        if path == "/video":
            file = self.server.shelf.video(name)
            return self.part(file) if file else self.answer(404, {"error": "원본 영상이 없습니다."})
        if path.startswith("/out/"):
            name, _, rest = path[5:].partition("/")
            file = find(unquote(name), unquote(rest))
            if file:
                return self.answer(200, file.read_bytes(), KINDS[file.suffix], keep=query.startswith("v="))
        self.answer(404, {"error": "없는 주소입니다."})

    def test(self, name, what):
        """결과 화면의 탭 하나에 필요한 것."""
        shelf = self.server.shelf
        folder = shelf.folder(name)
        index = shelf.index(name) if folder else None
        if not index or not index["buffers"] or (what != "meta" and what not in view.TABS):
            return self.answer(404, {"error": "결과가 없습니다. 지워졌거나 아직 만들어지지 않았습니다."})
        try:
            if what == "meta":
                return self.answer(200, view.meta(name, folder, index, shelf.state(name), shelf.video(name)))
            more = (shelf.parts / name,) if what == "ocr" else ()
            return self.answer(200, view.TABS[what](folder, index, *more))
        except (KeyError, TypeError, ValueError, AttributeError, IndexError) as why:  # 아주 옛 결과이거나 파일이 깨졌다
            return self.answer(500, {"error": f"저장된 결과를 읽지 못했습니다: {type(why).__name__}"})

    def do_POST(self):
        sizes = self.headers.get_all("Content-Length", [])
        known = "Transfer-Encoding" not in self.headers and len(sizes) == 1 and re.fullmatch(r"\d{1,15}", sizes[0], re.ASCII)
        # 브라우저는 POST에 늘 Origin을 붙인다. 없거나 이 화면의 주소가 아니면 받지 않는다
        if not self.safe() or self.headers.get("Origin") != f"http://{self.headers.get('Host')}":
            return self.refuse(403, "이 화면에서 보낸 요청만 받습니다.")
        path, _, query = self.path.partition("?")
        if path not in LIVE and path not in ("/upload", "/live/start", "/live/stop", "/live/custom", "/custom", "/custom/delete", "/test/delete", "/test/import", "/models", "/host"):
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
        if path == "/models":
            return self.models(int(sizes[0]))
        if path == "/host":
            return self.host(int(sizes[0]))
        if path == "/test/delete":
            return self.delete(ask.get("name", ""), int(sizes[0]))
        if path == "/test/import":
            return self.bring(int(sizes[0]))
        if path != "/upload":
            return self.live(path, ask, every, int(sizes[0]))
        self.connection.settimeout(60)  # 보내다 멈춘 연결을 붙들고 있지 않는다
        try:
            custom, which = self.chosen(unquote(self.headers.get("X-Setup", "")), ask)
            name = self.server.jobs.save(ask.get("name", ""), self.rfile, int(sizes[0]), every, custom, which)
        except Refused as why:
            return self.refuse(why.status, str(why))
        except (ConnectionError, TimeoutError):
            self.close_connection = True
            return
        except OSError as why:
            return self.refuse(500, f"저장하지 못했습니다: {why.strerror}")
        self.connection.settimeout(None)
        self.answer(200, {"name": name})

    def chosen(self, text, ask):
        """분석을 시작할 때 고른 것: (탐지 범위, API 설정). 저장하지 않은 탐지 범위도 화면에 그린 그대로 쓴다."""
        if not text:
            return self.server.customs.find(ask.get("custom")), api.usual()
        try:
            one = json.loads(text)
            custom, which = one.get("custom"), one.get("api")
        except (ValueError, RecursionError, AttributeError):
            raise Refused(400, "설정을 읽을 수 없습니다.") from None
        custom, which = check(custom) if custom is not None else None, api.ready(api.check(which))
        if which.on:
            which.host = self.server.hosts.take(one.get("host"))
        return custom, which

    def host(self, size):
        """진행자 사진을 받아 둔다. 분석을 시작할 때 돌려준 id로 찾아 쓴다."""
        if size > BIG:
            return self.refuse(413, "진행자 사진이 너무 큽니다.")
        self.connection.settimeout(60)
        try:
            self.answer(200, {"id": self.server.hosts.put(self.rfile.read(size))})
        except Refused as why:
            self.answer(why.status, {"error": str(why)})
        except (ConnectionError, TimeoutError):
            self.close_connection = True

    def models(self, size):
        """입력한 키로 쓸 수 있는 모델인지 알려 준다. 키는 답하지도 남기지도 않는다."""
        if size > 4 << 10:
            return self.refuse(413, "너무 큰 요청입니다.")
        self.connection.settimeout(60)
        try:
            self.answer(200, api.look(json.loads(self.rfile.read(size))))
        except Refused as why:
            self.answer(why.status, {"error": str(why)})
        except (ValueError, RecursionError):
            self.answer(400, {"error": "설정을 읽을 수 없습니다."})
        except (ConnectionError, TimeoutError):
            self.close_connection = True

    def delete(self, name, size):
        if size:
            return self.refuse(413, "너무 큰 요청입니다.")
        try:
            self.server.shelf.delete(name)
        except Refused as why:
            return self.answer(why.status, {"error": str(why)})
        self.answer(200, {"name": name})

    def export(self, name):
        """테스트 하나를 파일 하나로 묶어 보낸다."""
        file = None
        try:
            file = pack.export(self.server.shelf, name)
            size = file.stat().st_size
            with file.open("rb") as box:
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(size))
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(name + '.zip', safe='')}")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    shutil.copyfileobj(box, self.wfile, 1 << 20)
                except ConnectionError:  # 받다가 그만뒀다
                    self.close_connection = True
        except Refused as why:
            self.answer(why.status, {"error": str(why)})
        except OSError as why:
            self.answer(500, {"error": f"내보내지 못했습니다: {why.strerror}"})
        except (KeyError, TypeError, ValueError, AttributeError, IndexError) as why:
            self.answer(500, {"error": f"저장된 결과를 읽지 못했습니다: {type(why).__name__}"})
        finally:
            if file:
                file.unlink(missing_ok=True)

    def bring(self, size):
        """다른 컴퓨터에서 내보낸 파일을 목록에 넣는다."""
        self.connection.settimeout(60)
        try:
            file = pack.receive(self.server.shelf, self.rfile, size)
        except Refused as why:
            return self.refuse(why.status, str(why))
        except (ConnectionError, TimeoutError):
            self.close_connection = True
            return None
        except OSError as why:
            return self.refuse(500, f"저장하지 못했습니다: {why.strerror}")
        self.connection.settimeout(None)
        try:
            self.answer(200, {"name": pack.load(self.server.shelf, file)})
        except Refused as why:
            self.answer(why.status, {"error": str(why)})
        except OSError as why:
            self.answer(500, {"error": f"저장하지 못했습니다: {why.strerror}"})
        finally:
            file.unlink(missing_ok=True)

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
                text = body.decode("utf-8", "replace")
                custom, which = self.chosen(text, ask)
                delay = json.loads(text).get("delay", 20) if text else 20
                name = share.start(every, custom, which, delay if type(delay) in (int, float) else 0)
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
        self.answer(200, {"name": name, **({"mix": view.MIX} if path == "/live/start" else {})})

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

    def answer(self, code, body, kind=KINDS[".json"], keep=False):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "private, max-age=86400" if keep else "no-store")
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
    allow_reuse_address = os.name != "nt"  # 윈도우에서는 켜 두면 같은 포트에 서버가 둘 떠도 오류가 안 난다. 리눅스는 꺼 두면 끈 뒤 1분쯤 못 켠다

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):  # 브라우저가 영상을 받다 그만두는 것은 늘 있는 일이다
            super().handle_error(request, client_address)

    def __init__(self, address, page, jobs=None, first=None, share=None, customs=None, shelf=None):
        super().__init__(address, page)
        self.jobs, self.first = jobs or Jobs(), first  # 포트를 연 다음에 만든다
        self.share = share or Share(self.jobs.gpu)
        self.customs, self.hosts = customs or Customs(), Hosts()
        self.shelf = shelf or Shelf(OUT, self.jobs.videos, self.jobs.parts, self.jobs, self.share)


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
            kill(run)
        time.sleep(0.05)


def together():
    """서버가 갑자기 죽으면 켜 둔 분석 프로그램도 함께 끝나게 한다. 남아서 돌면 다음에 켠 서버가 쓰는 중인 파일을 마무리한다."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class Limit(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("times", ctypes.c_int64 * 2), ("flags", wintypes.DWORD), ("sizes", ctypes.c_size_t * 2), ("count", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t), ("classes", wintypes.DWORD * 2), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD
    kernel.AssignProcessToJobObject.argtypes = wintypes.HANDLE, wintypes.HANDLE
    job, limit = kernel.CreateJobObjectW(None, None), Limit(flags=0x2000)  # KILL_ON_JOB_CLOSE
    if not job or not kernel.SetInformationJobObject(job, 9, ctypes.byref(limit), ctypes.sizeof(limit)) \
            or not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()):
        print(f"분석 프로그램을 서버와 묶지 못함: {ctypes.get_last_error()}", file=sys.stderr, flush=True)
    return job  # 닫히면 모두 끝난다. 서버가 도는 동안 열려 있다


def serve():
    ask = argparse.ArgumentParser()
    ask.add_argument("--name", help="처음에 열 결과 이름 (out/ 아래 폴더)")
    ask.add_argument("--port", type=int, default=8830)
    ask.add_argument("--host", default="127.0.0.1", help="도커 안에서만 0.0.0.0으로 바꾼다")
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
        server = Server((ask.host, ask.port), Page, first=ask.name)
    except OSError as why:
        raise SystemExit(f"{ask.port} 포트를 열지 못했습니다. 이미 켜 둔 서버가 있는지 확인해 주세요. ({why})")
    together()
    print(f"http://localhost:{ask.port}", flush=True)
    for name in ("SIGTERM", "SIGBREAK"):  # Ctrl+C가 아닌 방법으로 꺼도 아래 정리를 거친다
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.default_int_handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shelf.stop()
        server.share.kill()
        stop(server.jobs)


if __name__ == "__main__":
    serve()
