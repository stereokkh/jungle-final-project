"""yamnet.py 시험. 모델 대신 소리의 세기를 점수로 주는 가짜를 쓴다."""

import contextlib
import io
import json
import os
import runpy
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.dont_write_bytecode = True
import numpy as np
import onnxruntime as ort
import yamnet as Y

asked = []


class Fake:
    def get_inputs(self):
        return [SimpleNamespace(name="wav")]

    def run(self, _, given):
        asked.append(1)
        return [np.abs(given["wav"]).mean() * np.linspace(0.1, 1, 521)[None]]


def scores(*flags: str) -> dict:
    """명령으로 부른 것과 같다"""
    out = io.StringIO()
    with patch.object(ort, "InferenceSession", lambda *_, **__: Fake()), patch.object(Path, "exists", lambda p, real=Path.exists: p.name == "split.onnx" or real(p)), patch.object(sys, "argv", ["", str(sound), *flags]), contextlib.redirect_stdout(out):
        runpy.run_path(str(Path(Y.__file__)), run_name="__main__")
    return json.loads(out.getvalue())


with tempfile.TemporaryDirectory() as folder:
    sound = Path(folder, "a.pcm")
    wave = np.concatenate([np.sin(np.arange(32000) / 9) * 9000, np.zeros(32000), np.sin(np.arange(32000) / 5) * 3000]).astype("<i2")
    sound.write_bytes(wave.tobytes())
    plain, song = scores(), scores("--song")
    once = len(asked) // 2
    assert set(plain) == set(Y.GROUPS) and set(song) == {"sing", "talk", "music"} and None in plain["speech"] and once > 4 and not list(Path(folder).glob("*.json"))
    # --keep이면 같은 소리를 한 번만 듣고, 점수는 따로 들은 것과 같다
    asked.clear()
    assert (scores("--keep"), scores("--keep"), scores("--song", "--keep")) == (plain, plain, song) and len(asked) == once, len(asked)
    # 소리를 새로 꺼냈으면 남겨 둔 점수를 쓰지 않는다
    sound.write_bytes((wave // 2).tobytes())
    late = Path(folder, "a.yam.json").stat().st_mtime + 1
    os.utime(sound, (late, late))
    assert scores("--keep") == scores() != plain and [p.name for p in Path(folder).iterdir() if p != sound] == ["a.yam.json"]
print("통과")
