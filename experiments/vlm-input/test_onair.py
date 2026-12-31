import json
import struct
import sys
import tempfile
import threading
import time
import unittest
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

import live
import onair
from listen import SR, Tape
from onair import Desk, Onair, Part, choose, opens

# live.py 대신 돌린다. 받은 그림과 소리의 시각을 적고, 그림 다섯 장마다 묶음을 하나 넘긴다
LIVE = """
import json, sys, time
from listen import messages
say = lambda **x: print(json.dumps(x), flush=True)
print("모델이 찍은 안내")
say(state="ready")
begun, count = None, 0
for kind, at, body in messages():
    if kind == b"J":
        begun = begun or time.monotonic()
        t, count = time.monotonic() - begun, count + 1
        say(state="on", t=round(t, 1))
        if count % 5 == 0:
            say(bundle={"n": count // 5, "sent": t, "asked": True, "slots": [{"start": max(0, t - 1.5), "end": t}]})
"""


def plain(clip, room):
    """빠르게 하지 않는 fit."""
    return clip if len(clip) / 48000 <= room else None


def clip(seconds):
    return np.full(round(seconds * 48000), 0.1, np.float32)


def segment(k, seconds=1.0, fps=10):
    """k번째 조각. 앞 조각에 이어지는 시각이 적힌 진짜 MPEG-TS."""
    folder = tempfile.mkdtemp()
    file = Path(folder) / "a.ts"
    with av.open(str(file), "w", format="mpegts") as box:
        v = box.add_stream("libx264", rate=fps, options={"bf": "0", "preset": "ultrafast"})
        v.width, v.height, v.pix_fmt = 64, 48, "yuv420p"
        a = box.add_stream("aac", rate=48000, layout="stereo")
        for i in range(round(seconds * fps)):
            f = av.VideoFrame.from_ndarray(np.full((48, 64, 3), i * 20 % 255, np.uint8), "bgr24")
            f.pts, f.time_base = round((k * seconds + i / fps) * 90000), Fraction(1, 90000)
            box.mux(v.encode(f))
        box.mux(v.encode(None))
        for i in range(int(seconds * 48000) // 1024):
            f = av.AudioFrame.from_ndarray(np.full((2, 1024), 0.05, np.float32), "fltp", "stereo")
            f.sample_rate, f.pts, f.time_base = 48000, round(k * seconds * 48000) + i * 1024, Fraction(1, 48000)
            box.mux(a.encode(f))
        box.mux(a.encode(None))
    data = file.read_bytes()
    file.unlink()
    Path(folder).rmdir()
    return data


class Fake:
    """S3 대신 쓰는 것. ready가 지나야 조각이 보인다."""

    def __init__(self):
        self.parts, self.put_, self.lock, self.old = {}, [], threading.Lock(), []

    def now(self):
        return time.time()

    def newest(self, after=-1):
        return max((n for n, (ready, *_) in self.parts.items() if n > after and time.time() >= ready), default=after)

    def get(self, n):
        ready, ts, meta = self.parts.get(n, (float("inf"), b"", {}))
        return (ts, meta) if time.time() >= ready else None

    def kept(self):
        return self.old

    def put(self, name, body, kind, cache):
        with self.lock:
            self.put_.append((name, body, time.time()))

    def named(self, name):
        return [x for x in self.put_ if x[0] == name]


class Mix:
    """소리 없이 어느 조각이 바뀌는지만 센다. 조각은 2초씩이다."""

    def __init__(self):
        self.count, self.clips = 0, []

    def add(self, n, ts):
        self.count = n + 1
        return n * 2.0, 2.0

    def hit(self, n):
        return any(at - 0.25 < n * 2 + 2 and n * 2 < at + long + 0.4 for at, long in self.clips)

    def lay(self, at, clip):
        self.clips.append((at, len(clip) / 48000))
        return [n for n in range(self.count) if self.hit(n)]

    def touched(self, n):
        return self.hit(n)

    def make(self, n):
        return b"mixed %d" % n


class Choosing(unittest.TestCase):
    slots = [{"start": 6.0, "end": 9.0}, {"start": 10.0, "end": 15.0}]

    def test_longest_slot_that_still_fits_even_if_it_must_start_later(self):
        self.assertEqual(choose(self.slots, clip(2), 0, plain)[0][0], 10.0)
        self.assertEqual(choose(self.slots, clip(2), 12.5, plain)[0][0], 12.5)
        self.assertEqual(choose([self.slots[0], {"start": 10, "end": 12}], clip(1), 7.5, plain)[0][0], 10)

    def test_reason_when_nothing_fits(self):
        self.assertEqual(choose(self.slots, clip(6), 0, plain), (None, "김"))
        self.assertEqual(choose(self.slots, clip(4), 12, plain), (None, "늦음"))
        self.assertEqual(choose(self.slots, clip(1), float("inf"), plain), (None, "늦음"))

    def test_first_segment_that_can_still_be_uploaded(self):
        parts = [Part(n, n * 2.0, 2.0, 100 + n * 2.0) for n in range(5)]
        self.assertEqual(opens(parts, 110, 20), 0.0)
        # 0번은 120초에 나가므로 119초에는 늦었다. 1번도 소리를 줄이기 시작하는 곳까지 들어가야 한다
        self.assertAlmostEqual(opens(parts, 119, 20), 2 + onair.BEFORE + 0.1)
        self.assertEqual(opens(parts, 200, 20), float("inf"))


class Settling(unittest.TestCase):
    def put(self, slots, at, long, later=(), soon=0.0, free=0.0):
        spot, why = onair.settle([{"start": a, "end": b} for a, b in slots], {"at": at}, clip(long), soon, free, plain, [{"at": t, "text": x} for t, x in later])
        return spot[0] if spot else why

    def test_order_and_moment_are_kept(self):
        self.assertEqual(self.put([(0, 8)], 7, 2.5, free=7.0), "겹침")  # 앞 해설보다 먼저 말하지 않는다
        self.assertEqual(self.put([(0, 4), (6, 9), (12, 13)], 11, 2.5), 6.5)  # 긴 자리보다 가까운 자리
        self.assertEqual(self.put([(0, 4), (12, 13)], 12, 2.5), "김")  # 한참 앞에서 미리 말하지 않는다

    def test_room_is_left_for_the_next_lines(self):
        first = self.put([(0, 7)], 2, 3, [(4, "열다섯 글자가 되는 해설이다")])
        self.assertLessEqual(first + 3 + 0.5 + 3, 7)
        self.assertEqual(self.put([(0, 1.5), (4, 14)], 1, 3, [(10, "다음")]), 4)
        self.assertEqual(self.put([(0, 1.5), (4, 14)], 1, 3, [(5, "다음")]), "겹침")


class Working(unittest.TestCase):
    def make(self, old, speak=lambda text: clip(3), delay=20.0, count=8):
        """old초 전에 마지막 조각이 끝난 방송."""
        self.rows, self.store = [], Fake()
        desk = Desk(self.store, speak, delay, lambda **r: self.rows.append(r), [], fit=plain, mixer=Mix())
        self.addCleanup(desk.close)
        now = time.time()
        for n in range(count):
            desk.add(n, b"", now - old - (count - 1 - n) * 2)
        return desk

    def ask(self, desk, slots, n=1, sent=16.0):
        count = len(self.rows)
        desk.hear({"bundle": {"n": n, "sent": sent, "asked": True, "slots": slots}})
        desk.hear({"answer": n, "text": "문이 열린다."})
        until = time.monotonic() + 3
        while len(self.rows) == count and time.monotonic() < until:
            time.sleep(0.01)
        return self.rows[count]

    def test_every_touched_segment_and_the_list_go_up(self):
        desk = self.make(old=1)
        row = self.ask(desk, [{"start": 9.0, "end": 14.0}])
        self.assertEqual((row["result"], row["at"], row["parts"]), ("올림", 9.0, [4, 5, 6]))
        time.sleep(0.05)
        self.assertEqual(sorted(x[0] for x in self.store.put_[:-1]), ["000004-ad.ts", "000005-ad.ts", "000006-ad.ts"])
        self.assertEqual(self.store.put_[-1][0], "ad.json")
        self.assertEqual(json.loads(self.store.put_[-1][1]),
                         {"lines": [{"n": 4, "offset": 1.0, "duration": 3.0, "text": "문이 열린다."}]})
        self.assertGreater(row["margin"], 0)
        # 1초 전 끝난 15초의 조각을 기준으로 센다
        self.assertAlmostEqual(row["spent"]["uploaded"], 1, delta=0.5)

    def test_starts_later_when_the_front_of_the_slot_is_already_out(self):
        # 마지막 조각(7번)이 9초 전에 끝났다. 3번은 17초 전이고 버퍼가 17.5초라 이미 늦었다
        desk = self.make(old=9, delay=17.5, speak=lambda text: clip(2))
        row = self.ask(desk, [{"start": 6.0, "end": 14.0}])
        self.assertEqual((row["result"], row["parts"][0]), ("올림", 4))
        self.assertAlmostEqual(row["at"], 8.35)

    def test_dropped_when_late_long_or_failed_and_nothing_is_uploaded(self):
        def broken(text):
            raise onair.voice.Failed("한도")

        for desk, want in ((self.make(old=30), "늦음"), (self.make(old=1, speak=lambda t: clip(9)), "김"), (self.make(old=1, speak=broken), "실패")):
            self.assertEqual(self.ask(desk, [{"start": 9.0, "end": 14.0}])["result"], want)
            self.assertEqual(self.store.put_, [])

    def test_lines_never_overlap(self):
        desk = self.make(old=1)
        self.assertEqual(self.ask(desk, [{"start": 6.0, "end": 15.0}])["at"], 6.0)
        self.assertEqual(self.ask(desk, [{"start": 6.0, "end": 15.0}], n=2)["at"], 9.5)
        self.assertEqual(self.ask(desk, [{"start": 6.0, "end": 15.0}], n=3)["result"], "겹침")

    def test_one_answer_can_be_said_several_times(self):
        desk = self.make(old=1, speak=lambda text: clip(2))
        desk.hear({"bundle": {"n": 1, "sent": 16.0, "asked": True, "slots": [{"start": 6.0, "end": 9.0}, {"start": 10.0, "end": 15.0}]}})
        desk.hear({"answer": 1, "text": "하나 둘 셋", "lines": [{"at": 6.5, "text": "하나"}, {"at": 10, "text": "둘"}, {"at": 13, "text": "셋"}]})
        until = time.monotonic() + 3
        while len(self.rows) < 3 and time.monotonic() < until:
            time.sleep(0.01)
        self.assertEqual([(r["text"], r["result"], r["at"]) for r in self.rows], [("하나", "올림", 6.5), ("둘", "올림", 10.0), ("셋", "올림", 13.0)])

    def test_segment_that_arrives_after_the_line_is_mixed_too(self):
        desk = self.make(old=1)
        self.ask(desk, [{"start": 12.8, "end": 16.0}])
        self.assertEqual(self.store.named("000008-ad.ts"), [])
        desk.add(8, b"", time.time())
        time.sleep(0.2)
        self.assertEqual(self.store.named("000008-ad.ts")[0][1], b"mixed 8")

    def test_a_segment_already_listed_is_never_changed(self):
        desk = self.make(old=19.8, delay=20)
        self.assertEqual(desk.send([7]), [None])
        self.assertEqual(self.store.put_, [])

    def test_a_line_that_cannot_all_go_up_is_taken_back(self):
        desk, put = self.make(old=1), self.store.put

        def broken(name, *rest):
            if name == "000005-ad.ts":
                raise OSError
            put(name, *rest)

        self.store.put = broken
        desk.mixer.make = lambda n: b"voice" if desk.mixer.hit(n) else b"plain"
        self.assertEqual(self.ask(desk, [{"start": 9.0, "end": 14.0}])["result"], "늦음")
        for name in ("000004-ad.ts", "000006-ad.ts"):
            self.assertEqual(self.store.named(name)[-1][1], b"plain")
        self.assertEqual(self.store.named("ad.json"), [])

    def test_an_upload_that_ends_after_its_time_counts_as_late(self):
        desk = self.make(old=1)
        self.assertIsNone(desk.put(4, b"", time.time() - 0.1))

    def test_kept_segments_are_what_viewers_heard(self):
        desk = self.make(old=1)
        with tempfile.TemporaryDirectory() as folder:
            desk.keep = Path(folder)
            self.ask(desk, [{"start": 9.0, "end": 14.0}])
            desk.add(8, b"plain", time.time())
            self.assertIsNone(desk.put(7, b"late", time.time() - 0.1))
            self.assertEqual({x.name: x.read_bytes() for x in desk.keep.iterdir()},
                             {**{f"00000{n}-ad.ts": f"mixed {n}".encode() for n in (4, 5, 6)}, "000008.ts": b"plain"})
        # 폴더가 없어져 남기지 못해도 해설은 나간다
        self.assertEqual(self.ask(desk, [{"start": 14.5, "end": 18.0}], n=2)["result"], "올림")

    def test_an_unexpected_error_is_logged_with_its_bundle(self):
        desk = self.make(old=1, speak=lambda text: 1 / 0)
        row = self.ask(desk, [{"start": 9.0, "end": 14.0}], n=7)
        self.assertEqual((row["n"], row["result"], row["text"]), (7, "실패", "문이 열린다."))


class Placing(unittest.TestCase):
    def test_sound_with_a_time_goes_to_its_place_even_if_late(self):
        one = live.Live.__new__(live.Live)
        one.tape, one.begun, one.helpers = Tape(), time.monotonic() - 9, {"hear": type("", (), {"give": lambda *a: None})()}
        tone = np.full(1600, 1000, np.int16).tobytes()
        for at in (1e-6, 0.1, 0.5, 0.55):  # 늦게 왔고, 0.2~0.5초는 비었고, 마지막은 절반이 겹친다
            one.sound(tone, at)
        self.assertAlmostEqual(len(one.tape) / SR, 0.65, places=3)
        got = one.tape[0:len(one.tape)]
        self.assertTrue(got[:3200].all() and not got[3200:7990].any() and got[8010:].all())


class Changing(unittest.TestCase):
    def test_areas_go_once_the_clock_starts_and_again_when_changed(self):
        feed = onair.Feed.__new__(onair.Feed)
        feed.order, feed.begin, feed.custom, sent = threading.Lock(), None, None, []
        feed.give, feed.show, feed.play = lambda kind, t, body: sent.append((kind, json.loads(body))), lambda: None, lambda: None
        feed.change({"ocr": [1]})
        self.assertEqual(sent, [])
        feed.start(1.0)
        feed.change({"ocr": [2]})
        feed.change(None)
        self.assertEqual(sent, [(b"C", {"ocr": [1]}), (b"C", {"ocr": [2]}), (b"C", None)])


class Following(unittest.TestCase):
    """진짜 조각과 시계, 가짜 live.py."""

    def play(self, plan, change=lambda store: None, look=lambda folder: None, **more):
        """plan: [(번호, 끊긴 횟수, 완성되는 때(초))]. change로 시작하기 전의 S3를 고친다."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        store, begin = Fake(), time.time()
        for k, (n, cuts, at) in enumerate(plan):
            store.parts[n] = (begin + at, segment(k), {"cuts": str(cuts), "end": str(begin + at)})
        change(store)
        command = [sys.executable, "-X", "utf8", "-c", LIVE]
        one = Onair(store, "test", lambda text: clip(0.5), delay=6.0, script=["가", "나"], think=0.1,
                    out=Path(folder.name), command=command, **more)
        idle, skip, onair.IDLE, onair.SKIP = onair.IDLE, onair.SKIP, 4.0, 2.0
        try:
            one.go()
        finally:
            onair.IDLE, onair.SKIP = idle, skip
        look(Path(folder.name))
        return store, [[json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
                       for f in sorted(Path(folder.name).glob("*/onair.jsonl"))]

    def test_clock_matches_and_lines_go_up_before_their_time(self):
        kept = {}

        def keep(folder):  # 임시 폴더가 지워지기 전에 읽어 둔다
            kept.update({x.name: x.read_bytes() for x in folder.glob("*/video/*.ts")})

        store, (rows,) = self.play([(n, 0, n) for n in range(10)], look=keep, keep=True)
        mixed = {name: body for name, body, _ in store.put_ if name.endswith("-ad.ts")}
        self.assertEqual({k: v for k, v in kept.items() if k in mixed}, mixed)
        plain = {k: v for k, v in kept.items() if k not in mixed}
        self.assertGreater(len(plain), 6)
        self.assertEqual(plain, {k: store.parts[int(k[:6])][1] for k in plain})
        done = [r for r in rows if r["result"] == "올림" and "text" in r]
        self.assertGreater(len(done), 3)
        self.assertLessEqual({r["text"] for r in done}, {"가", "나"})
        for name, body, at in store.put_:
            if name.endswith("-ad.ts"):
                self.assertLess(at, store.parts[int(name[:6])][0] + 6)
                self.assertEqual(struct.unpack("B", body[:1])[0], 0x47)
        self.assertEqual(store.put_[0][0], "ad.json")
        end = next(r for r in rows if r["result"] == "멈춤")
        self.assertLess(abs(end["shift"]), 0.12)
        self.assertEqual((end["why"], end["dropped"]), ("끝", 0))

    def test_reconnected_or_missing_segment_starts_over(self):
        plan = [(n, 0, n) for n in range(4)] + [(n, 1, n) for n in range(4, 9)] + [(n, 1, n) for n in range(10, 16)]
        _, runs = self.play(plan)
        # 멈출 때 하고 있던 해설은 그 뒤에 적힐 수 있다
        self.assertEqual([x["why"] for r in runs for x in r if x["result"] == "멈춤"], ["방송이 다시 연결됨", "9번 조각이 빠짐", "끝"])

    def test_warm_models_are_used_once_and_time_is_counted(self):
        folder, spent = tempfile.TemporaryDirectory(), []
        self.addCleanup(folder.cleanup)
        warm = onair.prepare(Path(folder.name), "라이브", 2.0, False, [sys.executable, "-X", "utf8", "-c", LIVE])
        self.assertTrue(warm[1].ready.wait(20))

        def spend(seconds):
            spent.append(seconds)
            return "" if len(spent) < 3 else "그만"

        old = {"n": 0, "offset": 0, "duration": 1, "text": "앞 해설"}
        store, runs = self.play([(n, 0, n) for n in range(20)], lambda s: s.old.append(old), warm=warm, spend=spend)
        self.assertEqual(json.loads(next(x[1] for x in store.put_ if x[0] == "ad.json"))["lines"], [old])
        self.assertEqual(runs, [])  # 새로 켠 것이 없다
        rows = [json.loads(x) for x in (warm[0] / "onair.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual((rows[0]["live"], [x["why"] for x in rows if x["result"] == "멈춤"]), ("test", ["그만"]))
        self.assertAlmostEqual(sum(spent), 3, delta=1.5)

    def test_one_broken_segment_does_not_stop_the_broadcast(self):
        def breaks(store):
            ready, ts, meta = store.parts[4]
            store.parts[4] = ready, ts[:564] + bytes(b if i % 188 < 40 else 255 - b for i, b in enumerate(ts[564:])), meta

        _, runs = self.play([(n, 0, n) for n in range(12)], breaks)
        self.assertEqual([x["why"] for x in runs[-1] if x["result"] == "멈춤"], ["끝"])

    def test_error_after_the_models_load_does_not_leave_it_behind(self):
        def fails(store):
            newest, calls = store.newest, []

            def once(after=-1):
                calls.append(after)
                if len(calls) == 3:  # 시작, 새 조각 기다리기 다음이 모델을 켠 뒤다
                    raise OSError
                return newest(after)

            store.newest = once

        store, _ = self.play([(n, 0, n) for n in range(10)], fails)
        self.assertGreater(len([x for x in store.put_ if x[0].endswith("-ad.ts")]), 3)

    def test_unreadable_broadcast_ends_instead_of_loading_forever(self):
        def ruins(store):
            store.parts = {n: (ready, b"\x47" + bytes(187), meta) for n, (ready, _, meta) in store.parts.items()}

        with self.assertRaises(SystemExit):
            self.play([(n, 0, n) for n in range(30)], ruins)


if __name__ == "__main__":
    unittest.main()
