import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import finish
import voice
from narrator import Narrator


def bundle(n, *slots):
    return {"n": n, "start": 0, "end": 15, "sent": 15, "asked": True, "slots": [{"start": a, "end": b} for a, b in slots]}

LEAD = 1.5


class NarratorTest(unittest.TestCase):
    def setUp(self):
        lead = patch("narrator.LEAD", LEAD)  # 아래의 시각은 이 값으로 셈했다
        lead.start()
        self.addCleanup(lead.stop)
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

    def test_a_slow_voice_does_not_hold_the_next_one_and_is_still_said(self):
        one, go = self.make(), threading.Event()
        self.addCleanup(go.set)
        one.speak = lambda text: (text == "하나" and go.wait(5), np.full(voice.RATE, 0.1, np.float32))[1]
        self.t = 28.6  # 시청자는 8.6초를 본다
        threading.Timer(0.3, go.set).start()
        rows = self.many(one, bundle(1, (5, 20)), (5, "하나"), (10, "둘"))
        self.assertEqual([(r["k"], r["state"], r["start"]) for r in rows], [(2, "placed", 10.1), (1, "placed", 11.6)])
        self.assertGreater(rows[1]["behind"], 4)

    def test_a_missed_place_is_looked_for_in_what_is_heard_later(self):
        one, heard = self.make(), [30.0]
        # 5~15초에 말하려 했지만 시청자가 이미 19초를 본다. 그 뒤로 26초까지 말이 이어지다가 조용해진다
        one.quiet = lambda start: ([{"start": 5.0, "end": 15.0}, *([{"start": 26.0, "end": heard[0]}] if heard[0] > 28 else [])], None)
        self.t, heard[0] = 39.0, 28.0
        one.ask(bundle(1, (5, 15)), {"lines": [{"at": 14, "text": "글"}], "took": 1.0})
        time.sleep(0.3)
        self.assertEqual(one.take(), [])  # 아직 버리지 않는다
        heard[0] = 29.0
        for _ in range(200):
            if rows := one.take():
                break
            time.sleep(0.01)
        self.assertEqual((rows[0]["state"], rows[0]["start"]), ("placed", 26.0))

    def test_given_up_only_when_it_is_far_behind(self):
        one = self.make()
        one.quiet = lambda start: ([{"start": 5.0, "end": 15.0}], None)
        self.t = 14 + 15 + 20.0  # 말하려던 때보다 15초 넘게 지났다
        self.assertEqual(self.many(one, bundle(1, (5, 15)), (14, "글"))[0]["state"], "late")

    def test_lines_that_come_one_by_one_keep_their_numbers_and_order(self):
        one, rows = self.make(), []
        one.ask(bundle(1, (5, 20)), {"lines": [{"at": 12, "text": "뒤"}], "took": 1.0})
        time.sleep(0.2)
        one.ask(bundle(1, (5, 20)), {"lines": [{"at": 6, "text": "앞"}], "took": 1.5}, 2)
        for _ in range(100):
            rows += one.take()
            time.sleep(0.01)
        self.assertEqual([(r["k"], r["start"], r["file"]) for r in rows], [(1, 12, "001.wav"), (2, 6, "001-2.wav")])

    def test_the_last_line_may_run_past_the_end(self):
        one = self.make()
        one.quiet = lambda start: ([{"start": 14.3, "end": 75.0}], 15.0)  # 끝나기 직전까지 말이 이어졌다
        self.t = 38.0  # 시청자는 이미 18초, 곧 멈춘 화면을 본다
        rows = self.many(one, bundle(1, (5, 15)), (12, "하나"), (14.9, "둘"))
        self.assertEqual([(r["state"], r["start"]) for r in rows], [("placed", 19.5), ("placed", 22.0)])

    def test_a_line_waiting_for_quiet_is_not_overtaken(self):
        one, slots = self.make(), [{"start": 24.0, "end": 28.0}]
        one.speak = lambda text: np.full((6 if text == "긴" else 2) * voice.RATE, 0.1, np.float32)
        one.quiet = lambda start: (slots, None)
        self.t = 40.0
        one.ask({**bundle(1, (24, 28)), "start": 15, "end": 30, "sent": 30}, {"lines": [{"at": 24, "text": "긴"}, {"at": 26, "text": "짧은"}], "took": 1.0})
        time.sleep(0.3)
        self.assertEqual(one.take(), [])
        slots = [*slots, {"start": 30.0, "end": 45.0}]
        rows = []
        for _ in range(200):
            rows += one.take()
            time.sleep(0.01)
        self.assertEqual([(r["text"], r["state"], r["start"]) for r in rows], [("긴", "placed", 30.0), ("짧은", "placed", 36.5)])

    def test_a_time_outside_the_bundle_still_finds_its_place(self):
        one = self.make()
        one.quiet = lambda start: ([{"start": 90.0, "end": 110.0}], None)
        self.t = 105.0
        row = self.many(one, {**bundle(1, (90, 105)), "start": 90, "end": 105, "sent": 105}, (4, "글"))[0]
        self.assertEqual((row["state"], row["start"]), ("placed", 90.0))

    def test_another_voice_steps_in(self):
        one = self.make(why=voice.Failed("한도"))
        one.spare = lambda text: np.full(voice.RATE, 0.1, np.float32)
        row = self.run_one(one, bundle(1, (5, 15)))
        self.assertEqual((row["state"], row["length"], bool(row["why"])), ("placed", 1.0, True))
        one = self.make(why=voice.Failed("키", True))  # 키가 틀렸으면 까닭을 알려야 한다
        one.spare = lambda text: self.fail("부르면 안 된다")
        self.assertEqual(self.run_one(one, bundle(1, (5, 15)))["state"], "voiceless")

    def test_a_voice_not_made_in_time_is_made_afterwards(self):
        one = self.make(why=voice.Failed("한도"))
        self.run_one(one, bundle(1, (5, 15)))
        (self.out / "001").mkdir()
        finish.save(self.out / "001" / "answer.json", {"say": "글", "took": 1.0})
        with patch.object(finish, "tell"):  # 결과에서 넣어 볼 수 있다
            rows = finish.narrate(self.out, [bundle(1, (5, 15))], self.make().speak)
        self.assertEqual([(r["state"], r["file"], r["start"]) for r in rows], [("late", "001.wav", None)])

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
