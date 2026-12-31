import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import finish
import voice
from narrator import LEAD, Narrator


def bundle(n, *slots):
    return {"n": n, "start": 0, "end": 15, "sent": 15, "asked": True, "slots": [{"start": a, "end": b} for a, b in slots]}


class NarratorTest(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.out, self.t, self.said = Path(box.name), 0.0, []

    def make(self, seconds=2.0, delay=20.0, why=None):
        def speak(text):
            self.said.append(text)
            if why:
                raise why
            return np.full(int(seconds * voice.RATE), 0.1, np.float32)
        one = Narrator(self.out, speak, delay, lambda: self.t)
        self.addCleanup(one.close)
        return one

    def run_one(self, one, b, text="글"):
        one.ask(b, {"say": text, "took": 1.0})
        for _ in range(500):
            if rows := one.take():
                return rows[0]
            time.sleep(0.01)
        self.fail("해설이 오지 않았다")

    def test_placed_only_where_the_viewer_has_not_been(self):
        one = self.make()
        self.t = 26.0  # 시청자는 6초를 보고 있다
        row = self.run_one(one, bundle(1, (5, 15)))
        self.assertEqual((row["state"], row["start"], row["end"], row["live"]), ("placed", 6 + LEAD, 8 + LEAD, 20.0))
        self.assertTrue((self.out / "voice" / "001.wav").is_file())
        row = self.run_one(one, bundle(2, (5, 12.5)))  # 앞 해설과 겹치지 않는 자리로 간다
        self.assertEqual((row["state"], row["start"]), ("placed", 8 + LEAD + 0.5))
        row = self.run_one(one, bundle(3, (7, 12.5)))
        self.assertEqual(row["state"], "overlap")

    def test_late_and_long_are_told_apart(self):
        one = self.make()
        self.t = 34.0
        row = self.run_one(one, bundle(1, (5, 15)))
        self.assertEqual((row["state"], row["start"], row["behind"]), ("late", None, round(14 + LEAD - (15 - 2 / 1.2), 1)))
        self.assertEqual(self.run_one(one, bundle(2, (20, 21)))["state"], "long")
        self.assertEqual(self.run_one(self.make(delay=30.0), bundle(1, (5, 15)))["state"], "placed")  # 더 늦춰 보면 들어간다

    def test_answers_out_of_order_still_find_their_own_place(self):
        one = self.make(delay=30.0)
        self.t = 33.0
        self.assertEqual(self.run_one(one, bundle(2, (20, 30)))["start"], 20)
        self.assertEqual(self.run_one(one, bundle(1, (5, 15)))["state"], "placed")

    def test_full_disk_leaves_no_trace_of_a_voice_never_made(self):
        one = self.make()
        with patch("narrator.keep", side_effect=OSError(28, "가득 참")):
            row = self.run_one(one, bundle(1, (5, 15)))
        self.assertEqual((row["state"], row["start"], row["file"], one.placed), ("voiceless", None, None, []))

    def many(self, one, b, *told):
        one.ask(b, {"lines": [{"at": at, "text": text} for at, text in told], "took": 1.0})
        rows = []
        for _ in range(500):
            rows += one.take()
            if len(rows) == len(told):
                return rows
            time.sleep(0.01)
        self.fail("해설이 모두 오지 않았다")

    def test_one_bundle_speaks_several_times_near_the_moments(self):
        one = self.make()
        rows = self.many(one, bundle(1, (5, 8), (10, 15)), (5.5, "하나"), (10, "둘"), (14.5, "셋"))
        self.assertEqual([(r["k"], r["state"], r["start"], r["file"]) for r in rows],
                         [(1, "placed", 5.5, "001.wav"), (2, "placed", 10.0, "001-2.wav"), (3, "placed", 13.0, "001-3.wav")])
        self.assertTrue(all((self.out / "voice" / r["file"]).is_file() for r in rows))

    def test_a_line_does_not_take_the_place_of_the_next_one(self):
        one = self.make(seconds=4.0)
        rows = self.many(one, bundle(1, (5, 7), (10, 15)), (5, "하나"), (10, "둘"))
        self.assertEqual([(r["state"], r["start"]) for r in rows], [("overlap", None), ("placed", 10.0)])

    def test_what_the_sound_already_tells_is_left_out(self):
        one, b = self.make(), bundle(1, (5, 15))
        answer = {"lines": [{"at": 5, "text": "총을 쏜다", "heard": True}, {"at": 5, "text": "문 뒤에 숨는다", "heard": False}], "took": 1.0}
        one.ask(b, answer)
        rows = []
        while len(rows) < 2:
            rows += one.take()
            time.sleep(0.01)
        self.assertEqual([(r["state"], r["start"], r["file"], bool(r["why"])) for r in rows], [("heard", None, None, True), ("placed", 5, "001-2.wav", False)])
        self.assertEqual(self.said, ["문 뒤에 숨는다"])
        (self.out / "001").mkdir()
        finish.save(self.out / "001" / "answer.json", answer)
        with patch.object(finish, "tell"):
            self.assertEqual(finish.narrate(self.out, [b], None), rows)  # 끝난 뒤에도 그대로다
            (self.out / "narration.json").unlink()
            self.assertEqual([r["state"] for r in finish.narrate(self.out, [b], None)], ["heard", "voiceless"])

    def test_a_slow_voice_does_not_hold_the_next_one(self):
        one = self.make()
        go = threading.Event()
        self.addCleanup(go.set)
        one.speak = lambda text: (text == "하나" and go.wait(5), np.full(voice.RATE, 0.1, np.float32))[1]
        self.t = 25.0  # 시청자는 5초를 본다
        threading.Timer(0.3, lambda: setattr(self, "t", 28.6)).start()
        rows = self.many(one, bundle(1, (5, 20)), (5, "하나"), (10, "둘"))
        self.assertEqual([r["state"] for r in rows], ["voiceless", "placed"])
        go.set()
        (self.out / "001").mkdir()
        finish.save(self.out / "001" / "answer.json", {"lines": [{"at": 5, "text": "하나"}, {"at": 10, "text": "둘"}], "took": 1.0})
        with patch.object(finish, "tell"):  # 끝난 뒤에 목소리를 만들어 결과에서 넣어 볼 수 있다
            late = finish.narrate(self.out, [bundle(1, (5, 20))], one.speak)
        self.assertEqual([(r["state"], r["file"], r["start"]) for r in late], [("late", "001.wav", None), ("placed", "001-2.wav", rows[1]["start"])])

    def test_voices_of_one_bundle_are_made_together(self):
        one, gate = self.make(), threading.Barrier(3, timeout=5)
        one.speak = lambda text: (gate.wait(), np.full(voice.RATE, 0.1, np.float32))[1]
        rows = self.many(one, bundle(1, (5, 15)), (5, "하나"), (8, "둘"), (11, "셋"))
        self.assertEqual([r["start"] for r in rows], [5.0, 8.0, 11.0])

    def test_wrong_key_is_not_called_again(self):
        one = self.make(why=voice.Failed("키", True))
        rows = [self.run_one(one, bundle(n, (5, 15)), f"글{n}") for n in (1, 2)]
        self.assertEqual(([r["state"] for r in rows], self.said), (["voiceless"] * 2, ["글1"]))

    def test_finishing_keeps_what_the_viewer_heard(self):
        one = self.make()
        self.t = 34.0
        late = self.run_one(one, bundle(1, (5, 15)))
        for n, text in ((1, "글"), (2, "다음 글")):
            (self.out / f"{n:03d}").mkdir()
            finish.save(self.out / f"{n:03d}" / "answer.json", {"say": text, "memo": "", "took": 1.0})
        rows = finish.narrate(self.out, [bundle(1, (5, 15)), bundle(2, (20, 30))], one.speak)
        self.assertEqual((rows[0], rows[1]["state"], self.said), (late, "placed", ["글", "다음 글"]))  # 들려준 것은 다시 만들지 않는다


if __name__ == "__main__":
    unittest.main()
