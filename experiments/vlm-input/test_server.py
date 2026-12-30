"""서버 시험: ..\\yolo-world\\.venv\\Scripts\\python -m unittest test_server

임시 폴더를 out/ 대신 쓴다. 실제 out/은 건드리지 않는다.
"""

import http.client
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

import server
from custom import Customs
from jobs import Jobs, Refused
from share import Share

NAME = "실시간 처리 성능_게임"
VIDEO = bytes(range(256)) * 10
# prepare.py 대신 돌린다. 영상 내용이 bad면 실패, slow면 자식을 하나 띄우고 오래 걸린다
WORK = """
import pathlib, subprocess, sys, time
sys.stdout.reconfigure(encoding="utf-8")
video = pathlib.Path(sys.argv[1])
print("단계: 화면 글자 읽기", flush=True)
if video.read_bytes() == b"bad":
    sys.exit("화면이 없습니다.")
if video.read_bytes() == b"slow":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    video.with_name("pids").write_text(str(child.pid))
    time.sleep(60)
"""

COUNT = """
import json
from listen import messages
got = []
for _, _, body in messages():
    got.append(len(body))
    print(json.dumps({"state": "on", "got": got}), flush=True)
"""


def alive(pid):
    return f'"{pid}"' in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV"], capture_output=True).stdout.decode("cp949", "replace")


def wait(ready, seconds=10):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if got := ready():
            return got
        time.sleep(0.03)
    raise AssertionError("기다리던 일이 일어나지 않았다")


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root / "out"
        change = patch.object(server, "OUT", self.out)
        change.start()
        self.addCleanup(change.stop)
        (self.root / "secret.json").write_text("비밀", encoding="utf-8")
        (self.root / "index.json").write_text("비밀", encoding="utf-8")
        self.video = self.root / "원본 영상.mp4"
        self.video.write_bytes(VIDEO)
        self.make(NAME, self.video)

        self.videos = self.root / "videos"
        self.jobs = Jobs(self.videos, self.out, [sys.executable, "-X", "utf8", "-c", WORK])
        self.addCleanup(lambda: self.jobs.lock.locked() or server.stop(self.jobs))
        self.http = server.Server(("127.0.0.1", 0), server.Page, self.jobs, customs=Customs(self.root / "custom.json"))
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)

    def make(self, name, video):
        folder = self.out / name / "001"
        folder.mkdir(parents=True)
        index = json.dumps({"video": str(video), "buffers": []}, ensure_ascii=False)
        (folder.parent / "index.json").write_text(index, encoding="utf-8")
        (folder / "bundle.json").write_text("{}", encoding="utf-8")
        (folder / "send.txt").write_text("[프레임 0.0초]\n<b>글</b>", encoding="utf-8")
        (folder / "0000.000.jpg").write_bytes(b"jpg")
        (folder / "memo.md").write_text("비밀", encoding="utf-8")
        return folder

    def get(self, path, **headers):
        # http.client는 주소를 고치지 않고 그대로 보낸다 (../ 도 그대로)
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        line.request("GET", path, headers={k.replace("_", "-"): v for k, v in headers.items()})
        answer = line.getresponse()
        body = answer.read()
        line.close()
        return answer, body

    def code(self, path, **headers):
        return self.get(path, **headers)[0].status

