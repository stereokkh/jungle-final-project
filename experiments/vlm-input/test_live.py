import json
import queue
import tempfile
import unittest
from collections import deque
from pathlib import Path

import numpy as np

import live
from bundle import Bundler
from common import event
from listen import Tape


class Tapes(unittest.TestCase):
    def test_keeps_only_the_recent_part_but_counts_from_the_beginning(self):
        tape, whole = Tape(keep=1000), np.arange(1, 5001, dtype=np.float32)
        for i in range(0, 5000, 130):
            tape.add(whole[i:i + 130])
        self.assertEqual(len(tape), 5000)
        self.assertLess(sum(len(p) for p in tape.parts), 1200)
        np.testing.assert_array_equal(tape[4100:4950], whole[4100:4950])
        np.testing.assert_array_equal(tape[4990:5010], [*whole[4990:], *[0] * 10])
        self.assertEqual(tape[0:50].sum(), 0)


def line(text, y=100):
    return {"text": text, "score": 0.9, "box": [100, y, 400, y + 30]}


class Changing(unittest.TestCase):
    def test_ranges_change_while_sharing_and_go_back(self):
        one, given = live.Live.__new__(live.Live), []
        one.wanted, one.pixels = deque(), live.Pixels([])
        one.objects = type("", (), {"area": None})()
        one.helpers = {"read": type("", (), {"give": lambda _, kind, t, body: given.append((kind, json.loads(body)))})()}
        ocr = [{"name": "댓글", "box": [0, 0, 1, 0.5]}]
        one.wanted.append({"name": "가", "ocr": ocr, "pixel": [], "object": [0, 0, 0.5, 1]})
        one.change()
        self.assertEqual((given, one.pixels.now, one.objects.area), ([(b"C", ocr)], {}, [0, 0, 0.5, 1]))
        one.wanted.append({"name": "가", "ocr": ocr, "pixel": [{"name": "바", "box": [0, 0, 1, 1], "percent": 30}], "object": None})
        one.change()
        self.assertEqual((len(given), one.pixels.now, one.objects.area), (1, {"바": 0}, None))
        one.wanted.append(None)
        one.change()
        self.assertEqual((given[-1], one.pixels.now, one.custom), ((b"C", []), {}, None))


class Waiting(unittest.TestCase):
    def test_waits_without_piling_up_and_notices_a_dead_helper(self):
        one = live.Live.__new__(live.Live)
        one.patient, one.begun, one.ended, one.last, one.box = True, None, False, -1000.0, queue.Queue()
        for _ in range(500):
            one.box.put(("hear", {"heard": 0.0, "talking": None}))
        one.box.put(("read", None))
        one.receive = lambda: None
        with self.assertRaisesRegex(SystemExit, "말과 글자"):
            one.go()
        self.assertTrue(one.box.empty())


