"""내보내기와 가져오기 시험: ..\\yolo-world\\.venv\\Scripts\\python -m unittest test_pack

두 컴퓨터 대신 임시 폴더 둘을 쓴다.
"""

import http.client
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

import pack
import shelf
import view
from jobs import Refused
from test_dashboard import Folder, bundle, put
from test_server import Base as ServerBase

NAME = "화면 공유 2027-01-01 10.31.30"
ROW = {"n": 1, "k": 1, "want": 2.0, "text": "문이 열린다.", "state": "placed", "why": "", "start": 2.0, "end": 3.0, "file": "001.wav", "slots": [{"start": 1, "end": 15}]}


class PackTest(Folder):
    def setUp(self):
        super().setUp()
        self.here = self.shelf()
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.far = Path(box.name)
        self.there = shelf.Shelf(self.far / "out", self.far / "videos", self.far / "parts")
        self.addCleanup(self.there.stop)

    def made(self, name=NAME, **more):
        folder = self.add(name, state={"state": "done", "error": "", "made": 5.0, "api": {"on": True, "model": "gemini-x", "voice": "windows", "tts": ""}}, **more)
        put(folder / "001" / "bundle.json", {"frames": [{"t": 0.0, "file": "0000.000.jpg", "base": True}], "speech": [{"start": 1.0, "end": 2.0, "text": "안녕"}]})
        put(folder / "narration.json", [ROW])
        put(folder / "ocr.json", {"boxes": True, "rows": [{"start": 0, "end": 1, "text": "글", "box": [0, 0, 1, 1]}]})
        put(folder / "asked.json", {"model": "gemini-x", "guide": "규칙"})
        (folder / "voice").mkdir()
        (folder / "voice" / "001.wav").write_bytes(b"wav")
        return folder

    def left(self, one):
        return [f for folder in (one.bin, one.out, one.videos) if folder.exists() for f in folder.iterdir()]

    def test_the_other_computer_sees_the_same(self):
        folder = self.made()
        (folder / "video.mp4").write_bytes(b"film")
        for extra in ("ocr.jsonl", "secret.txt"):
            (folder / extra).write_text("x")
        file = pack.export(self.here, NAME)
        names = zipfile.ZipFile(file).namelist()
        self.assertFalse({"ocr.jsonl", "secret.txt", "state.json"} & set(names))
        self.assertEqual(pack.load(self.there, file), NAME)
        row, = self.there.list()
        self.assertEqual((row["state"], row["made"], row["open"], row["thumb"], bool(row["got"])), ("done", 5.0, True, True, True))
        for tab in view.TABS.values():
            a, b = (tab(one.out / NAME, one.index(NAME)) for one in (self.here, self.there))
            self.assertEqual(a, b)
        self.assertEqual(self.there.video(NAME).read_bytes(), b"film")
        self.assertEqual((self.far / "out" / NAME / "voice" / "001.wav").read_bytes(), b"wav")
        self.assertFalse(list(self.there.bin.iterdir()))

    def test_uploaded_film_goes_along_without_its_address(self):
        self.videos.mkdir()
        (self.videos / "a.mkv").write_bytes(b"film")
        self.made("a", video=self.videos / "a.mkv")
        file = pack.export(self.here, "a")
        box = zipfile.ZipFile(file)
        self.assertFalse([n for n in box.namelist() if str(self.root).replace("\\", "\\\\").encode() in box.read(n)])
        pack.load(self.there, file)
        self.assertEqual(self.there.video("a"), self.far / "videos" / "a.mkv")
        self.there.delete("a")
        self.assertFalse(self.left(self.there))

    def test_same_name_twice_does_not_overwrite(self):
        self.made()
        file = pack.export(self.here, NAME)
        self.assertEqual([pack.load(self.there, file) for _ in range(3)], [NAME, f"{NAME} (2)", f"{NAME} (3)"])

    def test_brought_one_can_be_sent_again(self):
        self.made()
        pack.load(self.there, pack.export(self.here, NAME))
        self.assertEqual(pack.load(self.here, pack.export(self.there, NAME)), f"{NAME} (2)")

    def test_working_or_missing_one_is_not_exported(self):
        self.add("a", state={"state": "done", "error": "", "made": 1})
        self.here.write("a", state="run")
        for name, code in (("a", 409), ("없음", 404), ("..", 404)):
            with self.subTest(name), self.assertRaises(Refused) as why:
                pack.export(self.here, name)
            self.assertEqual(why.exception.status, code)

    def zip(self, change=None, more=()):
        """제대로 된 파일에서 일부를 바꾼 것. change: 이름 → 내용(None이면 뺀다)"""
        if not hasattr(self, "good"):
            self.made()
            box = zipfile.ZipFile(pack.export(self.here, NAME))
            self.good = {n: box.read(n) for n in box.namelist()}
        file = self.root / "test.zip"
        with zipfile.ZipFile(file, "w") as box:
            for n, body in [*(self.good | (change or {})).items(), *more]:
                if body is not None:
                    box.writestr(n, body)
        return file

    def test_strange_files_leave_nothing(self):
        index, told = json.loads(self.zip() and self.good["index.json"]), json.loads(self.good["test.json"])
        bad = {"밖": {"../../evil.json": b"{}"}, "절대 주소": {"/evil.json": b"{}"}, "윈도우 주소": {"001\\..\\..\\evil.jpg": b"x"}, "프로그램": {"run.py": b"x"},
               "영상 둘": {"source.mp4": b"x", "source.mkv": b"x"}, "목차 없음": {"index.json": None}, "표지 없음": {"test.json": None}, "깨진 글": {"index.json": b"{"},
               "빈 목차": {"index.json": json.dumps(index | {"buffers": []})}, "번호": {"index.json": json.dumps(index | {"buffers": [bundle("../x", 0, 1)]})},
               "숫자 아님": {"index.json": json.dumps(index | {"duration": float("nan")})}, "다른 모양": {"narration.json": b'[{"n": 1}]'},
               "다른 종류": {"test.json": json.dumps(told | {"kind": "x"})}, "새 버전": {"test.json": json.dumps(told | {"version": 2})},
               "탐지 범위": {"index.json": json.dumps(index | {"custom": {"name": "a", "ocr": "x"}})}, "깊은 글": {"ocr.json": b"[" * 200_000}}
        for what, change in bad.items():
            with self.subTest(what), self.assertRaises(Refused) as why:
                pack.load(self.there, self.zip(change))
            self.assertEqual(why.exception.status, 400)
            self.assertFalse(self.left(self.there), what)
        self.assertFalse([f for f in self.root.parent.glob("evil*")])
        with self.assertWarns(UserWarning):
            twice = self.zip(more=[("index.json", b"{}")])
        self.assertRaises(Refused, pack.load, self.there, twice)
        whole = self.zip().read_bytes()
        for body in (b"", b"not a zip", whole[:len(whole) // 2], whole.replace(b"PK\x03\x04", b"PK\x03\x05", 1)):
            self.zip().write_bytes(body)
            self.assertRaises(Refused, pack.load, self.there, self.root / "test.zip")
        self.assertFalse(self.left(self.there))

    def test_big_ones_are_refused_before_unpacking(self):
        file = self.zip({"001/0000.000.jpg": b"\0" * 5000})
        with patch.object(pack, "BIGGEST", 4000), self.assertRaises(Refused) as why:
            pack.load(self.there, file)
        self.assertEqual(why.exception.status, 413)
        with patch.object(pack, "TEXT", 10):
            self.assertRaises(Refused, pack.load, self.there, file)
        with patch.object(pack, "SPARE", 1 << 60), self.assertRaises(Refused) as why:
            pack.receive(self.there, io.BytesIO(b"x"), 1)
        self.assertEqual(why.exception.status, 507)
        with self.assertRaises(ConnectionError):
            pack.receive(self.there, io.BytesIO(b"x"), 2)
        self.assertFalse(self.left(self.there))

    def test_names_and_state_from_others_are_cleaned(self):
        told = {"kind": pack.KIND, "version": 1, "name": "../CON", "state": "run", "error": 3, "made": "x", "api": {"on": 1, "model": ["x"], "key": "k"}}
        name = pack.load(self.there, self.zip({"test.json": json.dumps(told)}))
        self.assertEqual(name, "_CON")
        state = self.there.state(name)
        self.assertEqual((state["state"], state["made"], state["api"]["on"]), ("done", 0, False))
        self.assertNotIn("key", state["api"])


class PageTest(ServerBase):
    def send(self, body, **headers):
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        line.request("POST", "/test/import", body, {"Origin": f"http://127.0.0.1:{self.port}", **headers})
        got = line.getresponse()
        body = json.loads(got.read())
        line.close()
        return got.status, body

    def test_download_and_bring_back(self):
        name = "실시간 처리 성능_게임"
        put(self.out / name / "index.json", {"video": "", "duration": 15, "buffers": [bundle(1, 0, 15)]})
        answer, body = self.get("/test/export?name=" + quote(name))
        self.assertEqual(answer.status, 200)
        self.assertIn(quote(name + ".zip"), answer.headers["Content-Disposition"])
        self.assertEqual(self.send(body, Origin="http://evil.example")[0], 403)
        self.assertEqual(self.send(body), (200, {"name": f"{name} (2)"}))
        self.assertEqual(self.code("/test/meta.json?name=" + quote(f"{name} (2)")), 200)
        self.assertEqual(self.send(b"junk")[0], 400)
        self.assertEqual(self.send(b"")[0], 400)
        self.assertEqual(self.code("/test/export?name=.."), 404)


del ServerBase, Folder
if __name__ == "__main__":
    unittest.main()
