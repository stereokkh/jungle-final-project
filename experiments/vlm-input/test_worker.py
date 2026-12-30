import json
import tempfile
import threading
import time
import unittest
from http.client import IncompleteRead
from pathlib import Path
from unittest import mock

import worker
from worker import Budget, Worker, clean


AREAS = {"name": "스트리머", "ocr": [{"name": "점수", "box": [0.1, 0.2, 0.3, 0.4]}], "pixel": [], "object": None}


class FakeFeed:
    def __init__(self):
        self.over, self.ready, self.closed = threading.Event(), threading.Event(), 0
        self.ready.set()

    def close(self):
        self.closed += 1
        self.over.set()


class FakeOnair:
    def __init__(self, live_id, warm, act):
        self.id, self.warm, self.folders, self.act, self.custom, self.changes = live_id, warm, [], act, None, []

    def change(self, custom):
        self.custom = custom
        self.changes.append(custom)

    def use(self):
        """진짜 Onair처럼 미리 켠 것을 쓴다."""
        folder, feed = self.warm
        self.warm = None
        self.folders.append(folder)
        (folder / "001").mkdir()
        (folder / "001" / "a.jpg").write_bytes(b"x")
        (folder / "index.json").write_text("{}")
        (folder / "onair.jsonl").write_text("{}")
        feed.close()

    def go(self):
        self.act(self)


