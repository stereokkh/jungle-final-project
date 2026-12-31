import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

import build
import vlm
from bundle import Bundler, Sorter, Texts
from common import event

IMAGE = np.zeros((90, 160, 3), np.uint8)
SIZE = 1920, 1080


def row(start, end, text, box=(20, 870, 400, 895), score=0.9):
    return {"start": start, "end": end, "text": text, "score": score, "box": list(box)}


def chat(start, end, text, y, score=0.9):
    return row(start, end, text, (1628, y, 1628 + 14 * len(text), y + 28), score)


def say(start, end, text, who="화자 1"):
    return {"start": start, "end": end, "who": who, "text": text}


class Run(unittest.TestCase):
    """가짜 영상을 1초에 10장씩 흘려 넣고, 저장된 파일을 읽어 확인한다."""

    def run_all(self, seconds, events=(), texts=(), speech=(), sounds=(), voices=(), scenes=(), answers=(), **how):
        """events는 {확정된 시각: [일...]}, answers는 {답이 온 시각: (묶음, 답, 메모)}"""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)
        b = self.bundler = Bundler(self.out, SIZE, **how)
        b.texts, b.speech, b.sounds = list(texts), list(speech), list(sounds)
        b.voices, scenes, answers = list(voices), set(scenes), dict(answers)
        for i in range(round(seconds * 10)):
            t = round(b.origin + i / 10, 3)
            if t in answers:
                b.answer(*answers[t])
            b.feed(t, IMAGE, [{"word": "차"}], dict(events).get(t, []), t in scenes)
        b.finish(b.origin + seconds)
        read = [json.loads((self.out / f"{x['n']:03d}" / "bundle.json").read_text(encoding="utf-8")) for x in b.buffers]
        for one in read:
            for f in one["frames"]:
                self.assertTrue((self.out / f"{one['n']:03d}" / f["file"]).exists())
        return read

    def send(self, n):
        return (self.out / f"{n:03d}" / "send.txt").read_text(encoding="utf-8")


def times(bundle, base=None):
    return [f["t"] for f in bundle["frames"] if base is None or f["base"] == base]


class Frames(Run):
    def test_base_frames_stay_on_the_grid_across_bundles(self):
        got = self.run_all(37)
        self.assertEqual([t for b in got for t in times(b)], [float(t) for t in range(0, 37, 2)])
        self.assertEqual([(b["start"], b["end"], b["sent"]) for b in got], [(0, 15, 15), (15, 30, 30), (30, 37, 37)])

    def test_grid_can_be_wider_and_start_anywhere(self):
        self.assertEqual(times(self.run_all(9, every=3, start=5.0)[0]), [5, 8, 11])
        self.assertEqual(times(self.run_all(6, every=2.5)[0]), [0, 2.5, 5])

    def test_event_near_a_later_base_frame_uses_that_frame(self):
        a, b = event(3.0, 3.8, "pixel", "막대가 바뀜"), event(3.5, 4.3, "object", "차가 보임")
        got = self.run_all(8, {3.9: [a], 4.8: [b]})[0]
        self.assertEqual(times(got), [0, 2, 4, 6])
        self.assertEqual(got["frames"][2]["why"], [a, b])

    def test_picture_from_before_the_event_does_not_stand_for_it(self):
        got = self.run_all(8, {4.1: [event(4.1, 4.1, "pixel", "막대가 바뀜")]})[0]
        self.assertEqual(times(got, base=False), [4.1])

    def test_close_events_share_one_frame_with_every_reason(self):
        a, b, c = event(2.5, 2.7, "object", "차"), event(2.6, 2.9, "pixel", "막대"), event(3, 3.4, "pixel", "버튼")
        got = self.run_all(8, {3.4: [a, b, c]})[0]
        self.assertEqual(times(got, base=False), [2.7, 3.4])
        self.assertEqual(got["frames"][2]["why"], [a, b])
        self.assertIn("추가 이유: 차 / 막대(2.9초)", self.send(1))

    def test_no_event_is_lost_or_repeated(self):
        many = {t / 10: [event(t / 10, t / 10, ("object", "pixel")[t % 2], f"일 {t}")] for t in range(1, 400)}
        got = self.run_all(40, many, limit=999)
        every = [t for b in got for t in times(b)]
        self.assertEqual(len(every), len(set(every)))
        kept = [w["what"] for b in got for f in b["frames"] + b["earlier"] for w in f["why"]]
        self.assertEqual(sorted(kept), sorted(f"일 {t}" for t in range(1, 400)))

    def test_event_just_before_the_cut_waits_for_the_next_base_frame(self):
        got = self.run_all(20, {13.9: [event(13, 13.8, "object", "차")]}, scenes=[14.0])
        self.assertEqual((got[0]["end"], times(got[0])[-1]), (14, 12))
        self.assertEqual([w["what"] for w in got[1]["frames"][0]["why"]], ["차"])