class ServerTest(Base):
    def test_page_and_names(self):
        answer, body = self.get("/")
        self.assertEqual((answer.status, answer.getheader("Content-Type")), (200, "text/html; charset=utf-8"))
        self.assertIn("<!DOCTYPE html>", body.decode())
        self.assertEqual(json.loads(self.get("/names.json")[1]), {"names": [NAME], "first": None, "vlm": ""})

    def send(self, path, body=b"", origin=True):
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        line.request("POST", path, body, {"Origin": f"http://127.0.0.1:{self.port}"} if origin else {})
        answer = line.getresponse()
        got = json.loads(answer.read())
        line.close()
        return answer.status, got

    def test_custom_settings(self):
        one = {"name": "배그 [1]", "ocr": [{"name": "댓글", "box": [0, 0, 0.5, 0.5]}], "pixel": [], "object": None}
        body = json.dumps(one).encode()
        self.assertEqual(self.send("/custom", body, origin=False)[0], 403)
        code, got = self.send("/custom", body)
        self.assertEqual((code, got["saved"], len(got["customs"])), (200, "배그 1", 1))
        self.assertEqual(self.send("/custom", body)[0], 409)
        self.assertEqual(self.send(f"/custom?was={quote('배그 1')}", body)[0], 200)
        for bad in (b"{", b"[]", b"null", b"[" * 60000):
            self.assertEqual(self.send("/custom", bad)[0], 400)
        self.assertEqual(self.send("/custom", b" " * 70000)[0], 413)
        self.assertEqual(self.send("/live/start?custom=x")[0], 404)
        self.assertEqual(self.send("/upload?name=a.mp4&custom=x", b"a")[0], 404)
        self.assertEqual(self.jobs.view(), [])
        self.assertEqual(self.send("/live/custom?name=x")[0], 410)
        self.assertEqual(self.send(f"/custom/delete?name={quote('배그 1')}")[1]["customs"], [])
        self.assertEqual(json.loads(self.get("/custom.json")[1])["customs"], [])

    def test_empty(self):
        with patch.object(server, "OUT", self.root / "없는 폴더"):
            self.assertEqual(json.loads(self.get("/names.json")[1])["names"], [])
            self.assertEqual(self.code("/out/x/index.json"), 404)

    def test_result_files_with_korean_and_spaces(self):
        base = f"/out/{quote(NAME)}/"
        for rest, kind in {
            "index.json": "application/json; charset=utf-8",
            "001/bundle.json": "application/json; charset=utf-8",
            "001/send.txt": "text/plain; charset=utf-8",
            "001/0000.000.jpg": "image/jpeg",
        }.items():
            answer, body = self.get(base + rest)
            self.assertEqual((answer.status, answer.getheader("Content-Type")), (200, kind), rest)
            self.assertEqual(body, (self.out / NAME / rest).read_bytes(), rest)
        for rest in ("", "001", "001/", "001/memo.md", "002/bundle.json", "001/0001.000.jpg"):
            self.assertEqual(self.code(base + rest), 404, rest)

    def test_cannot_leave_out(self):
        name = quote(NAME)
        for path in (
            "/../secret.json", "/out/../secret.json", "/out/../index.json", "/out/./index.json", "/out//index.json",
            f"/out/{name}/../../secret.json", f"/out/{name}/001/../../../secret.json",
            "/out/%2e%2e/index.json", "/out/..%2findex.json", "/out/%2e%2e%2fsecret.json", "/out/..%5cindex.json",
            f"/out/{name}/%2e%2e/%2e%2e/secret.json", f"/out/{name}/..%5c..%5csecret.json",
            f"/out/{name}/001%5cbundle.json", f"/out/{name}/%252e%252e/index.json",
            f"/out/{quote(str(self.root), safe='')}/index.json", f"/out/{quote(self.root.as_posix(), safe='')}/index.json",
            f"/out/{name}/{quote(str(self.root / 'secret.json'), safe='')}", f"/out/{name}//{quote((self.root / 'secret.json').as_posix())}",
            f"/out/{name}/index.json%00", f"/out/{name}/index.json::$DATA", f"/out/{name}/index.json%0a",
            f"/out/{name}./index.json", f"/out/%5c%5clocalhost%5cc$/index.json",
            f"/video?name={quote('../')}", f"/video?name={quote(str(self.video))}", "/video?name=..", "/video",
            "/server.py", "/common.py", "/out", "/out/",
        ):
            answer, body = self.get(path)
            self.assertEqual(answer.status, 404, path)
            self.assertNotIn("비밀".encode(), body, path)

    @unittest.skipUnless(sys.platform == "win32", "윈도우 폴더 연결")
    def test_linked_folder_outside(self):
        away = self.root / "밖"
        away.mkdir()
        (away / "index.json").write_text("비밀", encoding="utf-8")
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(self.out / "link"), str(away)], capture_output=True)
        self.assertEqual(made.returncode, 0)
        self.addCleanup((self.out / "link").rmdir)
        self.assertEqual(self.code("/out/link/index.json"), 404)

    def test_other_sites_are_refused(self):
        self.assertEqual(self.code("/names.json", Host="evil.example"), 403)
        self.assertEqual(self.code("/names.json", Host=f"evil.example:{self.port}"), 403)
        self.assertEqual(self.code("/names.json", Origin="http://evil.example"), 403)
        self.assertEqual(self.code("/names.json", Origin="null"), 403)
        self.assertEqual(self.code("/names.json", Host=f"localhost:{self.port}"), 200)
        self.assertEqual(self.code("/names.json", Origin=f"http://127.0.0.1:{self.port}"), 200)

    def test_video_parts(self):
        path, size = f"/video?name={quote(NAME)}", len(VIDEO)
        answer, body = self.get(path)
        self.assertEqual((answer.status, answer.getheader("Accept-Ranges"), body), (200, "bytes", VIDEO))
        for want, start, end in (
            ("bytes=0-", 0, size - 1), ("bytes=10-19", 10, 19), ("bytes=2559-", size - 1, size - 1),
            ("bytes=100-999999", 100, size - 1), ("bytes=-5", size - 5, size - 1), ("bytes=-999999", 0, size - 1),
        ):
            answer, body = self.get(path, Range=want)
            self.assertEqual(answer.status, 206, want)
            self.assertEqual(answer.getheader("Content-Range"), f"bytes {start}-{end}/{size}", want)
            self.assertEqual(body, VIDEO[start:end + 1], want)
        for want in ("bytes=2560-", "bytes=9-3", "bytes=-0"):
            answer, body = self.get(path, Range=want)
            self.assertEqual((answer.status, answer.getheader("Content-Range"), body), (416, f"bytes */{size}", b""), want)
        for want in ("bytes=-", "bytes=a-b", "items=0-3", "bytes=0-1,4-5"):  # 모르는 요청은 전부 보낸다
            self.assertEqual(self.get(path, Range=want)[1], VIDEO, want)

    def test_video_that_cannot_be_served(self):
        self.make("없는 영상", self.root / "없음.mp4")
        self.make("영상 아님", self.root / "secret.json")
        (self.make("깨짐", self.video).parent / "index.json").write_text("{", encoding="utf-8")
        (self.make("목록", self.video).parent / "index.json").write_text("[]", encoding="utf-8")
        for name in ("없는 영상", "영상 아님", "깨짐", "목록", "없는 결과"):
            self.assertEqual(self.code(f"/video?name={quote(name)}"), 404, name)

    def test_same_port_twice(self):
        with self.assertRaises(OSError):
            server.Server(("127.0.0.1", self.port), server.Page, self.jobs)

    def post(self, name, body=b"ok", path="/upload", every="2", **headers):
        """헤더 값이 None이면 그 헤더를 빼고 보낸다."""
        host = f"localhost:{self.port}"
        head = {"Host": host, "Origin": f"http://{host}", "Content-Length": len(body)}
        head |= {k.replace("_", "-"): v for k, v in headers.items()}
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(line.close)
        line.putrequest("POST", f"{path}?name={quote(name, safe='')}&every={every}", skip_host=True, skip_accept_encoding=True)
        for key, value in head.items():
            if value is not None:
                line.putheader(key, str(value))
        line.endheaders(body)
        answer = line.getresponse()
        return answer.status, json.loads(answer.read()), answer

    def nothing_left(self):
        self.assertEqual((self.jobs.view(), list(self.videos.iterdir()) if self.videos.exists() else []), ([], []))

    def test_upload(self):
        code, got, _ = self.post("게임.mp4", VIDEO, every="3")
        self.assertEqual((code, got), (200, {"name": "게임"}))
        self.assertEqual((self.videos / "게임.mp4").read_bytes(), VIDEO)
        self.assertEqual(self.jobs.jobs[0]["every"], 3.0)
        done = wait(lambda: [j for j in json.loads(self.get("/jobs.json")[1])["jobs"] if j["state"] == "done"])
        self.assertEqual({k: done[0][k] for k in ("name", "step", "error")}, {"name": "게임", "step": "화면 글자 읽기", "error": ""})
        self.assertEqual(type(done[0]["seconds"]), int)

    def test_upload_names(self):
        for raw, want in (("내 영상 100%.mp4", "내 영상 100%"), ("a+b&every=9#c.MKV", "a+b&every=9#c"),
                          ("../../밖.mp4", "밖"), ("내 영상 100%.mp4", "내 영상 100% (2)"), ("%2e%2e.webm", "%2e%2e")):
            code, got, _ = self.post(raw)
            self.assertEqual((code, got), (200, {"name": want}), raw)
        self.assertEqual({p.parent for p in self.videos.iterdir()}, {self.videos})

    def test_upload_failure_reason(self):
        self.post("깨짐.mp4", b"bad")
        failed = wait(lambda: [j for j in self.jobs.view() if j["state"] == "fail"])
        self.assertEqual(failed[0]["error"], "화면이 없습니다.")

    def test_upload_refused(self):
        host = f"localhost:{self.port}"
        big = bytes(5 << 20)  # 다 읽지 않은 본문이 남아도 까닭이 전해져야 한다
        for want, name, body, more in (
            (400, "a.exe", big, {}), (400, "", b"x", {}), (400, "a.mp4", b"", {}),
            (400, "a.mp4", big, {"every": "9"}), (400, "a.mp4", b"x", {"every": "x"}), (400, "a.mp4", b"x", {"every": "nan"}),
            (411, "a.mp4", b"", {"Content_Length": None}), (411, "a.mp4", b"", {"Content_Length": "abc"}),
            (411, "a.mp4", b"", {"Content_Length": "-5"}), (411, "a.mp4", b"", {"Content_Length": "1_0"}),
            (411, "a.mp4", b"1\r\nx\r\n0\r\n\r\n", {"Content_Length": None, "Transfer_Encoding": "chunked"}),
            (413, "a.mp4", b"", {"Content_Length": str((2 << 30) + 1)}),
            (403, "a.mp4", b"x", {"Origin": None}), (403, "a.mp4", b"x", {"Origin": "null"}),
            (403, "a.mp4", b"x", {"Origin": "http://evil.example"}), (403, "a.mp4", b"x", {"Origin": f"https://{host}"}),
            (403, "a.mp4", b"x", {"Origin": f"http://127.0.0.1:{self.port}"}),  # 화면의 주소와 다르다
            (403, "a.mp4", b"x", {"Host": "evil.example", "Origin": "http://evil.example"}),
            (404, "a.mp4", b"x", {"path": "/jobs.json"}),
        ):
            with self.subTest(name=name, more=more):
                code, got, answer = self.post(name, body, **more)
                self.assertEqual((code, answer.getheader("Connection")), (want, "close"))
                self.assertRegex(got["error"], "[가-힣]")
                self.nothing_left()
        self.assertEqual(self.code("/names.json"), 200)

    def test_upload_disk_errors(self):
        for why, want in ((Refused(507, "디스크에 남은 공간이 모자랍니다."), 507), (OSError(28, "가득 참"), 500)):
            with patch.object(self.jobs, "save", side_effect=why):
                self.assertEqual(self.post("a.mp4", bytes(3 << 20))[0], want)

    def test_cut_upload(self):
        host = f"localhost:{self.port}"
        with socket.create_connection(("127.0.0.1", self.port)) as line:
            line.sendall(f"POST /upload?name=a.mp4 HTTP/1.1\r\nHost: {host}\r\nOrigin: http://{host}\r\n"
                         "Content-Length: 5000000\r\n\r\n".encode() + bytes(2000000))
            wait(lambda: self.videos.exists() and list(self.videos.iterdir()))
        wait(lambda: not list(self.videos.iterdir()))
        self.nothing_left()

    @unittest.skipUnless(sys.platform == "win32", "윈도우 프로세스")
    def test_stop_ends_children(self):
        self.post("a.mp4", b"slow")
        self.post("b.mp4")
        child = int(wait(lambda: (self.videos / "pids").exists() and (self.videos / "pids").read_text()))
        parent = self.jobs.now.pid
        self.assertTrue(alive(parent) and alive(child))
        server.stop(self.jobs)
        self.assertFalse(alive(parent) or alive(child))
        self.assertEqual([j["state"] for j in self.jobs.jobs], ["fail", "wait"])  # 기다리던 것은 시작하지 않는다


