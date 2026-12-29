import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from bundle import Bundler, Sorter, Texts, timeline
from common import group_areas
from custom import Customs, check
from jobs import Refused
from pixels import Pixels

BOX = [0.1, 0.1, 0.5, 0.2]


def setting(**more):
    return {"name": "커스텀 1", "ocr": [{"name": "댓글", "box": BOX}], "pixel": [{"name": "체력바", "box": BOX, "percent": 30}], "object": None, **more}


class Saving(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.customs = Customs(Path(folder.name) / "custom.json")

    def test_save_rename_and_remove(self):
        self.assertEqual(self.customs.all(), [])
        self.customs.save(setting())
        self.customs.save(setting(name="커스텀 2"))
        self.customs.save(setting(name="배그"), was="커스텀 1")
        self.assertEqual([x["name"] for x in self.customs.all()], ["배그", "커스텀 2"])
        with self.assertRaises(Refused) as why:
            self.customs.save(setting(name="배그"))
        self.assertEqual(why.exception.status, 409)
        self.customs.remove("배그")
        self.assertEqual([x["name"] for x in self.customs.all()], ["커스텀 2"])
        self.assertIsNone(self.customs.find(""))
        with self.assertRaises(Refused):
            self.customs.find("배그")

    def test_broken_file_is_not_overwritten(self):
        self.customs.file.write_text("{깨짐", encoding="utf-8")
        with self.assertRaises(Refused):
            self.customs.save(setting())
        self.assertEqual(self.customs.file.read_text(encoding="utf-8"), "{깨짐")

    def test_strange_settings_are_refused(self):
        same = {"name": "가", "box": BOX}
        for bad in ([], setting(name=" "), setting(name=3), setting(ocr=[same, same]), setting(ocr="가"), setting(ocr=[same] * 13),
                    setting(ocr=[{"name": "가", "box": [0.5, 0, 0.1, 1]}]), setting(ocr=[{"name": "가", "box": [0, 0, float("nan"), 1]}]),
                    setting(pixel=[{**same, "percent": 0}]), setting(pixel=[{**same, "percent": True}]), setting(object=[0, 0, 0, 0])):
            with self.assertRaises(Refused):
                check(bad)

    def test_names_cannot_break_the_text_for_the_vlm(self):
        self.assertEqual(check(setting(name="가]\n[프레임"))["name"], "가프레임")
        self.assertIsNone(check(setting(object=[-1, 0, 1, 2]))["object"])


class Changing(unittest.TestCase):
    def run_bar(self, values, percent=30):
        pixels, out = Pixels([{"name": "바", "box": [0, 0, 1, 1], "percent": percent}]), []
        for i, value in enumerate(values):
            image = np.zeros((20, 200, 3), np.uint8)
            image[:, :round(200 * value)] = 255
            out += pixels.feed(i / 10, image)
        return out

    def test_slow_drain_adds_up(self):
        found = self.run_bar([1 - i / 100 for i in range(100)])
        self.assertEqual(len(found), 3)
        self.assertEqual({e["kind"] for e in found}, {"pixel"})

    def test_single_flash_and_small_change_are_ignored(self):
        self.assertEqual(self.run_bar([1] * 5 + [0] + [1] * 5), [])
        self.assertEqual(self.run_bar([1] * 5 + [0.8] * 20), [])

    def test_restless_place_rests_between_events(self):
        self.assertLessEqual(len(self.run_bar([1, 1, 0, 0] * 25)), 10)


def row(text, start, end, area="댓글", order=0, y=100):
    return {"text": text, "score": 0.9, "box": [100, y, 400, y + 30], "start": start, "end": end, "area": area, "order": order}


class Reading(unittest.TestCase):
    def close(self, *rows):
        return [r["text"] for r in Texts(Sorter((1920, 1080))).close(rows, 15)[0]["칸"]]

    def test_same_time_keeps_the_order_of_adding(self):
        line = lambda area, order, y: {"text": f"{area} 글자", "score": 0.9, "box": [0, y, 100, y + 20], "area": area, "order": order}  # noqa: E731
        shots = [(t / 2, [line("댓글", 0, 500), line("킬로그", 1, 10)]) for t in range(4)]
        self.assertEqual([r["area"] for r in group_areas(shots, 0.5, 2)], ["댓글", "킬로그"])
        with tempfile.TemporaryDirectory() as out:
            bundler = Bundler(Path(out), (1920, 1080))
            bundler.texts = [row("나중에 추가한 칸", 1, 4, "킬로그", 1, 10), row("먼저 추가한 칸", 1, 4, "댓글", 0, 500)]
            for i in range(160):
                bundler.feed(i / 10, np.zeros((90, 160, 3), np.uint8))
            text = (Path(out) / "001" / "send.txt").read_text(encoding="utf-8")
        self.assertLess(text.index("[댓글 1.0초] 먼저 추가한 칸"), text.index("[킬로그 1.0초] 나중에 추가한 칸"))

    def test_scrolled_line_is_one_but_same_text_in_another_area_is_two(self):
        self.assertEqual(self.close(row("오늘 방송 재밌네요", 1, 3, y=400), row("오늘 방송 재밋네요", 3.2, 5, y=300)), ["오늘 방송 재밌네요"])
        self.assertEqual(len(self.close(row("오늘 방송 재밌네요", 1, 3), row("오늘 방송 재밌네요", 1, 3, "자막", 1))), 2)

    def test_clock_is_sent_once_but_scores_are_kept(self):
        self.assertEqual(self.close(row("43:40", 1, 1.9), row("43:39", 2, 2.9), row("43:38", 3, 3.9)), ["43:40"])
        self.assertEqual(len(self.close(row("점수 85점입니다", 1, 1.9), row("점수 80점입니다", 2, 2.9))), 2)

    def test_chat_is_not_a_fact_and_numbers_are_not_pieces(self):
        sorter, chat = Sorter((1920, 1080)), {**row("저 방금 기절했습니다", 1, 3), "box": [1630, 500, 1900, 530]}
        self.assertEqual([sorter.read(r)["what"] for r in (chat, row("당신이 기절했습니다", 1, 3))], [None, "기절"])
        self.assertEqual(self.close(row("9킬", 1, 2), row("10킬", 2, 5)), ["9킬", "10킬"])

    def test_two_areas_with_the_same_order_are_not_mixed(self):
        # 공유하는 중에 앞 칸을 지우면 뒤 칸이 그 차례를 물려받는다
        areas = [row("반가워요", 1, 3, "댓글", 0), row("승리했습니다", 1, 3, "킬로그", 0)]
        self.assertEqual(timeline([], [], {"사건": [], "채팅": [], "화면": [], "칸": areas}, [], []), ["[댓글 1.0초] 반가워요", "[킬로그 1.0초] 승리했습니다"])

    def test_skipped_bundle_hands_over_area_text(self):
        with tempfile.TemporaryDirectory() as out:
            bundler = Bundler(Path(out), (1920, 1080))
            bundler.voices = [{"start": 0, "end": 15.2}]
            bundler.texts = [row(f"수다 떠는 긴 채팅 글 {i}번째 " + "가" * 60, 1 + i / 5, 2 + i / 5) for i in range(40)] + [row("상대 팀이 전멸", 1, 3, "킬로그", 1, 500)]
            for i in range(310):
                bundler.feed(i / 10, np.zeros((90, 160, 3), np.uint8))
            two = json.loads((Path(out) / "002" / "bundle.json").read_text(encoding="utf-8"))
        self.assertIn("상대 팀이 전멸", [r["text"] for r in two["carried"]["texts"]])
        self.assertLessEqual(sum(len(r["text"]) for r in two["carried"]["texts"]), 1500)


if __name__ == "__main__":
    unittest.main()