class Cuts(Run):
    def test_looks_back_and_cuts_where_nobody_talks(self):
        got = self.run_all(30, speech=[say(8, 13.8, "뒤에 있어요."), say(14.1, 17, "조심해요.")])
        self.assertEqual((got[0]["end"], got[0]["sent"], got[1]["start"]), (14.1, 15, 14.1))
        self.assertEqual([[s["text"] for s in b["speech"]] for b in got[:2]], [["뒤에 있어요."], ["조심해요."]])
        self.assertEqual((times(got[0])[-1], times(got[1])[0]), (14, 16))

    def test_unfinished_sentence_moves_whole_to_the_next(self):
        got = self.run_all(30, speech=[say(9, 12.5, "제가 어제"), say(12.9, 18, "거기 갔는데요.")])
        self.assertEqual((got[0]["end"], got[0]["speech"]), (15, []))
        self.assertIn("이어져서", got[0]["cut"])
        self.assertEqual([s["text"] for s in got[1]["speech"]], ["제가 어제", "거기 갔는데요."])

    def test_unfinished_sentence_is_kept_whole_even_before_the_rest_is_written_down(self):
        """라이브에서는 하고 있는 말의 글을 아직 모르고 목소리만 안다."""
        with tempfile.TemporaryDirectory() as folder:
            b = Bundler(Path(folder), SIZE)
            for i in range(181):
                if i == 131:
                    b.speech.append(say(9, 12.8, "제가 어제"))
                if i == 134:
                    b.voices = [{"start": 9, "end": 12.8}, {"start": 13.3, "end": float("inf")}]
                b.feed(i / 10, IMAGE)
            self.assertEqual((b.buffers[0]["end"], [s["text"] for s in b.speech]), (15, ["제가 어제"]))

    def test_short_answer_in_between_does_not_split_the_sentence(self):
        got = self.run_all(30, speech=[say(9, 13.9, "제가 어제 학교에 가다가"), say(12, 12.4, "네.", "화자 2"), say(14.4, 18, "친구를 만났는데요.")])
        self.assertEqual([[s["text"] for s in b["speech"]] for b in got[:2]], [["네."], ["제가 어제 학교에 가다가", "친구를 만났는데요."]])

    def test_voice_without_words_also_counts_as_talking(self):
        got = self.run_all(20, voices=[{"start": 13.0, "end": 16}])
        self.assertEqual(got[0]["end"], 13)

    def test_prefers_a_scene_change_and_avoids_a_changing_area(self):
        self.assertEqual(self.run_all(20, scenes=[12.6, 13.4])[0]["end"], 13.4)
        got = self.run_all(20, {14.5: [event(14.5, 14.5, "pixel", "막대")]})
        self.assertEqual(got[0]["end"], 14.1)

    def test_every_second_belongs_to_exactly_one_bundle(self):
        got = self.run_all(100, speech=[say(t, t + 2.7, "말이에요.") for t in range(3, 95, 3)], scenes=[27.7, 41.2])
        self.assertEqual(got[0]["start"], 0)
        self.assertEqual([b["end"] for b in got[:-1]], [b["start"] for b in got[1:]])
        self.assertTrue(all(12 <= b["end"] - b["start"] <= 15 for b in got[:-1]))
        self.assertEqual([t for b in got for t in times(b)], [float(t) for t in range(0, 100, 2)])