class Knowing(unittest.TestCase):
    def test_text_already_handed_over_is_not_given_again(self):
        known = live.Known()
        for t in range(20):
            lines = ([line("가나다라마바사")] if t < 18 else []) + ([line("아자차카타파하", 300)] if t >= 16 else [])
            known.take({"read": float(t), "lines": lines}, [])
            if t == 14:
                self.assertEqual([r["text"] for r in known.texts(0)], ["가나다라마바사"])
                known.given = known.read
        self.assertEqual([(r["text"], r["start"]) for r in known.texts(14.0)], [("아자차카타파하", 16.0)])

    def test_a_short_sound_heard_too_late_goes_to_the_next(self):
        known, shot = live.Known(), {"start": 4.6, "end": 4.9, "text": "총소리"}
        known.sounds = [shot]
        self.assertEqual(known.noises(5.0), [shot])
        known.before = [shot]
        self.assertEqual(known.noises(5.0), [])

    def test_text_read_too_late_for_its_bundle_goes_to_the_next(self):
        known = live.Known()
        known.take({"read": 12.0, "lines": []}, [])
        known.given = known.read
        known.take({"read": 13.5, "lines": [line("늦게 읽은 글자")]}, [])
        self.assertEqual([r["text"] for r in known.texts(14.0)], ["늦게 읽은 글자"])

    def test_speaker_is_filled_in_later_and_empty_words_still_count_as_voice(self):
        known, speech = live.Known(), []
        known.take({"text": "안녕하세요.", "start": 1.0, "end": 2.0}, speech)
        known.take({"text": "", "start": 3.0, "end": 4.0}, speech)
        known.take({"voice": 1.0, "who": 2}, speech)
        known.take({"heard": 6.0, "talking": 5.5}, speech)
        self.assertEqual([(s["who"], s["text"]) for s in speech], [("화자 2", "안녕하세요.")])
        self.assertEqual([v["start"] for v in known.speaking()], [1.0, 3.0, 5.5])
        self.assertEqual(known.naming, {})

    def test_long_sound_continues_and_short_one_is_not_repeated(self):
        known = live.Known()
        known.take({"sounds": [{"start": 2, "end": 30, "text": "음악"}, {"start": 13, "end": 15.5, "text": "총소리"},
                               {"start": 20, "end": 21, "text": "차"}]}, [])
        known.before = list(known.sounds)  # 앞 묶음에서 이미 넘겼다
        self.assertEqual([(s["start"], s["text"]) for s in known.noises(14)], [(14, "음악"), (20, "차")])


class Pumping(unittest.TestCase):
    """모델 없이, 본 프레임이 묶음으로 넘어가는 때만 본다."""

    def make(self, sound_at=None):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        one = live.Live.__new__(live.Live)
        one.out, one.every, one.box, one.known = Path(folder.name), 2.0, live.queue.Queue(), live.Known()
        one.bundler, one.line, one.ended, one.reading = Bundler(one.out, (1920, 1080)), deque(), False, False
        one.took, one.begun, one.sound_at, one.trouble, one.found = {"bundle": deque()}, 0.0, sound_at, None, []
        for i in range(152):
            one.line.append({"t": i / 10, "image": np.zeros((9, 16, 3), np.uint8),
                             "found": None, "events": [], "changed": False, "open": False})
        return one

    def test_waits_for_reading_and_hearing_but_not_forever(self):
        one = self.make(sound_at=15.0)
        one.known.read, one.known.heard = 13.0, 14.9
        one.pump(15.2)
        self.assertEqual((len(one.line), one.bundler.buffers), (2, []))
        one.box.put(("read", {"read": 14.6, "lines": [line("마지막 글자")]}))
        one.pump(15.6)
        self.assertEqual(len(one.line), 2)
        one.box.put(("hear", {"heard": 15.8, "talking": None}))
        one.pump(16.0)
        self.assertEqual(len(one.bundler.buffers), 1)
        index = json.loads((one.out / "index.json").read_text(encoding="utf-8"))
        self.assertTrue(index["live"] and index["video"] is None)
        self.assertIn("마지막 글자", (one.out / "001" / "send.txt").read_text(encoding="utf-8"))

    def test_waits_for_the_object_search_of_the_first_frame(self):
        one = self.make()
        one.line[3]["open"] = True
        one.pump(15.2)
        self.assertEqual(one.line[0]["t"], 0.3)
        one.line[0].update(open=False, found=[{"word": "차"}], events=[event(0.2, 0.3, "object", "차 나타남")])
        one.pump(17.6)
        self.assertEqual(one.found, [{"word": "차"}])
        read = json.loads((one.out / "001" / "bundle.json").read_text(encoding="utf-8"))
        self.assertEqual([f["t"] for f in read["frames"]][:2], [0, 0.3])

    def test_gives_up_waiting(self):
        one = self.make(sound_at=15.0)
        one.pump(17.4)
        self.assertEqual(one.bundler.buffers, [])
        one.pump(17.6)
        self.assertEqual(len(one.bundler.buffers), 1)

    def test_no_sound_at_all_does_not_hold_it_up(self):
        one = self.make()
        one.known.read = 14.8
        one.pump(15.2)
        self.assertEqual(len(one.bundler.buffers), 1)


if __name__ == "__main__":
    unittest.main()
