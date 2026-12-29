import io
import sys
import tempfile
import time
import unittest
from pathlib import Path

from jobs import Jobs, Refused, clean_name


def finish(jobs):
    for _ in range(200):
        if all(j["state"] in ("done", "fail") for j in jobs.view()):
            return jobs.view()
        time.sleep(0.05)
    raise AssertionError("끝나지 않았다")


class Upload(unittest.TestCase):
    def make(self, code):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        return Jobs(root / "videos", root / "out", [sys.executable, "-c", code])

    def test_이름을_안전하게_바꾼다(self):
        self.assertEqual(clean_name("../../a:b.MP4"), ("a_b", ".mp4"))
        self.assertEqual(clean_name("con.mp4")[0], "_con")
        with self.assertRaises(Refused):
            clean_name("a.exe")

    def test_단계와_끝난_상태를_알려_준다(self):
        jobs = self.make("print('단계: 화면 글자 읽기')")
        self.assertEqual(jobs.save("게임.mp4", io.BytesIO(b"abc"), 3), "게임")
        self.assertEqual(jobs.save("게임.mp4", io.BytesIO(b"abc"), 3), "게임 (2)")
        self.assertEqual([(j["state"], j["step"]) for j in finish(jobs)], [("done", "화면 글자 읽기")] * 2)

    def test_실패하면_까닭을_주고_다음_것은_계속한다(self):
        jobs = self.make("import sys; sys.exit('화면이 없습니다.' if 'bad' in sys.argv[1] else 0)")
        jobs.save("bad.mp4", io.BytesIO(b"a"), 1)
        jobs.save("good.mp4", io.BytesIO(b"a"), 1)
        bad, good = finish(jobs)
        self.assertEqual((bad["state"], bad["error"], good["state"]), ("fail", "화면이 없습니다.", "done"))

    def test_끊긴_파일과_잘못된_값은_남기지_않는다(self):
        jobs = self.make("")
        with self.assertRaises(ConnectionError):
            jobs.save("a.mp4", io.BytesIO(b"ab"), 5)
        for size, every in ((0, 2.0), (1, 9.0), (1, float("nan"))):
            with self.assertRaises(Refused):
                jobs.save("a.mp4", io.BytesIO(b"a"), size, every)
        self.assertEqual((list(jobs.videos.iterdir()), jobs.view()), ([], []))

    def test_남은_조각은_지우고_옛_글자가_있는_이름은_피한다(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "videos").mkdir()
            (root / "parts" / "게임").mkdir(parents=True)
            (root / "videos" / ".upload-abc.part").write_bytes(b"a")
            jobs = Jobs(root / "videos", root / "out", [sys.executable, "-c", ""])
            self.assertEqual(list((root / "videos").iterdir()), [])
            self.assertEqual(jobs.save("게임.mp4", io.BytesIO(b"a"), 1), "게임 (2)")
            finish(jobs)

    def test_끄는_중에는_새로_시작하지_않는다(self):
        jobs = self.make("")
        jobs.stopping = True
        jobs.save("a.mp4", io.BytesIO(b"a"), 1)
        time.sleep(0.3)
        self.assertEqual(jobs.view()[0]["state"], "wait")


if __name__ == "__main__":
    unittest.main()
