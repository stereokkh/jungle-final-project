"""구글에 보내지 않고 얼굴 네모와 말하는 사람 고르기를 시험한다. python test_speaker_spot.py"""

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import av

import speaker_spot as P

left, right = (0.2, 0.2, 0.3, 0.4), (0.7, 0.2, 0.8, 0.4)
assert P.overlap(left, left) == 1 and P.overlap(left, right) == 0
assert P.merge([left, (0.21, 0.2, 0.31, 0.4), right]) == [(0.2, 0.2, 0.31, 0.4), right]  # 조금 움직인 얼굴은 하나로 합친다


def said(see=0.9, **col):
    return {"see": {"noul": see}, "col": {"probabilities": col or {"c4": 1.0}}, "row": {"probabilities": {"r2": 1.0}}}


near = lambda a, faces: (at := P.speaker(a, faces)) and tuple(round(v, 2) for v in at)  # noqa: E731
assert near(said(), [left, right]) == (0.75, 0.3) and near(said(c2=1.0), [left, right]) == (0.25, 0.3)  # 답과 가까운 얼굴의 가운데
assert near(said(see=0.4), [right]) is None  # 말하는 사람이 안 보인다
assert near(said(c1=0.5, c5=0.5), [left, right]) is None  # 자리가 두 곳으로 갈렸다
assert near(said(c4=1.0), [left]) is None and near(None, [right]) is None and near(said(), []) is None  # 그 자리에 얼굴이 없다
assert near(said(), [(0.6, 0.2, 0.7, 0.4), right]) is None  # 똑같이 가까운 두 얼굴
assert near(said(), [(0.68, 0.2, 0.7, 0.24), (0.6, 0.1, 0.8, 0.5)]) == (0.7, 0.3)  # 뒤에 작게 있는 얼굴은 보지 않는다

line = {"startMs": 1000, "endMs": 1400, "text": "그래", "cueType": "dialogue"}
(start, said, gone), *_ = P.shown([line])
assert (start, said) == (1000, 1400) and gone > said and line["endMs"] == 1400  # 짧은 줄은 더 남고, 원래 줄은 그대로다

spot = lambda x, **more: {"near": {"x": x, "y": 0.3, "faces": []}} | more  # noqa: E731
lines = [spot(0.7), spot(0.71, turn=True), spot(0.7), spot(0.2, turn=True), {"turn": True}]
assert P.doubt(lines) == 2 and ["x" in c.get("near", {}) for c in lines] == [False, False, True, True, False]  # 두 사람의 말이 한 얼굴에 붙은 짝만 모르는 것으로 바꾼다
assert lines[0]["near"] == {"faces": []}  # 피할 얼굴은 남는다

import numpy as np

flat, other = np.tile(np.arange(32, dtype="int16") * 8, (18, 1)), np.tile(np.arange(18, dtype="int16")[:, None] * 14, (1, 32))
assert P.same_people([left, right], [right, (0.25, 0.2, 0.35, 0.4)]) and not P.same_people([left], [right]) and not P.same_people([left], [left, right])
assert P.same_view([left], [right], flat, flat)  # 얼굴 하나가 움직였다
assert not P.same_view([left, right], [left, right], flat, flat) and not P.same_view([left], [left], flat, other)  # 둘 이상이거나 장면이 바뀌면 다시 묻는다

lines = [spot(0.7), spot(0.71, turn=True), spot(0.3), spot(0.2, turn=True)]
assert P.doubt(lines, [0, 1, 1, 3]) == 3 and ["x" in c["near"] for c in lines] == [False, False, False, True]  # 뒷줄의 답을 다시 쓴 줄도 함께

