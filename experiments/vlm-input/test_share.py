import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from api import Api
from jobs import Refused
from share import Share

# live.py 대신 돌린다. 받은 것의 종류와 크기를 차례로 알린다
LIVE = """
import json, sys
from listen import messages
say = lambda **x: print(json.dumps(x), flush=True)
print("모델이 찍은 안내")
say(state="ready")
got = []
for kind, _, body in messages():
    if body == b"die":
        sys.exit("그래픽 메모리가 모자랍니다.")
    got.append([kind.decode(), len(body)])
    say(state="on", got=got)
say(state="ending")
say(state="done")
"""


def wait(ready, seconds=10):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if got := ready():
            return got
        time.sleep(0.02)
    raise AssertionError("기다리던 일이 일어나지 않았다")


class Sharing(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.gpu = threading.Lock()
        self.share = Share(self.gpu, Path(folder.name), [sys.executable, "-X", "utf8", "-c", LIVE])
        self.addCleanup(self.share.kill)

    def state(self, want):
        return wait(lambda: self.share.view()["state"] == want)

    def test_pictures_and_sound_pass_through_until_stopped(self):
        name = self.share.start(3.0)
        self.state("ready")
        for kind, body in ((b"J", b"a" * 300_000), (b"S", b"b" * 8000), (b"P", b"")):
            self.share.give(name, kind, body)
        wait(lambda: len(self.share.view().get("got", [])) == 3)
        self.assertEqual(self.share.view()["got"], [["J", 300_000], ["S", 8000], ["P", 0]])
        self.assertTrue(self.gpu.locked())
        self.share.stop(name)
        self.state("done")
        wait(lambda: not self.gpu.locked())
        with self.assertRaises(Refused) as why:
            self.share.give(name, b"J", b"x")
        self.assertEqual(why.exception.status, 410)

    def test_chosen_ranges_go_first_and_can_change(self):
        name = self.share.start(custom={"name": "가"})
        self.share.change(name, None)
        wait(lambda: len(self.share.view().get("got", [])) == 2)
        self.assertEqual(self.share.view()["got"], [["C", len('{"name":"가"}'.encode())], ["C", 4]])

    def test_only_one_at_a_time_and_not_while_a_file_is_processed(self):
        with self.gpu, self.assertRaises(Refused) as why:
            self.share.start()
        self.assertEqual(why.exception.status, 409)
        name = self.share.start()
        with self.assertRaises(Refused):
            self.share.start()
        with self.assertRaises(Refused):
            self.share.give("다른 이름", b"J", b"x")
        self.share.stop(name)
        self.state("done")
        self.share.start()

    def test_can_start_again_as_soon_as_it_says_done(self):
        class Slow:
            """늦게 풀리는 자물쇠. 끝났다고 알린 뒤에 풀면 그 사이의 시작이 거절된다."""

            def __init__(self):
                self.lock = threading.Lock()
                self.acquire, self.locked = self.lock.acquire, self.lock.locked

            def release(self):
                time.sleep(0.3)
                self.lock.release()

        self.share.gpu = Slow()
        self.share.stop(self.share.start())
        self.state("done")
        self.share.start()

    def test_failure_tells_why_and_frees_the_graphics_card(self):
        name = self.share.start()
        self.share.give(name, b"J", b"die")
        self.state("fail")
        self.assertIn("그래픽 메모리", self.share.view()["error"])
        wait(lambda: not self.gpu.locked())

    def test_voices_reach_the_page_and_start_empty_again(self):
        self.share.command = [sys.executable, "-X", "utf8", "-c", LIVE.replace('say(state="ending")', 'say(voice={"n": 1, "argv": sys.argv[1:]})')]
        name = self.share.start(api=Api(True, "gemini-x", "windows", "k"), delay=30)
        self.share.stop(name)
        self.state("done")
        argv = self.share.view()["voices"][0]["argv"]
        self.assertEqual(argv[-4:], ["--voice", "windows", "--delay", "30"])
        self.share.start()
        self.assertEqual(self.share.view()["voices"], [])
        for delay in (0, 14, 61, float("nan")):
            with self.subTest(delay), self.assertRaises(Refused):
                self.share.start(delay=delay)

    def test_strange_interval_is_refused(self):
        for every in (1.0, 9.0, float("nan")):
            with self.assertRaises(Refused):
                self.share.start(every)


if __name__ == "__main__":
    unittest.main()