class Often(Run):
    """5초마다 넘기되 VLM은 최근 15초를 본다."""

    def test_the_scene_before_is_shown_again_but_not_as_new(self):
        got = self.run_all(25, span=5.0, speech=[say(1, 2, "하나."), say(12, 12.6, "둘.")], texts=[row(11, 14, "입구")])
        self.assertEqual([(b["start"], b["end"]) for b in got], [(0, 5), (5, 10), (10, 15), (15, 20), (20, 25)])
        self.assertEqual([t for b in got for t in times(b)], [float(t) for t in range(0, 25, 2)])  # 새 그림은 겹치지 않는다
        self.assertEqual([[p["n"] for p in b["context"]] for b in got], [[], [1], [1, 2], [2, 3], [3, 4]])
        sent = self.send(4)
        self.assertLess(sent.index("[앞 장면] 10.0~15.0초"), sent.index("둘."))
        self.assertLess(sent.index("둘."), sent.index("[이번 묶음] 15.0~20.0초"))
        self.assertIn("입구", sent[:sent.index("[이번 묶음]")])
        self.assertNotIn("하나.", sent)
        self.assertEqual(len([x for x in vlm.parts(self.out / "004") if x["type"] == "image"]), sent.count("[프레임 "))
        self.assertIsNone(self.run_all(16)[0]["context"])

    def test_a_quiet_place_across_two_bundles_is_not_lost(self):
        got = self.run_all(10, span=5.0, speech=[say(0, 3.5, "가."), say(6.5, 10, "나.")])
        self.assertEqual([b["slots"] for b in got], [[], [{"start": 3.8, "end": 6.2}]])
        got = self.run_all(10, span=5.0)  # 앞 묶음이 이미 쓴 곳은 다시 주지 않는다
        self.assertEqual([b["slots"] for b in got], [[{"start": 0, "end": 5}], [{"start": 5, "end": 10}]])

    def test_what_was_not_narrated_is_carried_only_once(self):
        got = self.run_all(15, span=5.0, speech=[say(0, 4.9, "말."), say(5, 7, "끝.")], voices=[say(0, 7, "")])
        self.assertEqual([b["asked"] for b in got], [False, True, True])
        self.assertEqual((got[1]["carried"]["from"], got[1]["context"]), ([1], []))
        self.assertEqual([p["n"] for p in got[2]["context"]], [1, 2])

    def test_a_skipped_or_failed_scene_is_not_called_narrated(self):
        got = self.run_all(16, span=5.0, speech=[say(5, 9.9, "말.")])
        self.assertEqual([b["asked"] for b in got], [True, False, True])
        sent = self.send(3)
        self.assertLess(sent.index("[앞 장면] 0.0~5.0초"), sent.index("[해설하지 않고 지나간 것]"))
        self.assertNotIn("~10.0초. 앞에서", sent)
        b = Bundler(self.out / "b", SIZE, span=5.0)
        for i in range(101):
            if i == 60:
                b.failed(1)
            b.feed(i / 10, IMAGE)
        self.assertIn("[해설을 만들지 못한 장면] 0.0~5.0초", (self.out / "b" / "002" / "send.txt").read_text(encoding="utf-8"))


