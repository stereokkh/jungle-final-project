import io
import json
import os
import tempfile
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

import host
import view
import vlm
from api import Api
from jobs import Jobs, Refused
from test_vlm import Flowing, bundler

JPEG = b"\xff\xd8\xff\xe0 picture"
SAID = json.dumps({"host": {"seen": "yes", "where": " 왼쪽 아래 "}, "say": [
    {"at": 3, "text": "[진행자]가 웃는다.", "heard": False}, {"at": 5, "text": "한 남자가 달린다.", "heard": False}], "memo": "방송"}, ensure_ascii=False)


class NameTest(unittest.TestCase):
    def test_particles_follow_the_name(self):
        for name, want in (("서새봄", "서새봄이 웃고 상대는 서새봄을 본다. 서새봄과 서새봄으로, 서새봄에게 서새봄과는"),
                           ("스트리머", "스트리머가 웃고 상대는 스트리머를 본다. 스트리머와 스트리머로, 스트리머에게 스트리머와는"),
                           ("한별", "한별이 웃고 상대는 한별을 본다. 한별과 한별로, 한별에게 한별과는"),
                           ("Faker", "Faker가 웃고 상대는 Faker를 본다. Faker와 Faker로, Faker에게 Faker와는")):
            self.assertEqual(host.call("[진행자]가 웃고 상대는 [진행자]를 본다. [진행자]와 [진행자]로, [진행자]에게 [진행자]와는", name), want)
        self.assertEqual(host.call("문이 [열린다].", "서새봄"), "문이 [열린다].")

    def test_vague_names_are_counted_only_when_the_host_is_seen(self):
        line = {"text": "고양이 귀를 한 캐릭터가 보인다.", "host": False}
        self.assertTrue(host.vague({"host": {"seen": "yes"}, "lines": [line]}))
        self.assertFalse(host.vague({"host": {"seen": "no"}, "lines": [line]}))
        self.assertFalse(host.vague({"host": {"seen": "yes"}, "lines": [{**line, "host": True}]}))
        self.assertFalse(host.vague({"lines": [line]}))


class HandTest(unittest.TestCase):
    def test_strange_answers_are_unsure(self):
        for got in (None, [], {"seen": "maybe", "where": 3}):
            self.assertEqual(host.note(got), {"seen": "unsure", "where": ""})

    def test_photo_is_gone_after_reading(self):
        file = host.hand(host.Host("서새봄", JPEG))
        with patch.dict(os.environ, {host.ENV: str(file)}):
            self.assertEqual(host.taken(), host.Host("서새봄", JPEG))
            self.assertIsNone(host.taken())
        self.assertFalse(file.exists())

    def test_strange_or_lost_photos_are_refused(self):
        box = host.Hosts(keep=2)
        with self.assertRaises(Refused):
            box.put(b"GIF89a")
        first, second, third = (box.put(JPEG) for _ in range(3))
        self.assertEqual(box.take({"id": second, "name": "  "}).name, host.USUAL)
        for ask in ({"id": first}, {"id": second}, {"id": 1}, [], {"id": third, "name": "가" * 21}, {"id": third, "name": "[진행자]"}):
            with self.assertRaises(Refused):
                box.take(ask)
        self.assertIsNone(box.take(None))
        self.assertEqual(box.take({"id": third, "name": "새봄"}).name, "새봄")

    def test_program_gets_the_photo_and_it_is_deleted_even_if_unread(self):
        with tempfile.TemporaryDirectory() as folder:
            import sys
            code = "import os, sys; from pathlib import Path; sys.exit('있음 ' + os.environ['VLM_HOST'] if Path(os.environ['VLM_HOST']).is_file() else '없음')"
            jobs = Jobs(Path(folder) / "videos", Path(folder) / "out", [sys.executable, "-c", code])
            said = jobs.process({"video": "a.mp4", "name": "a", "every": 2, "custom": None, "api": Api(True, "gemini-x", host=host.Host("새봄", JPEG))})
        self.assertTrue(said.startswith("있음 "), said)
        self.assertFalse(Path(said[3:]).exists())


class AskTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)
        self.bundler, _ = bundler(self.out, 16)
        Flowing.asked, Flowing.plan = [], [[(0, SAID)]]
        server = self.server = HTTPServer(("127.0.0.1", 0), Flowing)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        env = patch.dict(os.environ, {"GEMINI_API_KEY": "test", "GOOGLE_API_KEY": "", "VLM": "gemini", "VLM_MODEL": "",
                                      "GOOGLE_GEMINI_BASE_URL": f"http://127.0.0.1:{server.server_port}",
                                      host.ENV: str(host.hand(host.Host("서새봄", JPEG)))})
        env.start()
        self.addCleanup(env.stop)

    def test_photo_goes_with_the_request_and_only_the_name_stays(self):
        one = vlm.teller(self.out)
        self.addCleanup(one.close)
        one.flow = True
        one.ask({"n": 1, "asked": True})
        got = []
        while one.waiting:
            got += one.take(self.bundler, 5)
        self.assertEqual([x["new"][0]["text"] for x in got if "line" in x], ["서새봄이 웃는다.", "한 남자가 달린다."])
        self.check()

    def test_the_mark_stays_when_the_answer_comes_at_once(self):  # 영상 파일로 분석할 때
        class Whole(Flowing):
            def do_POST(self):
                self.asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                body = json.dumps({"id": "x", "status": "completed", "steps": [{"type": "model_output", "content": [{"type": "text", "text": SAID}]}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        self.server.RequestHandlerClass = Whole
        one = vlm.teller(self.out)
        self.addCleanup(one.close)
        one.ask({"n": 1, "asked": True})
        self.assertEqual(one.take(self.bundler, 5)[0]["text"], "서새봄이 웃는다. 한 남자가 달린다.")
        self.check()

    def check(self):
        sent = Flowing.asked[0]
        content = sent["input"][0]["content"]
        self.assertEqual(sum(p["type"] == "image" for p in content), 9)  # 묶음의 8장과 진행자 사진
        self.assertIn("진행자 사진", content[0]["text"])
        self.assertEqual(content[1]["type"], "image")
        self.assertEqual(next(iter(sent["response_format"]["schema"]["properties"])), "host")
        self.assertEqual(sent["system_instruction"], vlm.GUIDE)
        answer = json.loads((self.out / "001/answer.json").read_text(encoding="utf-8"))
        self.assertEqual(answer["host"], {"seen": "yes", "where": "왼쪽 아래"})
        self.assertEqual([x["host"] for x in answer["lines"]], [True, False])
        self.assertEqual(json.loads((self.out / "asked.json").read_text(encoding="utf-8"))["host"], "서새봄")
        shown = view.narration(self.out, {"buffers": [{"n": 1, "start": 0, "end": 15, "asked": True}]})
        self.assertEqual((shown["host"], shown["hosts"]), ("서새봄", [{"n": 1, "seen": "yes", "where": "왼쪽 아래", "called": True, "vague": True}]))


if __name__ == "__main__":
    unittest.main()