class LiveTest(Base):
    """화면 공유 주소. live.py 대신 받은 것을 세기만 하는 프로그램을 돌린다."""

    def setUp(self):
        super().setUp()
        self.http.share = Share(self.jobs.gpu, self.out, [sys.executable, "-X", "utf8", "-c", COUNT])
        self.addCleanup(self.http.share.kill)

    def post(self, path, body=b"", origin=None):
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        line.request("POST", path, body, {"Origin": origin or f"http://127.0.0.1:{self.port}"})
        answer = line.getresponse()
        got = json.loads(answer.read())
        line.close()
        return answer.status, got

    def test_share_from_start_to_stop(self):
        code, got = self.post("/live/start?every=2")
        self.assertEqual(code, 200)
        who = "?name=" + quote(got["name"])
        self.assertEqual(self.post("/live/start?every=2")[0], 409)
        self.assertEqual(self.post("/live/frame" + who, b"jpeg")[0], 200)
        self.assertEqual(self.post("/live/sound" + who, bytes(8000))[0], 200)
        self.assertEqual(self.post("/live/alive" + who)[0], 200)
        self.assertEqual(self.post("/live/frame?name=x", b"jpeg")[0], 410)
        self.assertEqual(self.post("/live/alive" + who, b"x")[0], 413)
        wait(lambda: json.loads(self.get("/live.json")[1]).get("got") == [4, 8000, 0])
        self.assertEqual(self.post("/live/stop" + who)[0], 200)
        wait(lambda: json.loads(self.get("/live.json")[1])["state"] == "done")
        self.assertEqual(self.post("/live/stop" + who)[0], 410)

    def test_other_sites_and_strange_values_cannot_start_it(self):
        self.assertEqual(self.post("/live/start", origin="http://evil.example")[0], 403)
        self.assertEqual(self.post("/live/start?every=0.1")[0], 400)
        self.assertEqual(self.post("/live/other")[0], 404)
        self.assertEqual(json.loads(self.get("/live.json")[1])["state"], "none")


if __name__ == "__main__":
    unittest.main()
