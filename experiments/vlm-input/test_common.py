"""시각이 고르지 않거나 그림이 비거나 길이가 없는 영상. 그림의 밝기를 시각으로 삼아 확인한다."""

import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

import prepare
from common import frames, measure


def write(path, times, **options):
    with av.open(str(path), "w", options=options) as box:
        stream = box.add_stream("libvpx" if path.suffix == ".webm" else "libx264", rate=30)
        code = stream.codec_context
        code.width, code.height, code.pix_fmt = 160, 96, "yuv420p"
        stream.time_base = stream.codec_context.time_base = Fraction(1, 1000)
        for t in times:
            frame = av.VideoFrame.from_ndarray(np.full((96, 160, 3), round(20 + t * 10), np.uint8), format="bgr24")
            frame.pts, frame.time_base = round(t * 1000), Fraction(1, 1000)
            box.mux(stream.encode(frame))
        box.mux(stream.encode(None))


def seen(image):
    return (float(image.mean()) - 20) / 10


class Frames(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_uneven_spacing_keeps_real_times(self):
        write(self.root / "a.mp4", [i / 25 for i in range(200)] + [8 + i / 5 for i in range(60)])
        got = list(frames(self.root / "a.mp4"))
        self.assertLess(max(abs(t - seen(image)) for t, image in got), 0.5)  # 간격이 고른 영상도 밝기 오차가 0.39다
        self.assertGreater(got[-1][0], 19.5)
        part = [t for t, _ in frames(self.root / "a.mp4", start=10, seconds=3)]
        self.assertTrue(9.99 <= part[0] < 10.3 and 12.5 < part[-1] < 13)

    def test_gap_repeats_the_last_picture(self):
        write(self.root / "a.mp4", [i / 10 for i in range(30)] + [12 + i / 10 for i in range(30)])
        got = list(frames(self.root / "a.mp4"))
        times = [t for t, _ in got]
        self.assertEqual(times, sorted(times))
        self.assertLess(max(np.diff(times)), 0.25)
        self.assertTrue(all(abs(seen(image) - 2.9) < 0.3 for t, image in got if 3 < t < 11.9))
        self.assertAlmostEqual(next(t for t, _ in frames(self.root / "a.mp4", start=6, seconds=2)), 6, 1)

    def test_recording_without_duration(self):
        write(self.root / "a.webm", [i / 10 for i in range(80)], live="1")
        duration, size = measure(self.root / "a.webm")
        self.assertTrue(7.8 <= duration <= 8.2)
        self.assertEqual(size, (160, 96))


class Prepare(unittest.TestCase):
    def test_late_sound_moves_the_words(self):
        found = {"timeline": [{"start": 0, "end": 2.36}], "speaker_turns": [{"start": 1, "end": 2}]}
        self.assertEqual(prepare.shift(found, 5.99), {"timeline": [{"start": 5.99, "end": 8.35}],
                                                      "speaker_turns": [{"start": 6.99, "end": 7.99}]})

    def test_failure_stops_the_other_and_tells_which_failed(self):
        code = ("import sys, time; from pathlib import Path; import prepare as p\n"
                "p.read_texts = lambda v, t: p.run([sys.executable, '-c', 'import time; time.sleep(60)'], '.')\n"
                "p.read_sounds = lambda v, t: p.run([sys.executable, '-c', 'import time; time.sleep(1); 1/0'], '.')\n"
                "p.HERE = Path(sys.argv.pop()); p.check = lambda v: (True, True, 0); p.main()")
        (self_video := Path(tempfile.mkdtemp()) / "a.mp4").write_bytes(b"a")
        done = subprocess.run([sys.executable, "-X", "utf8", "-c", code, str(self_video), "--name=a", str(self_video.parent)],
                              cwd=Path(__file__).parent, capture_output=True, timeout=30, encoding="utf-8")
        self.assertIn("말과 소리 듣기에 실패했습니다", done.stderr.splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
