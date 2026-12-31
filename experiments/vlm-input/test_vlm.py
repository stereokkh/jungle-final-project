import base64
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import numpy as np

import vlm
from bundle import Bundler


def bundler(folder, seconds=31):
    b = Bundler(Path(folder), (160, 90))
    done = [d for i in range(seconds * 10) if (d := b.feed(i / 10, np.full((90, 160, 3), i % 255, np.uint8)))]
    return b, done


class Asking(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.b, self.done = bundler(folder.name)
        self.out = Path(folder.name)

    def test_every_picture_follows_its_own_line(self):
        folder = self.out / "002"
        got, one = vlm.parts(folder), json.loads((folder / "bundle.json").read_text(encoding="utf-8"))
        frames = [one["before"], *one["frames"]]
        pictures = [p for p in got if p["type"] == "image"]
        self.assertEqual(len(pictures), len(frames))
        for i, p in enumerate(got):
            if p["type"] == "image":
                f = next(f for f in frames if got[i - 1]["text"].endswith(f"[프레임 {f['t']:.1f}초]"))
                self.assertEqual(base64.b64decode(p["data"]), (folder / f["file"]).read_bytes())
        whole = "\n".join(p["text"] for p in got if p["type"] == "text")
        self.assertEqual(whole.split(), (folder / "send.txt").read_text(encoding="utf-8").split())

    def test_answers_reach_the_history_and_failures_do_not(self):
        def call(folder):
            if folder.name == "002":
                raise vlm.Failed("한도")
            return "차가 멈춘다.", "차에 탔다"

        t = vlm.Teller(self.out, call)
        self.addCleanup(t.close)
        for d in self.done:
            t.ask(d)
        t.take(self.b, 5)
        self.assertEqual([x["say"] for x in self.b.history.look()["recent"]], ["차가 멈춘다.", None])
        first, second = (json.loads((self.out / n / "answer.json").read_text(encoding="utf-8")) for n in ("001", "002"))
        self.assertEqual((first["say"], first["memo"], second["error"]), ("차가 멈춘다.", "차에 탔다", "한도"))
        self.assertEqual((t.waiting, t.answers, t.error), (0, 2, "한도"))

    def test_several_lines_are_kept_in_order_without_empty_ones(self):
        told = [{"at": 9, "text": " 둘 "}, {"at": 5.04, "text": "하나"}, {"at": 7, "text": " "}, {"at": 6, "text": "총을 쏜다", "heard": True}]
        t = vlm.Teller(self.out, lambda folder: (told, "메모"))
        self.addCleanup(t.close)
        t.ask(self.done[0])
        [got] = t.take(self.b, 5)
        want = [{"at": 5.04, "text": "하나", "heard": False}, {"at": 6.0, "text": "총을 쏜다", "heard": True}, {"at": 9.0, "text": "둘", "heard": False}]
        self.assertEqual((got["text"], got["lines"]), ("하나 둘", want))
        one = json.loads((self.out / "001" / "answer.json").read_text(encoding="utf-8"))
        self.assertEqual((one["say"], one["lines"]), ("하나 둘", want))
        self.assertEqual((vlm.tidy([]), len(vlm.tidy([{"at": i, "text": "글"} for i in range(9)]))), ([], vlm.MOST))

    def test_bad_key_stops_asking_and_skipped_bundles_are_never_sent(self):
        asked = []

        def call(folder):
            asked.append(folder.name)
            raise vlm.Failed("키", True)

        t = vlm.Teller(self.out, call)
        self.addCleanup(t.close)
        t.ask({**self.done[0], "asked": False})
        t.ask(self.done[0])
        t.take(self.b, 5)
        t.ask(self.done[1])
        self.assertEqual((asked, t.waiting), (["001"], 0))


class Google(BaseHTTPRequestHandler):
    """진짜 SDK가 무엇을 보내는지 보려고 이 PC에 세운 가짜 서버."""

    status, seen, count, heal = 200, None, 0, False

    def do_POST(self):
        type(self).count += 1
        type(self).seen = self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        said = json.dumps({"say": " 문이 열린다. ", "memo": "집 안"}, ensure_ascii=False)
        body = json.dumps({"id": "x", "status": "completed", "steps": [
            {"type": "model_output", "content": [{"type": "text", "text": said}]}]} if self.status == 200
            else {"error": {"code": self.status, "message": "secret detail"}}).encode()
        self.send_response(self.status)
        if self.heal:
            type(self).status = 200
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


class Racing(unittest.TestCase):
    def race(self, *acts, limit=1.0):
        self.count = 0

        def call(left):
            self.count += 1
            wait, what = acts[self.count - 1]
            time.sleep(wait)
            if isinstance(what, Exception):
                raise what
            return what
        return vlm.race(call, 0.1, limit, lambda why, spent: why.busy, "늦음")

    def test_the_first_answer_wins_and_a_quick_one_is_not_doubled(self):
        self.assertEqual((self.race((0, "가")), self.count), ("가", 1))
        begun = time.monotonic()
        self.assertEqual((self.race((0.9, "가"), (0.05, "나")), self.count), ("나", 2))
        self.assertLess(time.monotonic() - begun, 0.5)
        self.assertEqual(self.race((0.2, "가"), (0, vlm.Failed("한도"))), "가")  # 더 부른 것이 실패해도 앞의 것을 기다린다

    def test_when_both_are_late_or_fail(self):
        with self.assertRaisesRegex(vlm.Failed, "늦음"):
            self.race((0.9, "가"), (0.9, "나"), limit=0.3)
        self.assertEqual((self.race((0, vlm.Failed("바쁨", busy=True)), (0, "나")), self.count), ("나", 2))
        with self.assertRaisesRegex(vlm.Failed, "키"):
            self.race((0, vlm.Failed("키", True)))


class Sending(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        bundler(folder.name, 16)
        self.folder = Path(folder.name) / "001"
        server = HTTPServer(("127.0.0.1", 0), Google)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        env = patch.dict(os.environ, {"GEMINI_API_KEY": "test", "GOOGLE_API_KEY": "", "VLM_MODEL": "",
                                      "GOOGLE_GEMINI_BASE_URL": f"http://127.0.0.1:{server.server_port}"})
        env.start()
        self.addCleanup(env.stop)

    def test_the_guide_file_matches_the_answer_shape(self):
        for word in [*vlm.SHAPE["properties"], *vlm.LINE["properties"], f"{vlm.MOST}개까지", "[해설할 자리]", "[말]", "[소리]"]:
            self.assertIn(word, vlm.GUIDE)

    def test_request_is_not_stored_and_the_answer_is_read(self):
        Google.status = 200
        self.assertEqual(vlm.request(vlm.connect(), self.folder), ([{"at": None, "text": "문이 열린다.", "heard": False}], "집 안"))
        path, sent = Google.seen
        self.assertTrue(path.endswith("/interactions"), path)
        self.assertEqual((sent["model"], sent["store"], sent["generation_config"]["thinking_level"]), (vlm.MODEL, False, "minimal"))
        self.assertEqual(sum(p["type"] == "image" for p in sent["input"][0]["content"]), 8)
        self.assertEqual(sent["system_instruction"], vlm.GUIDE)

    def test_a_busy_server_is_asked_once_more(self):
        Google.status, Google.heal, Google.count = 503, True, 0
        self.addCleanup(setattr, Google, "heal", False)
        self.assertEqual(vlm.request(vlm.connect(), self.folder), ([{"at": None, "text": "문이 열린다.", "heard": False}], "집 안"))
        self.assertEqual(Google.count, 2)
        Google.status, Google.heal, Google.count = 503, False, 0
        with self.assertRaises(vlm.Failed):
            vlm.request(vlm.connect(), self.folder)
        self.assertEqual(Google.count, 2)

    def test_errors_are_told_without_the_response(self):
        for Google.status, final in ((401, True), (429, False), (500, False)):
            with self.assertRaises(vlm.Failed) as why:
                vlm.request(vlm.connect(), self.folder)
            self.assertEqual(why.exception.final, final, Google.status)
            self.assertNotIn("secret", str(why.exception))


if __name__ == "__main__":
    unittest.main()