class Late(Run):
    def test_late_event_goes_to_the_next_bundle_with_its_own_frame(self):
        got = self.run_all(20, {15.2: [event(12.5, 13.1, "object", "차가 보임")]})
        self.assertEqual(times(got[1]), [13.1, 16, 18])
        self.assertIn("[프레임 13.1초]\n추가 이유: 차가 보임\n", self.send(2))

    def test_picture_already_sent_is_named_but_not_sent_again(self):
        got = self.run_all(20, {15.2: [event(13.6, 14.2, "object", "차")]})
        self.assertEqual(times(got[1]), [16, 18])
        self.assertEqual((got[1]["earlier"][0]["n"], got[1]["earlier"][0]["t"]), (1, 14.0))
        self.assertIn("[이미 보낸 프레임 14.0초] 추가 이유: 차(14.2초)", self.send(2))

    def test_too_old_frame_is_recorded_as_dropped(self):
        got = self.run_all(9, {8.0: [event(1, 1.1, "pixel", "막대가 바뀜")]})[0]
        self.assertEqual(got["dropped"][0]["why"]["what"], "막대가 바뀜")
        self.assertIn("오래된", got["dropped"][0]["reason"])

    def test_memory_stays_bounded(self):
        long = [{"start": 0, "end": 299.5}]
        for voices in ([], long):
            self.run_all(300, {t / 2: [event(t / 2, t / 2, "object", "차")] for t in range(3, 590)}, scenes=range(300),
                         texts=[row(t, t + 0.5, f"A의 M416로 인해 b{t}c 사망했습니다") for t in range(299)],
                         speech=[say(t + 0.1, t + 0.8, "말이 많아요.") for t in range(299)], voices=voices)
            b = self.bundler
            self.assertLessEqual(max(len(b.ring), len(b.times)), 51)
            self.assertLess(len(b.reader.known) + len(b.scenes) + len(b.hits), 30)
            self.assertLessEqual(len(b.carry["frames"]), 8)
            self.assertLessEqual(sum(len(x["text"]) for x in b.carry["texts"] + b.carry["speech"]), 1500)
            self.assertEqual((b.frames, b.waiting, b.texts, b.speech), ([], [], [], []))


class Limit(Run):
    def test_keeps_the_first_ones_and_records_the_rest(self):
        got = self.run_all(8, {7.0: [
            event(7, 7.0, "object", "사람"), event(5, 5.0, "object", "차"), event(3, 3.0, "pixel", "막대")]}, limit=2)[0]
        self.assertEqual(times(got, base=False), [3, 5])
        self.assertEqual([(d["why"]["what"], "2장" in d["reason"]) for d in got["dropped"]], [("사람", True)])
        self.assertEqual(self.bundler.buffers[0]["dropped"], 1)

    def test_event_on_a_base_frame_does_not_use_up_the_limit(self):
        got = self.run_all(8, {6.0: [event(1, 4.0, "pixel", "막대")]}, limit=0)[0]
        self.assertEqual((got["dropped"], len(got["frames"][2]["why"])), ([], 1))


