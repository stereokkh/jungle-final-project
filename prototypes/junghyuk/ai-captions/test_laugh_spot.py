"""모델 없이 웃는 얼굴 고르기와 장면 고르기를 시험한다. python test_laugh_spot.py"""

import json
import os
import sys
import tempfile
from pathlib import Path

import av
import numpy as np

sys.dont_write_bytecode = True
import laugh_spot as F  # noqa: E402
import word_motion as M  # noqa: E402

left, right, tiny = (0.2, 0.2, 0.3, 0.5), (0.7, 0.2, 0.8, 0.5), (0.5, 0.3, 0.52, 0.38)
one = lambda happy, *others, box=left: [(box, happy), *others]  # noqa: E731

# 웃는 얼굴이 하나면 그 얼굴 위다. 안 웃는 옆사람이 있어도 된다
assert F.laugher([one(0.9), one(1.0)]) == [(0.25, 0.39)] * 2
assert F.laugher([one(0.9, (right, 0.1))] * 2) == [(0.25, 0.39)] * 2 and F.laugher([[(left, 0.1), (right, 0.9)]]) == [(0.75, 0.39)]
# 웃기 시작하는 첫 화면이 조금 약해도 평균으로 본다
assert F.laugher([one(0.5), one(1.0), one(1.0)]) and not F.laugher([one(0.2), one(1.0), one(1.0)])
# 안 웃거나, 둘이 웃거나, 얼굴이 없거나, 한 화면에서 사라지면 띄우지 않는다
for looks in ([one(0.7)] * 2, [one(0.9, (right, 0.6))] * 2, [[]], [], [one(0.9), []]):
    assert F.laugher(looks) is None, looks
# 작은 얼굴은 표정을 알 수 없다. 훨씬 큰 얼굴이 웃을 때만 무시한다
assert F.laugher([one(1.0, box=tiny)]) is None and F.laugher([one(1.0, (tiny, 0.0))])
assert F.laugher([one(1.0, (tiny, 0.0), box=(0.2, 0.2, 0.25, 0.31))]) is None and F.laugher([one(1.0, (tiny, 0.0), box=(0.2, 0.2, 0.25, 0.33))]) is None
# 화면 사이에 자리가 크게 뛰면 다른 사람이다
assert F.laugher([one(1.0), one(1.0, box=right)]) is None
# 얼굴이 화면 위에 붙으면 글자를 얼굴 옆의 넓은 쪽에 띄운다. 화면은 y보다 0.24 위에 그린다
high, far = (0.3, 0.0, 0.45, 0.3), (0.6, -0.05, 0.75, 0.3)
assert F.laugher([one(1.0, box=high)]) == [(0.54, 0.39)] and F.laugher([one(1.0, box=far)]) == [(0.51, 0.39)]
# 한 화면에서라도 붙으면 그 글자는 내내 같은 쪽 옆이다
assert F.laugher([one(1.0, box=high), one(1.0, box=(0.3, 0.15, 0.45, 0.45))]) == [(0.54, 0.39), (0.54, 0.54)]
# 넓은 쪽에 다른 얼굴이 있으면 반대쪽, 둘 다 안 되면 그대로 위다. 위에 자리가 있으면 옆으로 가지 않는다
assert F.laugher([one(1.0, ((0.5, 0.05, 0.62, 0.3), 0.0), box=high)]) == [(0.21, 0.39)]
assert F.laugher([one(1.0, box=(0.1, 0.0, 0.9, 0.9))]) == [(0.5, 0.19)]
assert F.laugher([one(1.0, box=(0.3, 0.13, 0.45, 0.4))]) == [(0.375, 0.32)]
# 끝에 걸린 얼굴도 자리는 화면 안이다
assert F.laugher([one(1.0, box=(-0.1, 0.9, 0.02, 1.2))]) == [(0.0, 1.0)]
# 처음에 못 띄운 웃음은 0.2초마다 본 화면에서 웃는 얼굴 하나가 0.6초 이어지는 때부터 띄운다 → (늦출 ms, 떠 있을 ms, 자리)
calm, glad, spot = one(0.1), one(1.0), (0.25, 0.39)
assert F.later([calm, calm, *[glad] * 6], 1600) == (400, 1200, [spot] * 6) and F.later([glad] * 4, 800) == (0, 800, [spot] * 4)
# 얼굴이 사라지면 글자도 거기서 끝난다
assert F.later([glad] * 5 + [[]] * 3, 2500) == (0, 1000, [spot] * 5) and F.later([[], *[glad] * 4, [], glad], 2500) == (200, 800, [spot] * 4)
# 셋만 이어지거나, 남은 장면이 0.8초가 안 되거나, 둘이 함께 웃은 화면이 있으면 띄우지 않는다
both = one(1.0, (right, 0.7))
assert F.later([glad, glad, glad, [], glad, glad, glad], 1400) is None is F.later([calm, *[glad] * 4], 900) and F.later([glad] * 6 + [both], 2500) is None and F.later([], 2500) is None


