import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

import numpy as np

import sounds
import speakers
import timeline

NAMES = sounds.load_names(timeline.MODELS / "yamnet_class_map.csv")


def table(**tracks):
    scores = np.zeros((20, 521), np.float32)
    for name, (i, j, value) in tracks.items():
        scores[i:j, NAMES.index(name)] = value
    return sounds.find_sounds(scores, NAMES, 5.0)


class Listen(unittest.TestCase):
    def listen(self, gpus, komix):
        used = []

        def fake(wav, device, compute_type):
            used.append(device)
            return komix(device)

        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ), \
                patch.object(timeline, "CUDA", Path(folder)), patch.object(timeline, "komix_words", fake), \
                patch("ctranslate2.get_cuda_device_count", return_value=gpus), redirect_stderr(io.StringIO()):
            (Path(folder) / "cublas64_12.dll").touch()
            return timeline.korean_words(None), used

    def test_uses_gpu_when_there_is_one(self):
        self.assertEqual(self.listen(1, lambda device: [device]), (["cuda"], ["cuda"]))
        self.assertEqual(self.listen(0, lambda device: [device]), (["cpu"], ["cpu"]))

    def test_falls_back_to_cpu_when_gpu_fails(self):
        def komix(device):
            if device == "cuda":
                raise RuntimeError("CUDA out of memory")
            return [device]

        self.assertEqual(self.listen(1, komix), (["cpu"], ["cuda", "cpu"]))


class Sounds(unittest.TestCase):
    def test_overlapping_sounds_are_all_kept(self):
        got = table(Speech=(0, 20, .99), Bird=(2, 10, .5), Music=(0, 20, .9))
        self.assertEqual({s["label"] for s in got}, {"새소리", "음악"})

    def test_unsure_detail_falls_back_to_broad_name(self):
        self.assertEqual([s["label"] for s in table(Animal=(2, 6, .6), Dog=(2, 6, .2))], ["동물 소리"])

    def test_weak_score_is_dropped_but_extends_a_started_sound(self):
        self.assertEqual(table(Bird=(2, 6, .2)), [])
        scores = np.zeros((20, 521), np.float32)
        scores[2:10, NAMES.index("Bird")] = .2
        scores[5:7, NAMES.index("Bird")] = .6
        got = sounds.find_sounds(scores, NAMES, 5.0)
        self.assertEqual(len(got), 1)
        self.assertGreater(got[0]["end"] - got[0]["start"], 1.5)

    def test_one_step_blip_is_dropped_and_short_gap_is_bridged(self):
        self.assertEqual(table(Bird=(2, 3, .9)), [])
        self.assertEqual(table(Bird=(2, 3, .9), Crow=(3, 4, .2)), [])
        scores = np.zeros((20, 521), np.float32)
        scores[[2, 3, 6, 7, 15, 16], NAMES.index("Bird")] = .6
        self.assertEqual(len(sounds.find_sounds(scores, NAMES, 5.0)), 2)

    def test_labels_exist(self):
        used = [x for _, broad, detail in sounds.GROUPS for x in broad + sum(detail.values(), [])]
        self.assertEqual([x for x in used if x not in NAMES], [])
        self.assertEqual(len(used), len(set(used)))


class Lines(unittest.TestCase):
    def word(self, s, e, t):
        return {"start": s, "end": e, "text": t}

    def test_line_splits_when_speaker_changes_and_numbers_restart_at_1(self):
        words = [self.word(0, 1, " 가"), self.word(1, 2, " 나"), self.word(2, 3, " 다")]
        turns = [{"start": 0, "end": 2, "speaker": 7}, {"start": 2, "end": 3, "speaker": 3}]
        self.assertEqual([(x["speaker"], x["text"]) for x in timeline.make_lines(words, turns)],
                         [(1, "가 나"), (2, "다")])

    def test_word_far_from_any_speaker_is_unknown(self):
        turns = [{"start": 5, "end": 6, "speaker": 0}]
        self.assertIsNone(timeline.speaker_of(self.word(0, 1, "가"), turns))
        self.assertEqual(timeline.speaker_of(self.word(4, 4.8, "가"), turns), 0)
        self.assertIsNone(timeline.speaker_of(self.word(0, 1, "가"), []))

    def test_word_outside_turns_follows_its_sentence(self):
        words = [dict(self.word(2.2, 2.5, " 그치?"), sentence=1), dict(self.word(3, 4, " 다시"), sentence=1)]
        turns = [{"start": 0, "end": 2, "speaker": 0}, {"start": 3, "end": 4, "speaker": 1}]
        self.assertEqual({x["speaker"] for x in timeline.make_lines(words, turns)}, {1})

    def test_merge_marks_sound_during_speech(self):
        sound = dict(start=1, end=2, label="새소리", group="동물 소리", also=[], score=.5)
        line = dict(start=0, end=1.5, speaker=1, text="가")
        self.assertTrue(timeline.merge([line], [sound])[1]["during_speech"])
        self.assertFalse(timeline.merge([], [sound])[0]["during_speech"])


class Split(unittest.TestCase):
    def test_part_is_cut_where_speaker_changes(self):
        turns = [{"start": 0, "end": 2, "speaker": 0}, {"start": 3, "end": 5, "speaker": 1},
                 {"start": 5.2, "end": 6, "speaker": 1}]
        self.assertEqual(timeline.split_by_speaker([(0, 6), (8, 9)], turns), [(0, 2.5), (2.5, 6), (8, 9)])


class Foreign(unittest.TestCase):
    def test_only_foreign_letters_are_dropped_for_korean(self):
        self.assertTrue(timeline.is_foreign("对。", "ko"))
        for text, language in (("对。", None), ("네.", "ko"), ("OK", "ko"), ("對 맞아", "ko")):
            self.assertFalse(timeline.is_foreign(text, language))


class Hint(unittest.TestCase):
    def test_copied_hint_is_found(self):
        hint = "음악 작업실에서 두 사람이 옛날 노래를 듣는다."
        self.assertTrue(timeline.copies_hint("음악 작업실에서 두 사람이 옛날 노래를 듣는다. 오케이", hint))
        self.assertTrue(timeline.copies_hint("음악 작업실.", "음악 작업실"))
        self.assertFalse(timeline.copies_hint("옛날 노래 듣자", hint))
        self.assertFalse(timeline.copies_hint("민수야 이리 와", "민수"))


class Speakers(unittest.TestCase):
    SIM = np.array([[1, .5, .1, .4], [.5, 1, .3, .1], [.1, .3, 1, .2], [.4, .1, .2, 1]])

    def test_every_pair_must_be_similar(self):
        self.assertEqual(speakers.group(self.SIM[:3, :3], [2, 2, 2]), [0, 0, 1])

    def test_short_turn_joins_instead_of_making_a_speaker(self):
        self.assertEqual(speakers.group(self.SIM, [2, 2, 2, .3]), [0, 0, 1, 0])

    def test_count_is_respected(self):
        self.assertEqual(len(set(speakers.group(self.SIM, [2, 2, 2, 2], count=1))), 1)


if __name__ == "__main__":
    unittest.main()