class Belongs(Run):
    def test_speech_is_neither_lost_nor_repeated(self):
        words = [say(0.5, 2, "하나."), say(14.5, 15.6, "둘."), say(16, 38, "긴 말"), say(38.4, 39, "끝.")]
        got = self.run_all(50, speech=words)
        self.assertEqual([s["text"] for b in got for s in b["speech"]], ["하나.", "둘.", "긴 말", "끝."])

    def test_text_is_sent_once_where_it_appears(self):
        rows = [row(1, 2, "가나다라"), row(14.5, 19, "마바사아"), row(15, 16, "자차카타"), row(34, 34.5, "파하거너")]
        got = self.run_all(35, texts=rows)
        self.assertEqual([[r["text"] for r in b["texts"]["화면"]] for b in got], [["가나다라", "마바사아"], ["자차카타"], ["파하거너"]])
        self.assertEqual(got[0]["texts"]["화면"][1]["end"], 15)

    def test_long_sound_is_split_and_short_sound_is_not(self):
        got = self.run_all(35, sounds=[{"start": 1, "end": 34.5, "text": "음악"}, {"start": 14.8, "end": 15.5, "text": "총소리"}])
        self.assertEqual([[(s["start"], s["end"], s["text"]) for s in b["sounds"]] for b in got],
                         [[(1, 15, "음악"), (14.8, 15, "총소리")], [(15, 30, "음악")], [(30, 34.5, "음악")]])

    def test_sound_at_the_very_end_is_kept(self):
        got = self.run_all(15.1, sounds=[{"start": 15.02, "end": 15.09, "text": "총소리"}])
        self.assertEqual([s["text"] for s in got[-1]["sounds"]], ["총소리"])

    def test_send_is_in_time_order(self):
        self.run_all(5, {3.4: [event(3, 3.0, "pixel", "체력바 칸의 그림이 31% 바뀜")]}, texts=[row(2.5, 3, "88생존")],
                     speech=[say(3.1, 3.5, "아야.")])
        self.assertEqual(self.send(1).splitlines(), [
            "[해설할 자리] 0.0~2.8초(2.8초, 14자까지)", "[이번 묶음] 0.0~5.0초",
            "[프레임 0.0초]", "[프레임 2.0초]", "[화면 2.5초] 88생존", "[프레임 3.0초]",
            "추가 이유: 체력바 칸의 그림이 31% 바뀜", "[말 3.1~3.5초] 화자 1: 아야.", "[프레임 4.0초]"])


class Asking(Run):
    """해설할 자리가 있을 때만 요청하고, 건너뛴 것과 지난 답을 다음 요청에 넣는다."""

    def test_slots_are_quiet_two_seconds_after_the_answer_can_arrive(self):
        got = self.run_all(15, voices=[{"start": 0, "end": 1}, {"start": 8, "end": 11.5}])
        self.assertEqual(got[0]["slots"], [{"start": 5, "end": 7.7}, {"start": 11.8, "end": 15}])
        got = self.run_all(15, voices=[{"start": 6.5, "end": 14}], think=0)
        self.assertEqual(got[0]["slots"], [{"start": 0, "end": 6.2}])

    def test_skipped_bundle_is_not_sent_but_its_events_are_passed_on(self):
        kill = "당신의 M416로 인해 abcd 사망했습니다-30 left"
        got = self.run_all(45, {8.0: [event(8, 8.0, "pixel", "맞음")], 5.3: [event(5.3, 5.3, "object", "차")]},
                           texts=[row(9, 11, kill), row(3, 4, "88생존")], speech=[say(1, 2, "가자.")],
                           voices=[{"start": 0, "end": 14.9}])
        self.assertEqual([b["asked"] for b in got], [False, True, True])
        self.assertFalse((self.out / "001" / "send.txt").exists())
        self.assertIn("빈 곳이 없음", got[0]["skip"])
        old = got[1]["carried"]
        self.assertEqual(([f["t"] for f in old["frames"]], old["from"]), ([5.3, 8, 14], [1]))
        self.assertEqual(([x["text"] for x in old["texts"]], [x["text"] for x in old["speech"]]), ([kill], ["가자."]))
        self.assertTrue(all((self.out / "002" / f["file"]).exists() for f in old["frames"]))
        self.assertIn("[해설하지 않고 지나간 것]\n[말 1.0~2.0초] 화자 1: 가자.\n[프레임 5.3초]", self.send(2))
        self.assertIsNone(got[1]["before"])
        self.assertIsNone(got[2]["carried"])
        self.assertEqual([x["text"] for x in got[2]["facts"]], [kill])

    def test_late_event_of_a_skipped_bundle_is_not_called_already_sent(self):
        got = self.run_all(30, {15.2: [event(13.6, 14.2, "object", "차")], 15.3: [event(12, 12.2, "object", "사람")]},
                           voices=[{"start": 0, "end": 14.9}])
        self.assertEqual(got[1]["earlier"], [])
        self.assertEqual([w["what"] for f in got[1]["carried"]["frames"] for w in f["why"]], ["차"])
        self.assertEqual(times(got[1])[0], 12.2)

    def test_late_reason_of_a_sent_picture_survives_a_skipped_bundle(self):
        self.run_all(45, {15.2: [event(13.9, 14.2, "object", "차")]}, voices=[{"start": 15.3, "end": 29.9}])
        self.assertIn("[해설하지 않고 지나간 것]\n[이미 보낸 프레임 14.0초] 추가 이유: 차(14.2초)", self.send(3))

    def test_text_still_on_screen_after_a_skipped_bundle_is_sent(self):
        got = self.run_all(30, texts=[row(14, 29, "구급 상자"), row(3, 4, "88생존")], voices=[{"start": 0, "end": 14.9}])
        self.assertEqual([(r["start"], r["text"]) for r in got[1]["texts"]["화면"]], [(15, "구급 상자")])

    def test_voice_just_before_the_cut_still_keeps_its_margin(self):
        got = self.run_all(18, voices=[{"start": 11, "end": 14.95}])
        self.assertEqual(got[1]["slots"], [{"start": 15.25, "end": 18}])
        self.assertEqual(got[0]["voices"], [{"start": 11, "end": 14.95}])

    def test_last_frame_is_repeated_as_already_sent(self):
        got = self.run_all(30)
        self.assertIsNone(got[0]["before"])
        self.assertEqual(got[1]["before"], {"t": 14.0, "file": "0014.000.jpg"})
        self.assertTrue((self.out / "002" / "0014.000.jpg").exists())
        self.assertIn("[이미 보낸 장면]\n[프레임 14.0초]\n", self.send(2))

    def test_old_answers_become_one_memo_and_missing_ones_are_marked(self):
        got = self.run_all(105, answers={n * 15 + 5: (n, f"답{n}", f"메모{n}") for n in (1, 2, 3, 5)} | {95: (4, "답4", "메모4")})
        last = got[6]["history"]
        self.assertEqual((last["memo"], [x["say"] for x in last["recent"]]), ("메모3", ["답4", "답5", None]))
        self.assertEqual(got[0]["history"], {"memo": "", "recent": []})
        self.assertEqual([x["say"] for x in got[5]["history"]["recent"]], ["답3", None, "답5"])
        self.assertTrue(self.send(7).startswith("[지금까지의 상황] 전에 한 설명을 줄인 것이라 틀렸을 수 있음\n메모3\n[바로 앞에 설명한 것]"))
        self.assertIn("75.0~90.0초: (아직 답이 오지 않음)", self.send(7))
        self.assertTrue((self.out / "004" / "answer.json").exists())