def film(path: Path, kind: str, cut: int, frames: int = 50) -> None:
    """cut번째 화면에서 장면이 바뀌는 10장/초 영상"""
    with av.open(str(path), "w", format=kind) as out:
        stream = out.add_stream("mpeg2video" if kind == "mpegts" else "mpeg4", rate=10 if kind != "mpegts" else 25)
        stream.codec_context.width, stream.codec_context.height, stream.codec_context.pix_fmt = 64, 36, "yuv420p"
        for i in range(frames):
            picture = np.zeros((36, 64, 3), "uint8")
            picture[(slice(None), slice(0, 32)) if i < cut else (slice(18, None), slice(None))] = 230
            out.mux(stream.encode(av.VideoFrame.from_ndarray(picture, "rgb24")))
        out.mux(stream.encode())


# 첫 장면에서는 아무도 안 웃고, 바뀐 장면에서 오른쪽 사람이 웃는다
side = lambda p: p[:, : p.shape[1] // 2].mean() - p[:, p.shape[1] // 2 :].mean()  # noqa: E731
read = lambda p: [(left, 0.0)] if side(p) > 50 else [(right, 1.0)]  # noqa: E731
with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "a.mp4")
    film(path, "mp4", 15)
    find = F.of_video(path, read)
    assert F.of_video(Path(folder, "없음.mp4"), read)(1600, 2500, 4000) is None and F.of_video(path, lambda p: 1 / 0)(1600, 2500, 4000) is None  # 화면을 못 읽어도 멈추지 않는다
    at = {"text": "하하", "x": 0.75, "y": 0.39}
    assert find(1500, 1100, 4000) == at | {"path": [[t, 0.75, 0.39] for t in (100, 600)], "startMs": 1500, "lastMs": 2600}
    assert find(1000, 2500, 4000) == at | {"path": [[t, 0.75, 0.39] for t in range(0, 2000, 200)], "startMs": 1600, "lastMs": 3500}  # 웃기 시작한 때부터 띄운다
    assert find(0, 900, 4000) is None and find(4700, 2500, 6000) is None  # 아무도 안 웃거나, 영상이 곧 끝난다
    path = Path(folder, "a.ts")
    film(path, "mpegts", 25, 100)  # 1초에 장면이 바뀌는 4초짜리 조각
    with av.open(str(path)) as box:
        pts = next(box.decode(video=0)).pts
    part = (10_000, pts, path.read_bytes())
    got = F.of_parts([part], {"startMs": 10_500, "endMs": 12_000}, read)  # 0.5초 뒤에 장면이 바뀌므로 바뀐 장면에서 띄운다
    assert got["text"] == "하하" and (got["x"], got["y"]) == (0.75, 0.39) and 11_000 <= got["startMs"] <= 11_200 and "lastMs" not in got, got
    assert F.of_parts([part], {"startMs": 10_000, "endMs": 11_500}, read) is None  # 처음 장면이 1초 이어지고, 거기에는 웃는 사람이 없다
    assert F.of_parts([part], {"startMs": 20_000, "endMs": 21_000}, read) is None and F.of_parts([], {"startMs": 0, "endMs": 900}, read) is None

# 얼굴 보기가 어디서 실패하든 word_motion.py는 끝까지 돌고, 웃음 줄과 다른 줄이 그대로 남는다
os.environ["CAPTION_AI"], M.Q.A.ON, M.Q.send, M.Q.rest, M.Q._clip, M.Q.note = "bedrock", True, lambda *_: {"error": "닫힘"}, lambda: 0, lambda *_: {}, lambda *_: None
with tempfile.TemporaryDirectory() as folder:
    film(path := Path(folder, "a.mp4"), "mp4", 5)
    (sound := Path(folder, "a.pcm")).write_bytes(bytes(160_000))
    broken = [Path(folder, n) for n in ("얼굴.onnx", "표정.onnx")]
    for p in broken:
        p.write_bytes(b"not a model")
    os.environ["CAPTION_SOUND"], sys.argv, real = str(sound), ["", str(path), str(out := Path(folder, "a.json"))], F.reader
    rows = [{"id": i, "startMs": a, "endMs": a + 2000, "cueType": kind, "text": text} for i, (a, kind, text) in enumerate([(0, "dialogue", "네"), (1000, "sfx", "웃음소리"), (3000, "sfx", "전화 소리")])]
    for way, pops in ((lambda: read, True), (lambda: lambda p: 1 / 0, False), (real, False)):  # 잘 됨, 화면마다 실패, 깨진 모델 파일
        F.reader, (F.P.MODEL, F.MODEL) = way, broken
        out.write_text(json.dumps({"cues": rows}), encoding="utf-8")
        M.main()
        got = json.loads(out.read_text(encoding="utf-8"))["cues"]
        assert [(c["text"], c["startMs"], c["endMs"]) for c in got] == [(c["text"], c["startMs"], c["endMs"]) for c in rows], got
        assert [w["effect"] for c in got[1:] for w in c["words"] if "effect" in w] == ["laugh", "phone"] and ("fly" in got[1]["words"][0]) == pops, got

print("통과")
