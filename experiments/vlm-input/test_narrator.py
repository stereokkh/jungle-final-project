import tempfile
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