class Working(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.out, self.made, self.taken, self.rows = Path(box.name), [], [], []
        self.act = FakeOnair.use
        for name, value in (("LOOK", 0.0), ("AGAIN", 0.2)):
            one = mock.patch.object(worker, name, value)
            one.start()
            self.addCleanup(one.stop)

    def warm(self):
        folder = self.out / str(len(self.made))
        folder.mkdir()
        self.made.append((folder, FakeFeed()))
        return self.made[-1]

    def take(self, live_id, channel, ready):
        self.taken.append((live_id, channel))
        return FakeOnair(live_id, ready, lambda one: self.act(one))

    def make(self, wanted=(1,), hours=1, **more):
        return Worker(lambda: self.rows, wanted and set(wanted), self.take, self.warm, Budget(hours, self.out / "worker.json"), **more)

    def test_models_are_ready_before_the_broadcast_and_again_after_it(self):
        one = self.make()
        one.step()
        one.step()
        self.assertEqual((len(self.made), self.taken), (1, []))
        self.rows = [("a", 1, "가")]
        one.step()
        self.assertEqual((self.taken, one.ready), ([("a", "가")], None))
        self.rows = []
        one.step()
        self.assertEqual(len(self.made), 2)

    def test_only_chosen_channels_are_sent_to_google(self):
        self.rows = [("a", 2, "가"), ("b", 1, "가"), ("c", 3, "나")]
        self.make().step()
        self.assertEqual(self.taken, [("b", "가")])
        self.rows = [("a", None, "가")]  # 번호를 주지 않는 옛 서버
        self.make().step()
        self.assertEqual(len(self.taken), 1)
        self.rows = [("a", 2, "가")]
        self.make(wanted=None).step()
        self.assertEqual(self.taken[1], ("a", "가"))

    def test_pictures_are_removed_but_the_record_stays(self):
        self.rows = [("a", 1, "가")]
        self.make().step()
        self.assertEqual([x.name for x in self.made[0][0].iterdir()], ["onair.jsonl"])
        self.make(keep=True).step()
        self.assertEqual(len(list(self.made[1][0].iterdir())), 3)

    def test_failing_broadcast_rests_while_another_is_served(self):
        def act(one):
            if one.id == "a":
                raise RuntimeError("S3")
            one.use()

        self.act, self.rows = act, [("a", 1, "가"), ("b", 2, "나")]
        one = self.make(wanted=(1, 2))
        with mock.patch("traceback.print_exc"):
            one.step()
            self.assertEqual(len(self.made), 1)
            one.step()
            self.assertIsNone(one.ready)  # 실패한 방송은 미리 켠 것을 쓰지 않았고 다음 방송이 썼다
            time.sleep(0.25)
            one.step()
        self.assertEqual([x for x, _ in self.taken], ["a", "b", "a"])

    def test_dead_broadcast_still_listed_does_not_block_others(self):
        self.act = lambda one: one.use() if one.id == "b" else None  # a는 조각이 오지 않아 그냥 끝난다
        self.rows, one = [("a", 1, "가"), ("b", 2, "나")], self.make(wanted=(1, 2))
        one.step()
        one.step()
        self.assertEqual([x for x, _ in self.taken], ["a", "b"])
        self.assertEqual(len(self.made), 1)

    def test_broadcast_ended_on_the_site_stops_but_a_failed_answer_does_not(self):
        box = []
        self.act = lambda one: box.extend(("" if time.sleep(0.02) else worker_.spend(0.0)) for _ in range(20))
        worker_ = self.make()
        with mock.patch.object(worker, "CHECK", 0.02):
            worker_.find = mock.Mock(side_effect=OSError)
            worker_.ready = self.warm()
            worker_.serve("a", "가")
            self.assertEqual(set(box), {""})
            worker_.find = lambda: []
            worker_.serve("a", "가")
        self.assertEqual(box[-1], "사이트에서 끝난 방송")

    def test_streamer_can_change_areas_while_on_air(self):
        first, second, got = {**AREAS, "object": [0, 0, 0.5, 0.5]}, AREAS, []

        def act(one):
            for left in (2, 1, 0):
                answers.append(left)
                time.sleep(0.05)
            got.extend(one.changes)

        def areas(live_id, channel):
            self.assertEqual((live_id, channel), ("a", "가"))
            if not answers or answers[-1] == 2:
                return first
            if answers[-1] == 1:
                raise worker.Refused("custom.json")  # 받지 못하면 쓰던 것을 그대로 쓴다
            return second

        answers, self.act, self.rows = [], act, [("a", 1, "가")]
        with mock.patch.object(worker, "CHECK", 0.01):
            self.make(areas=areas).step()
        self.assertEqual(got, [first, second])

    def test_unanswered_list_keeps_waiting(self):
        one = self.make()
        one.find = mock.Mock(side_effect=[OSError, IncompleteRead(b""), [("a", 1, "가")], [("a", 1, "가")]])
        one.step()
        one.step()
        self.assertEqual(self.taken, [])
        one.step()
        self.assertEqual(len(self.taken), 1)

    def test_models_that_die_while_waiting_start_again_then_give_up(self):
        one = self.make()
        with self.assertRaises(SystemExit):
            for _ in range(5):
                one.step()
                one.ready[1].ready.clear()
                one.ready[1].over.set()
        self.assertEqual(len(self.made), 3)

    def test_nothing_starts_after_the_daily_limit(self):
        one = self.make(hours=1)
        one.step()
        one.budget.spend(3600)
        self.rows = [("a", 1, "가")]
        one.step()
        self.assertEqual((self.taken, one.ready, self.made[0][1].closed), ([], None, 1))

    def test_stopping_by_hand_keeps_the_record(self):
        def act(one):
            one.use()
            raise KeyboardInterrupt

        self.act, self.rows = act, [("a", 1, "가")]
        with self.assertRaises(KeyboardInterrupt):
            self.make().go()
        self.assertEqual([x.name for x in self.made[0][0].iterdir()], ["onair.jsonl"])


class Budgets(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.file = Path(box.name) / "worker.json"

    def test_used_time_survives_a_restart_and_clears_the_next_day(self):
        self.assertEqual(Budget(1, self.file).spend(1800), "")
        one = Budget(1, self.file)
        self.assertEqual(one.used, 1800)
        self.assertTrue(one.spend(1800))
        self.assertFalse(Budget(1, self.file).left())
        self.file.write_text(json.dumps({"day": "2000-01-01", "used": 9999}))
        self.assertTrue(Budget(1, self.file).left())

    def test_record_open_elsewhere_does_not_stop_the_broadcast(self):
        one = Budget(1, self.file)
        one.save()
        with self.file.open():
            self.assertEqual(one.spend(20), "")
        self.assertEqual(one.used, 20)

    def test_broken_record_does_not_count_from_zero(self):
        self.file.write_text("{")
        with self.assertRaises(SystemExit):
            Budget(1, self.file)


class Listing(unittest.TestCase):
    def test_oldest_first_and_strange_ids_are_dropped(self):
        rows = [{"live_id": i, "channel": {"id": 7, "name": "가"}, "started_at": at} for i, at in (("b", "2"), ("a", "1"), ("../x", "0"))]
        with mock.patch("worker.urlopen") as opened:
            opened.return_value.__enter__.return_value.read.return_value = json.dumps({"items": rows}).encode()
            self.assertEqual(worker.lives("http://x"), [("a", 7, "가"), ("b", 7, "가")])


    def test_areas_from_the_site(self):
        with mock.patch("worker.urlopen") as opened:
            answer = opened.return_value.__enter__.return_value.read
            for body, want in ((None, None), ({k: AREAS[k] for k in ("ocr", "pixel", "object")}, AREAS)):
                answer.return_value = json.dumps({"detection": body}).encode()
                self.assertEqual(worker.detection("http://x", "a"), want)
            opened.assert_called_with("http://x/lives/a/detection", timeout=5)
            answer.return_value = json.dumps({"detection": {"ocr": [{"name": "가", "box": [1, 1, 0, 0]}]}}).encode()
            with self.assertRaises(ValueError):
                worker.detection("http://x", "a")


class Cleaning(unittest.TestCase):
    def test_file_still_held_is_tried_again(self):
        with tempfile.TemporaryDirectory() as box:
            held = open(Path(box) / "live.log", "w")
            threading.Timer(0.5, held.close).start()
            clean(Path(box))
            self.assertEqual(list(Path(box).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