with tempfile.TemporaryDirectory() as folder:  # 1.5초에 장면이 바뀌는 3초짜리 영상
    path = Path(folder, "cut.mp4")
    with av.open(str(path), "w") as out:
        stream = out.add_stream("mpeg4", rate=10)
        stream.codec_context.width, stream.codec_context.height, stream.codec_context.pix_fmt = 64, 36, "yuv420p"
        for i in range(30):
            picture = np.zeros((36, 64, 3), "uint8")
            picture[(slice(None), slice(0, 32)) if i < 15 else (slice(18, None), slice(None))] = 230
            out.mux(stream.encode(av.VideoFrame.from_ndarray(picture, "rgb24")))
        out.mux(stream.encode())
    spans = [(0, 3000, 3000), (0, 1400, 1400), (0, 1700, 1700), (1600, 3000, 3000)]
    half = lambda picture: picture[:, : picture.shape[1] // 2].mean() - picture[:, picture.shape[1] // 2 :].mean()  # noqa: E731
    cuts = lambda find, some=spans: [cut for *_, cut, _ in P.watch(path, some, find)]  # noqa: E731
    assert cuts(lambda picture: [left] if half(picture) > 50 else [right]) == [True, False, False, False]  # 말끝 가까이(EDGE)의 전환은 따지지 않는다
    # 줄마다 되돌리지 않고 이어 읽어도 줄 하나씩 따로 읽은 것과 같다. 붙은 줄, 겹친 줄, 떨어진 줄, 앞으로 돌아가는 줄, 영상이 끝난 뒤의 줄
    mixed = [(0, 500, 700), (700, 1000, 1200), (900, 1500, 1800), (2500, 2800, 2900), (1000, 1400, 1700), (2600, 3000, 9000), (2700, 3000, 9000)]
    look = lambda picture: [(round(half(picture) / 1000 + 0.3, 3), 0.2, round(half(picture) / 1000 + 0.5, 3), 0.4)]  # noqa: E731
    plain = lambda rows: [(photo.tobytes(), now, every, cut, small.tobytes()) for photo, now, every, cut, small in rows]  # noqa: E731
    assert plain(P.watch(path, mixed, look)) == [x for span in mixed for x in plain(P.watch(path, [span], look))]
    real, back = av.open, []

    @contextlib.contextmanager
    def counted(name: str):
        with real(name) as box:
            yield SimpleNamespace(streams=box.streams, start_time=box.start_time, decode=box.decode, seek=lambda *a, **k: back.append(box.seek(*a, **k)))

    with patch.object(av, "open", counted):
        assert len(list(P.watch(path, mixed, look))) == 7 and len(back) == 4, back  # 처음, 겹친 줄, 앞으로 돌아가는 줄, 끝난 뒤의 줄만 되돌린다
    assert cuts(lambda picture: [left], spans[:1]) == [False]  # 화면이 바뀌어도 얼굴 자리가 그대로면 같은 사람이다

# 한 영상에서 MOST번까지만 묻는다. 나머지 줄도 버리지 않고, 피할 얼굴만 적어 누군지 모르는 줄로 둔다
asked = []
sender = lambda key, got: lambda bodies: asked.extend(bodies) or got.update(asked=len(asked)) or [{"see": {"noul": 0.9}, "col": {"probabilities": {"c4": 1.0}}, "row": {"probabilities": {"r2": 1.0}}}] * len(bodies)  # noqa: E731
with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "cues.json")
    path.write_text(json.dumps({"cues": [{"startMs": 2000 * i, "endMs": 2000 * i + 1500, "text": "말", "cueType": "dialogue", "turn": True} for i in range(5)]}), encoding="utf-8")
    fakes = patch.multiple(P, MODEL=path, MOST=3, finder=lambda: None, watch=lambda _, spans, find: ((np.zeros((9, 16, 3), "uint8"), [right], [right], False, flat) for _ in spans), doubt=lambda *_: 0)
    with fakes, patch.object(P.M, "sender", sender), patch.multiple(P.Q, rest=lambda: 0, _clip=lambda *_: {"type": "audio"}), patch.multiple(P.Q.G, sound_file=lambda _: contextlib.nullcontext(), read_key=lambda: ""):
        with patch.object(sys, "argv", ["", "film.mp4", str(path)]), contextlib.redirect_stdout(io.StringIO()) as note:
            P.main()
    lines = [c["near"] for c in json.loads(path.read_text(encoding="utf-8"))["cues"]]
assert len(asked) == 3 and ["x" in n for n in lines] == [True] * 3 + [False] * 2 and all(n["faces"] == [list(right)] for n in lines) and "3번을 물어" in note.getvalue(), (len(asked), lines, note.getvalue())

# Claude가 거절하면 첫 줄만 묻고, 나머지는 화면을 PNG로 묶지도 않는다. 피할 얼굴은 그대로 적는다
import bedrock as A  # noqa: E402


class Refuses:
    def invoke_model(self, **_):
        raise type("AccessDeniedException", (Exception,), {})


pictures = []

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "cues.json")
    path.write_text(json.dumps({"cues": [{"startMs": 2000 * i, "endMs": 2000 * i + 1500, "text": "말", "cueType": "dialogue", "turn": True} for i in range(5)]}), encoding="utf-8")
    import screen_text as T

    with patch.multiple(P, MODEL=path, finder=lambda: None, watch=lambda _, spans, find: ((np.zeros((9, 16, 3), "uint8"), [right], [right], False, flat) for _ in spans)), patch.multiple(A, ON=True, closed_until=0.0, client=lambda _: Refuses()):
        with patch.object(T, "png", lambda photo: pictures.append(1) or b""), patch.multiple(P.Q, rest=lambda: 0, note=lambda *_: None, _clip=lambda *_: {"type": "audio"}), patch.multiple(P.Q.G, sound_file=lambda _: contextlib.nullcontext(), read_key=lambda: ""):
            with patch.object(sys, "argv", ["", "film.mp4", str(path)]), contextlib.redirect_stdout(io.StringIO()) as note:
                P.main()
    lines = [c["near"] for c in json.loads(path.read_text(encoding="utf-8"))["cues"]]
assert lines == [{"faces": [list(right)]}] * 5 and len(pictures) == 1 and "요청 1번" in note.getvalue(), (lines, pictures, note.getvalue())

if P.MODEL.exists():  # 얼굴이 없는 화면
    assert P.finder()(np.zeros((360, 640, 3), "uint8")) == []
print("통과")
