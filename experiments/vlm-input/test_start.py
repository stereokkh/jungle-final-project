"""설치 프로그램 시험: 이 폴더에서 python -m unittest test_start. 인터넷은 쓰지 않는다."""

import hashlib
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import common
import start


class StartTest(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.root = Path(box.name)

    def test_only_the_right_file_is_kept(self):
        source, file = self.root / "source", self.root / "a" / "model.bin"
        source.write_bytes(b"model")
        start.fetch(hashlib.sha256(b"model").hexdigest(), file, source.as_uri())
        self.assertEqual(file.read_bytes(), b"model")
        file.unlink()
        with patch.object(start.time, "sleep"), self.assertRaises(SystemExit):
            start.fetch("0" * 64, file, source.as_uri())
        self.assertEqual(list(file.parent.iterdir()), [])  # 틀린 것도 받다 만 것도 남기지 않는다

    def test_every_model_the_program_opens_is_listed_once(self):
        with patch.object(start, "EXPERIMENTS", self.root), patch.object(start, "fetch") as got:
            start.models("whisper-large-v3-turbo")
        names = [c.args[1].relative_to(self.root).as_posix() for c in got.call_args_list]
        self.assertEqual(len(names), len(set(names)))
        speech, screen = "audio-timeline/.cache/models/", "screen-text/.cache/models/"
        need = {speech + x for x in ("whisper-small/model.bin", "yamnet_wave15600.onnx", "yamnet_class_map.csv", "speaker_embedding.onnx", "speaker_segmentation.onnx")} \
            | {screen + x for x in ("det.onnx", "rec.onnx", "rec.yml")} | {"yolo-world/models/yoloe-26n-seg-pf.pt"}
        self.assertLessEqual(need, set(names))
        self.assertFalse([n for n in names if "turbo" in n])

    def test_speech_model_follows_the_card(self):
        big = self.root / "audio-timeline" / ".cache" / "models" / "whisper-large-v3-turbo"
        big.mkdir(parents=True)
        (big / "model.bin").touch()
        spec = type("Spec", (), {"origin": str(self.root / "torch" / "__init__.py")})
        for gpu, model, device in ((None, "whisper-small", "cpu"), ((2048.0, 7.5), "whisper-small", "cuda"), ((8192.0, 8.6), "whisper-large-v3-turbo", "cuda")):
            with self.subTest(gpu), patch.dict("os.environ"), patch.object(start, "EXPERIMENTS", self.root), \
                    patch.object(start.importlib.util, "find_spec", return_value=spec), patch("builtins.print"):
                start.os.environ.pop("KOREAN_MODEL", None)
                start.settle(gpu)
                self.assertEqual((Path(start.os.environ["KOREAN_MODEL"]).name, start.os.environ["DEVICE"]), (model, device))

    def test_kill_reaches_the_programs_below(self):
        mark = self.root / "alive"
        below = f"import time\nwhile True:\n    open({str(mark)!r}, 'a').write('x'); time.sleep(0.05)"
        run = subprocess.Popen([sys.executable, "-c", f"import subprocess, sys; subprocess.run([sys.executable, '-c', {below!r}])"])
        for _ in range(100):
            if mark.exists():
                break
            time.sleep(0.1)
        common.kill(run)
        run.wait(10)
        time.sleep(0.3)
        size = mark.stat().st_size
        time.sleep(0.4)
        self.assertEqual(mark.stat().st_size, size)


if __name__ == "__main__":
    unittest.main()