class Words(unittest.TestCase):
    def texts(self, *bundles):
        reader, out = Texts(Sorter(SIZE)), []
        for i, rows in enumerate(bundles, 1):
            out.append(reader.close(rows, i * 10.0))
        return out

    def one(self, kind, *rows):
        return [r["text"] for r in self.texts(rows)[0][0][kind]]

    def test_every_text_gets_a_kind(self):
        got, _ = self.texts([
            row(1, 2, "Momo_의 S1897로kimm0417가기절했습니다"), row(1, 2, "경기구역이제한됩니다.1분남았습니다!", (699, 670, 1221, 714)),
            row(1, 2, "붕대를사용했습니다.", (858, 870, 1060, 903)), chat(1, 2, "하나 킬햇따", 440), row(1, 2, "8", (3, 3, 5, 5))])[0]
        self.assertEqual([len(got[k]) for k in ("사건", "채팅", "화면")], [3, 1, 1])

    def test_knock_and_kill_of_one_person_stay_apart(self):
        self.assertEqual(self.one("사건", row(1, 3, "MoonTree 의 AKM 로 qwerasdfg 기절했습니다"),
                                  row(3, 6, "MoonTree의 AKM로인해 qwerasdfg 사망했습니다- 67left")),
                         ["MoonTree 의 AKM 로 qwerasdfg 기절했습니다", "MoonTree의 AKM로인해 qwerasdfg 사망했습니다- 67left"])

    def test_misread_kill_is_merged_and_best_spelling_kept(self):
        self.assertEqual(self.one("사건", row(2, 2.5, "SAMPLED리1의 S1897로인에 HanD리l0t2이 사망했습니다 89 len", score=0.80),
                                  row(2.5, 7, "SAMPLE0ZI의 S1897로인해 Handelot2이사망했습니다-89left", (21, 846, 479, 871), 0.89)),
                         ["SAMPLE0ZI의 S1897로인해 Handelot2이사망했습니다-89left"])

    def test_different_victims_are_not_merged(self):
        rows = [row(1, 3, "TestCkoff의S1897로인해 Tobinzi사망했습니다 -67left"), row(4, 6, "TestCkoff의S1897로인해 Bob사망했습니다"),
                row(1, 5, "PlayersA의 M16A4로 M_xxxxxx2가 기절했습니다", (21, 820, 400, 845)),
                row(1, 5, "PlayersA의 M16A4로 M_xxxxxx5가 기절했습니다", (21, 846, 400, 871)),
                row(7, 8, "A의 M416로 인해 M_xxxxxx2 사망했습니다-83 left"), row(8, 9, "A의 M416로 인해 M_xxxxxx5 사망했습니다-82 left")]
        self.assertEqual(len(self.one("사건", *rows)), 6)

    def test_same_item_used_again_later_is_another_event(self):
        self.assertEqual(len(self.one("사건", *[row(t, t + 1.5, "에너지 드링크를 사용했습니다.") for t in (1, 7, 12)])), 3)

    def test_one_death_read_in_two_groups_becomes_one(self):
        self.assertEqual(len(self.one("사건", row(1, 1.5, "Qz517의펀치를사용한헤드샷으로ab00c2323이사망했습니다", (21, 846, 480, 871)),
                                      row(2, 2.5, "qz517의펀치를사용한헤드샷으로aib00c2323이사망했습니다-86left", (21, 846, 520, 871)),
                                      row(3, 4, "Qz517의펀치를사용한헤드샷으로ab00c2323이사망했습니다", (21, 846, 480, 871)))), 1)

    def test_clipped_piece_joins_the_whole_message_even_with_higher_score(self):
        whole = "당신 의 M416로 TESTcan1try기절했습니다"
        self.assertEqual(self.one("사건", row(1, 2, whole, (741, 748, 1177, 777)), row(2, 2.5, "기절했습니다", (1051, 747, 1177, 780), 1.0)), [whole])

    def test_zone_messages_with_other_numbers_are_other_events(self):
        self.assertEqual(len(self.one("사건", row(1, 2, "경기 구역이 제한됩니다.1분 남았습니다!"), row(3, 4, "경기 구역이 제한됩니다.2분 남았습니다!"))), 2)

    def test_chat_moving_up_is_one_line_but_two_people_are_two(self):
        self.assertEqual(self.one("채팅", chat(1, 3, "저쪽으로 보내버리자", 520), chat(3, 6, "저쪽으로보내버리자", 464)), ["저쪽으로 보내버리자"])
        self.assertEqual(len(self.one("채팅", chat(1, 3, "ㅋㅋㅋㅋㅋㅋ", 520), chat(1, 3, "ㅋㅋㅋㅋㅋㅋ", 460))), 2)
        self.assertEqual(len(self.one("채팅", chat(1, 3, "ㅋㅋㅋㅋㅋㅋ", 460), chat(4, 6, "ㅋㅋㅋㅋㅋㅋ", 520))), 2)
        self.assertEqual(len(self.one("채팅", chat(1, 3, "1킬!", 520), chat(3, 6, "2킬!", 464))), 2)

    def test_other_number_in_the_same_place_is_not_a_piece(self):
        self.assertEqual(self.one("화면", row(1, 1.5, "0 1킬 65생존", (1579, 22, 1893, 74)), row(1.5, 2.5, "85생존", (1790, 24, 1894, 75))),
                         ["0 1킬 65생존", "85생존"])
        self.assertEqual(self.one("화면", row(1, 3, "88생존", (1792, 30, 1892, 73)), row(3, 3.5, "생존", (1839, 32, 1891, 71))), ["88생존"])

    def test_similar_chat_of_two_people_is_kept(self):
        self.assertEqual(len(self.one("채팅", chat(1, 2, "쭉날아갔다", 520), chat(2, 3, "쭉 날아감", 464))), 2)
        self.assertEqual(len(self.one("채팅", chat(1, 2, "가나다맨 ㅋㅋㅋ", 520), chat(2, 3, "ㅋㅋㅋ", 520))), 2)
        self.assertEqual(len(self.one("채팅", chat(1, 2, "ㅅㅅ", 520), chat(2, 3, "ㅋㅋㅋ", 464))), 2)

    def test_text_that_continues_into_the_next_bundle_is_not_sent_again(self):
        message = "Foo1234 의 UMP9로 BBTDD기절했습니다"
        (first, _), (second, again), (third, _) = self.texts(
            [row(8, 10, message, (21, 846, 325, 871))], [row(10, 12, message, (21, 820, 325, 845))], [row(28, 29, message)])
        self.assertEqual([len(x["사건"]) for x in (first, second, third)], [1, 0, 1])
        self.assertEqual(again, 1)

    def test_whole_message_is_sent_when_only_a_piece_was_sent_before(self):
        whole = "당신의 SCAR-L로Tkiwankia기절했습니다"
        _, (second, _) = self.texts([row(9.5, 10, "제절했습니다", (976, 747, 1164, 780))], [row(10, 14, whole, (755, 750, 1165, 779))])
        self.assertEqual([r["text"] for r in second["사건"]], [whole])


