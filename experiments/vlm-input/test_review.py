import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import quote

import av

import review
import server
import vlm
from review import Review, Server, segments
from test_onair import segment

NAME = "워커 보관 2026-12-30"
LINE = {"n": 1, "sent": 15, "text": "문이 열린다.", "at": 2.0, "duration": 1.5, "result": "올림"}


class Base(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.folder = Path(box.name) / "out" / NAME
        for n in (1, 2):
            (self.folder / f"{n:03d}").mkdir(parents=True)
            (self.folder / f"{n:03d}" / "bundle.json").write_text("{}", encoding="utf-8")
        (self.folder / "001" / "send.txt").write_text("[말] 네", encoding="utf-8")
        (self.folder / "001" / "answer.json").write_text('{"say": "문이 열린다."}', encoding="utf-8")
        buffers = [{"n": n, "start": n * 15 - 15, "end": n * 15, "asked": n == 1, "skip": "", "slots": []} for n in (1, 2)]
        (self.folder / "index.json").write_text(json.dumps({"duration": 30, "buffers": buffers}), encoding="utf-8")
        (self.folder / "onair.jsonl").write_text(
            "\n".join(json.dumps(x, ensure_ascii=False) for x in ({"live": "t1", "result": "맡음", "model": "대본"}, LINE, {"part": 3, "result": "올림"})) + '\n{"n": 2, "te',
            encoding="utf-8")
        with (self.folder / "onair.jsonl").open("ab") as f:
            f.write("문".encode()[:2])  # 글자 가운데서 끊긴 줄
        change = mock.patch.object(server, "OUT", self.folder.parent)
        change.start()
        self.addCleanup(change.stop)
        self.review = Review()


class Reading(Base):
    def test_line_is_put_next_to_its_bundle(self):
        one = self.review.one(NAME)
        self.assertEqual((one["live"], one["model"], one["video"]), ("t1", "대본", False))
        self.assertEqual([b["line"] for b in one["buffers"]], [LINE, None])
        self.assertEqual(one["buffers"][0]["answer"]["say"], "문이 열린다.")
        self.assertEqual([(x["told"], x["graded"]) for x in self.review.list()], [(1, 0)])
        self.assertIsNone(self.review.one("../out"))

    def test_note_is_kept_and_a_broken_file_is_not_overwritten(self):
        self.review.note(NAME, 1, lambda x: x.update(verdict="good"))
        self.review.note(NAME, 2, lambda x: x.update(verdict="bad"))
        self.assertEqual(self.review.one(NAME)["notes"], {"1": {"verdict": "good"}, "2": {"verdict": "bad"}})
        self.assertIsNone(self.review.note(NAME, 9, lambda x: None))
        (self.folder / "review.json").write_text("{", encoding="utf-8")
        self.assertTrue(self.review.one(NAME)["broken"])
        with mock.patch.object(vlm, "request") as asked, self.assertRaises(ValueError):
            self.review.again(NAME, 1, "gemini-3.5-flash-lite", "짧게")
        asked.assert_not_called()  # 남길 수 없는 답에 돈을 쓰지 않는다
        with self.assertRaises(ValueError):
            self.review.note(NAME, 1, lambda x: None)
        self.assertEqual((self.folder / "review.json").read_text(encoding="utf-8"), "{")


class Video(Base):
    def test_segments_become_one_video_that_starts_at_zero(self):
        folder = self.folder / "video"
        folder.mkdir()
        for k in range(3):
            (folder / f"{k + 7:06}.ts").write_bytes(segment(k + 5))
        (folder / "000008-ad.ts").write_bytes(segment(6))
        self.assertEqual([x.name for x in segments(self.folder, True)], ["000007.ts", "000008-ad.ts", "000009.ts"])
        self.assertEqual([x.name for x in segments(self.folder, False)], ["000007.ts", "000008.ts", "000009.ts"])
        with av.open(str(self.review.video(NAME, True))) as box:
            times = [f.time for f in box.decode(video=0)]
        self.assertEqual(len(times), 30)
        self.assertAlmostEqual(times[0], 0, places=2)
        self.assertAlmostEqual(times[-1], 2.9, places=2)
        with av.open(str(self.folder / "video" / "mixed.mp4")) as box:
            heard = [f.time for f in box.decode(audio=0)]
        self.assertAlmostEqual(heard[-1], 3, delta=0.1)

    def test_new_segments_are_added_to_a_video_made_earlier(self):
        folder = self.folder / "video"
        folder.mkdir()
        (folder / "000001.ts").write_bytes(segment(0))
        first = self.review.video(NAME, True).stat().st_size
        (folder / "000002.ts").write_bytes(segment(1))
        second = self.review.video(NAME, True).stat().st_size
        self.assertGreater(second, first)
        made = review.join

        def slow(files, out):  # 잇는 동안 조각이 하나 더 온다
            made(files, out)
            (folder / "000004.ts").write_bytes(segment(3))

        (folder / "000003.ts").write_bytes(segment(2))
        with mock.patch.object(review, "join", slow):
            third = self.review.video(NAME, True).stat().st_size
        self.assertGreater(self.review.video(NAME, True).stat().st_size, third)


class Asking(Base):
    def setUp(self):
        super().setUp()
        self.server = Server(("127.0.0.1", 0), self.review)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.host = f"127.0.0.1:{self.server.server_port}"

    def ask(self, path, body=None, origin=True):
        link = http.client.HTTPConnection(self.host, timeout=10)
        self.addCleanup(link.close)
        head = {"Origin": f"http://{self.host}"} if origin is True else {"Origin": origin} if origin else {}
        link.request("POST" if body is not None else "GET", path, None if body is None else json.dumps(body), head)
        got = link.getresponse()
        return got.status, got.read()

    def test_only_this_page_can_write(self):
        body = {"name": NAME, "n": 1, "verdict": "good"}
        for origin in ("http://evil.test", ""):
            self.assertEqual(self.ask("/note", body, origin)[0], 403)
        self.assertEqual(self.ask("/note", body)[0], 200)
        self.assertEqual(self.review.one(NAME)["notes"]["1"]["verdict"], "good")
        for bad in ({**body, "verdict": "?"}, {**body, "n": "1"}, {**body, "fixed": 3}, []):
            self.assertEqual(self.ask("/note", bad)[0], 400)
        self.assertEqual(self.ask("/note", {**body, "name": ".."})[0], 404)

    def test_pages_and_materials_are_served(self):
        self.assertEqual(self.ask("/")[0], 200)
        self.assertEqual(json.loads(self.ask("/list.json")[1])["lives"][0]["name"], NAME)
        self.assertEqual(self.ask(f"/out/{quote(NAME)}/001/send.txt"), (200, "[말] 네".encode()))
        self.assertEqual(self.ask(f"/out/{quote(NAME)}/onair.jsonl")[0], 404)
        self.assertEqual(self.ask(f"/join.json?name={quote(NAME)}")[0], 404)
        (self.folder / "video").mkdir()
        (self.folder / "video" / "000001.ts").write_bytes(segment(0))
        self.assertEqual(self.ask(f"/video?name={quote(NAME)}")[0], 404)  # 아직 잇지 않았다
        self.assertEqual(self.ask(f"/join.json?name={quote(NAME)}")[0], 200)
        self.assertIn(b"ftyp", self.ask(f"/video?name={quote(NAME)}")[1][:12])

    def test_asking_again_keeps_every_answer_and_needs_the_switch(self):
        body = {"name": NAME, "n": 1, "model": "gemini-3.5-flash-lite", "guide": "짧게"}
        with mock.patch.object(vlm, "request", side_effect=[([{"at": 5.0, "text": "새 해설"}], "메모"), vlm.Failed("한도")]) as asked:
            self.assertEqual(self.ask("/again", body)[0], 409)
            self.review.client = object()
            self.assertEqual(self.ask("/again", {**body, "n": 2})[0], 404)  # 보낸 적이 없는 묶음
            self.assertEqual(self.ask("/again", {**body, "model": "../x"})[0], 400)
            self.assertEqual(asked.call_count, 0)
            self.ask("/again", body)
            tries = json.loads(self.ask("/again", body)[1])["tries"]
        self.assertEqual([(x.get("say"), x.get("error"), x["guide"]) for x in tries], [("새 해설", None, "짧게"), (None, "한도", "짧게")])
        self.assertEqual(asked.call_args[0][2:], ("gemini-3.5-flash-lite", "짧게"))


if __name__ == "__main__":
    unittest.main()
