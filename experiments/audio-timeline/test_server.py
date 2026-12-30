"""영상 넣기 시험: python -m unittest test_server

처리 명령은 가짜로 바꾸고 폴더도 임시 폴더를 쓴다. 실제 videos/와 out/은 건드리지 않는다.
"""

import http.client
import json
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.parse import quote, urlencode

import server

# 가짜 처리: 영상 내용이 bad면 실패, slow면 잠깐 쉰다. 시작과 끝을 log에 적는다.
FAKE = """
import json, sys, time
from pathlib import Path
video, out, log = map(Path, sys.argv[1:4])
def note(what):
    with log.open("a", encoding="utf-8") as f: f.write(what + " " + video.stem + "\\n")
note("start")
body = video.read_bytes()
if body == b"slow": time.sleep(0.5)
if body == b"bad": raise ValueError("소리가 없는 파일입니다.")
out.write_text(json.dumps({"file": video.name, "args": sys.argv[4:]}), encoding="utf-8")
out.with_suffix(".txt").write_text("x", encoding="utf-8")
note("end")
"""


class NameTest(unittest.TestCase):
    def test_clean(self):
        for raw, want in {
            "../../a/영상.MP4": ("영상", ".mp4"),
            "C:\\temp\\x.mov": ("x", ".mov"),
            'a<b>:"|?*.wav': ("a_b______", ".wav"),
            "줄\n바꿈\0.mp3": ("줄바꿈", ".mp3"),
            "con.mp4": ("_con", ".mp4"),
            "nul.x.mp4": ("_nul.x", ".mp4"),
            " . .mp4": ("영상", ".mp4"),
            "가" * 300 + ".mkv": ("가" * 80, ".mkv"),
            "\u1100\u1161.webm": ("가", ".webm"),  # 맥에서 풀어 쓴 한글
        }.items():
            with self.subTest(raw=raw):
                self.assertEqual(server.clean_name(raw), want)

    def test_bad_extension(self):
        for raw in ("a.exe", "a", "", "...mp4", ".mp4", "a.mp4/", "a.mp4.html", "a.mp4:x"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                server.clean_name(raw)

    def test_reason(self):
        self.assertEqual(server.reason("Traceback\nValueError: 소리가 없는 파일입니다.\n"), "소리가 없는 파일입니다.")
        self.assertIn("읽을 수 없습니다", server.reason("av.error.InvalidDataError: Invalid data found"))
        self.assertTrue(server.reason(""))


class UploadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = server.VIDEO_DIRS[:], server.OUT, server.command
        threading.Thread(target=server.worker, daemon=True).start()
        cls.http = server.Server(("127.0.0.1", 0), server.Handler)
        cls.port = cls.http.server_port
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        server.VIDEO_DIRS[:], server.OUT, server.command = cls.old

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.other, self.videos, self.out, self.log = root / "other", root / "videos", root / "out", root / "log"
        for d in (self.other, self.videos, self.out):
            d.mkdir()
        server.VIDEO_DIRS[:], server.OUT = [self.other, self.videos], self.out
        server.command = lambda video, out, *rest: [
            sys.executable, "-X", "utf8", "-c", FAKE, str(video), str(out), str(self.log), *rest]
        server.JOBS.clear()

    def ask(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(method, path, body, {"Origin": f"http://127.0.0.1:{self.port}", **(headers or {})})
            r = c.getresponse()
            return r.status, r.read(), r.headers
        finally:
            c.close()

    def upload(self, name, body=b"ok", headers=None, **options):
        status, text, _ = self.ask("POST", "/upload?" + urlencode({"name": name, **options}), body, headers)
        return status, json.loads(text) if status == 200 else text.decode()

    def jobs(self):
        return json.loads(self.ask("GET", "/jobs")[1])

    def names(self, folder):
        return sorted(f.name for f in folder.iterdir())

    def test_success(self):
        status, job = self.upload("내 영상.mp4", speakers="2", language="ko", model="qwen3", hint="작업실  장면")
        self.assertEqual((status, job["name"]), (200, "내 영상"))
        server.QUEUE.join()
        self.assertEqual(self.jobs()[0]["state"], "done")
        self.assertEqual(self.names(self.videos), ["내 영상.mp4"])
        self.assertEqual(self.names(self.out), ["내 영상.json", "내 영상.txt"])
        self.assertEqual(json.loads(self.ask("GET", "/list")[1]), ["내 영상"])
        self.assertEqual(json.loads(self.ask("GET", "/result/" + quote("내 영상"))[1])["args"], ["2", "ko", "qwen3", "작업실 장면"])

    def test_never_overwrites(self):
        (self.other / "A.mov").write_bytes(b"1")
        (self.videos / "b.mp4").write_bytes(b"2")
        (self.out / "c.txt").write_bytes(b"3")
        self.assertEqual([self.upload(n)[1]["name"] for n in ("a.mp4", "a.mp4", "b.wav", "c.mp4")],
                         ["a (2)", "a (3)", "b (2)", "c (2)"])
        server.QUEUE.join()
        self.assertEqual([p.read_bytes() for p in (self.other / "A.mov", self.videos / "b.mp4", self.out / "c.txt")],
                         [b"1", b"2", b"3"])

    def test_result_made_meanwhile_is_kept(self):
        self.upload("first.mp4", b"slow")
        self.upload("late.mp4")
        (self.out / "late.json").write_text("mine")
        server.QUEUE.join()
        self.assertEqual((self.out / "late.json").read_text(), "mine")
        self.assertEqual(self.jobs()[1]["state"], "fail")

    def test_same_name_at_once(self):
        got = []
        threads = [threading.Thread(target=lambda: got.append(self.upload("x.mp4")[1]["name"])) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        server.QUEUE.join()
        self.assertEqual(sorted(got), ["x", "x (2)", "x (3)", "x (4)", "x (5)"])

    def test_refuses(self):
        good = f"http://127.0.0.1:{self.port}"
        cases = [
            ("a.exe", b"x", {}, {}, 400),
            ("a.mp4", b"", {}, {}, 400),
            ("a.mp4", b"x", {}, {"speakers": "0"}, 400),
            ("a.mp4", b"x", {}, {"speakers": "2 --model"}, 400),
            ("a.mp4", b"x", {}, {"language": "--out"}, 400),
            ("a.mp4", b"x", {}, {"model": "../x"}, 400),
            ("a.mp4", b"x", {}, {"hint": "가" * 301}, 400),
            ("a.mp4", None, {"Content-Length": str(server.MAX_SIZE + 1)}, {}, 413),
            ("a.mp4", b"x", {"Origin": "https://evil.example"}, {}, 403),
            ("a.mp4", b"x", {"Origin": "null"}, {}, 403),
            ("a.mp4", b"x", {"Origin": "http://127.0.0.1:1"}, {}, 403),
            ("a.mp4", b"x", {"Origin": good + ".evil.example"}, {}, 403),
            ("a.mp4", b"x", {"Host": "evil.example"}, {}, 403),
        ]
        for name, body, headers, options, want in cases:
            with self.subTest(headers=headers, options=options, name=name):
                self.assertEqual(self.upload(name, body, headers, **options)[0], want)
        self.assertEqual((self.names(self.videos), self.jobs()), ([], []))

    def test_missing_origin(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/upload?name=a.mp4", b"x")
        self.assertEqual(c.getresponse().status, 403)
        c.close()

    def test_localhost_is_allowed(self):
        host = f"localhost:{self.port}"
        self.assertEqual(self.upload("a.mp4", headers={"Host": host, "Origin": "http://" + host})[0], 200)
        server.QUEUE.join()

    def test_one_at_a_time_in_order(self):
        for n in "abc":
            self.upload(n + ".mp4", b"slow")
        deadline = time.time() + 10
        while self.jobs()[0]["state"] == "wait" and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual([j["state"] for j in self.jobs()], ["run", "wait", "wait"])
        server.QUEUE.join()
        self.assertEqual(self.log.read_text(encoding="utf-8").split("\n")[:-1],
                         ["start a", "end a", "start b", "end b", "start c", "end c"])

    def test_failure_is_shown_and_next_runs(self):
        job = self.upload("bad.mp4", b"bad")[1]
        self.upload("good.mp4")
        server.QUEUE.join()
        first, second = self.jobs()
        self.assertEqual((first["state"], first["error"]), ("fail", "소리가 없는 파일입니다."))
        self.assertEqual(second["state"], "done")
        self.assertEqual(self.names(self.out), ["good.json", "good.txt"])
        self.ask("POST", "/dismiss?id=" + job["id"])
        self.assertEqual([j["name"] for j in self.jobs()], ["good"])

    def test_missing_program(self):
        server.command = lambda *a: [str(self.out / "none.exe")]
        self.upload("a.mp4")
        server.QUEUE.join()
        self.assertEqual(self.jobs()[0]["state"], "fail")

    def test_cut_upload_removes_only_its_temp(self):
        (self.videos / ".upload-other.part").write_bytes(b"other")
        with socket.create_connection(("127.0.0.1", self.port)) as s:
            host = f"127.0.0.1:{self.port}"
            s.sendall(f"POST /upload?name=a.mp4 HTTP/1.1\r\nHost: {host}\r\nOrigin: http://{host}\r\n"
                      "Content-Length: 5000000\r\n\r\n".encode() + b"x" * 2000000)
            deadline = time.time() + 10
            while len(self.names(self.videos)) < 2 and time.time() < deadline:
                time.sleep(0.02)
            self.assertEqual(len(self.names(self.videos)), 2)
        while len(self.names(self.videos)) > 1 and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual(self.names(self.videos), [".upload-other.part"])
        self.assertEqual(self.jobs(), [])

    def test_type_and_range(self):
        for ext, kind in server.TYPES.items():
            (self.videos / f"v{ext}").write_bytes(b"0123456789")
            (self.out / f"{ext[1:]}.json").write_text(json.dumps({"file": f"v{ext}"}))
            with self.subTest(ext=ext):
                status, body, headers = self.ask("GET", f"/video/{ext[1:]}", headers={"Range": "bytes=2-4"})
                self.assertEqual((status, body, headers["Content-Type"]), (206, b"234", kind))
                self.assertEqual(headers["Content-Range"], "bytes 2-4/10")
        self.assertEqual(self.ask("GET", "/video/mp4")[1], b"0123456789")

    def test_half_written_result_is_skipped(self):
        (self.out / "half.json").write_text('{"file": ')
        self.assertEqual(self.ask("GET", "/list")[1], b"[]")


if __name__ == "__main__":
    unittest.main()