class FakePart:
    """물건·픽셀 부분을 대신한다."""

    found, changed = [], False

    def __init__(self, at=None):
        self.at = at

    def feed(self, t, image):
        return [event(t, t, "object", "차가 보임")] if t == self.at else []


class Build(unittest.TestCase):
    def test_small_video_goes_all_the_way(self):
        with tempfile.TemporaryDirectory() as folder:
            video, out = Path(folder) / "a.avi", Path(folder) / "out"
            writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (160, 90))
            for _ in range(175):
                writer.write(IMAGE)
            writer.release()
            old = out / "009"
            old.mkdir(parents=True)
            (old / "bundle.json").write_text("옛 결과", encoding="utf-8")
            (out / "메모.txt").write_text("남아야 함", encoding="utf-8")
            audio = [{"type": "speech", "start": 1, "end": 2, "speaker": 1, "text": "안녕."},
                        {"type": "sound", "start": 3, "end": 4, "label": "총소리", "also": ["불꽃놀이"]}]
            texts = {"width": 160, "texts": [row(16.3, 17.0, "끝 글자", (1, 1, 9, 9))]}
            with contextlib.redirect_stdout(io.StringIO()):
                index = build.build(video, out, FakePart(5.0), FakePart(), texts,
                                    {"timeline": audio, "speaker_turns": [{"start": 1, "end": 2.2, "speaker": 0}]})
            self.assertEqual([(b["frames"], b["extra"]) for b in index["buffers"]], [(9, 1), (1, 0)])
            self.assertEqual(json.loads((out / "index.json").read_text(encoding="utf-8")), index)
            self.assertIn("[소리 3.0~4.0초] 총소리, 불꽃놀이", (out / "001" / "send.txt").read_text(encoding="utf-8"))
            self.assertIn("끝 글자", (out / "002" / "send.txt").read_text(encoding="utf-8"))
            self.assertFalse(old.exists())
            self.assertTrue((out / "메모.txt").exists())
            self.assertEqual({"median", "p95"}, set(index["timing"]["objects"]))


if __name__ == "__main__":
    unittest.main()
