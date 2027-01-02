"""word_motion.py를 가짜 답으로 시험한다. 구글에는 아무것도 보내지 않는다.

python test_word_motion.py
"""

import contextlib
import copy
import io
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
import word_motion as M  # noqa: E402


def cue(i, start, end, text, kind="sfx"):
    return {"id": i, "startMs": start, "endMs": end, "cueType": kind, "text": text}


def flies(text, x, y, start, **k):
    return {"text": text, "x": x, "y": y, "path": [[t, x, y] for t in M.LOOKS[: 2 if "to" in k else None] if t < k.get("lastMs", 10**9) - start], "startMs": start} | k


TRACK = {"cues": [cue(0, 0, 1000, "지금 당장 나가!", "dialogue"), cue(1, 1000, 2000, "문이 쾅 닫힘"), cue(2, 2000, 3000, "문이 쿵 닫힘"), cue(3, 3000, 4000, "꺅")]}


TO = {"x": 0.22, "y": 0.9}  # 왼쪽 문에서 나온 글자가 오른쪽 아래 바닥으로 떨어진다


def fake(first, see=0.9, sent=None):
    """줄의 글마다 정해 둔 확률로 답하는 ask."""

    def ask(bodies):
        out = []
        for b in bodies:
            text, q = b["input"][0]["text"].split('"')[1], b["questions"]
            if sent is not None:
                sent.append((text, sorted(q)))
            if "see" in q:
                out.append({"see": {"noul": see}, "col": {"probabilities": {"c1": 1.0}}, "row": {"probabilities": {"r2": 0.5, "r3": 0.5}}} | ({"land": {"probabilities": {"r5": 0.9, "out": 0.1}}} if "land" in q else {}))
            elif "word" in q:
                out.append({"word": {"probabilities": {k: float(k in ("w1", "쾅!")) for k in q["word"]["criteria"]}}})
            else:
                got = first.get(text, {})
                out.append(None if got is None else {k: {"noul": got.get(k, 0.1)} for k in q})
        return out

    return ask


def run(*a, shot=lambda ms: b"png", **k):
    t = copy.deepcopy(TRACK)
    n = M.add_motion(t, fake(*a, **k), shot)
    return n, {(c["id"], w["text"]): (w["effect"], w.get("fly")) for c in t["cues"] for w in c.get("words", []) if "effect" in w}, t


# 문이 화면에 보이면 그 자리에서 튀어나오고, 보이지 않으면 자막 안에서만 움직인다. 튀어나오는 종류가 아니면 화면을 보지 않는다
slam, asked = {"문이 쾅 닫힘": {"slam": 0.9}, "문이 쿵 닫힘": {"hit": 0.9}, "지금 당장 나가!": {"scream": 0.9}}, []
n, got, t = run(slam, sent=asked)
assert (n, got) == (2, {(1, "쾅"): ("slam", flies("쾅!", 0.1, 0.4, 1000, to=TO)), (2, "쿵"): ("hit", flies("쾅!", 0.1, 0.4, 2000, to=TO))}), got
assert [x for x, q in asked if "see" in q] == ["문이 쾅 닫힘"] * 2 + ["문이 쿵 닫힘"] * 2  # 떨어지는 글자는 화면 두 장에서 확인한다
# 대사는 묻지도 않고, 자막 줄도 처음 그대로다
assert "지금 당장 나가!" not in [x for x, _ in asked] and t["cues"][0] == TRACK["cues"][0]
assert run(slam, see=0.74)[1][(1, "쾅")] == ("slam", None)
assert run(slam, shot=None)[1][(1, "쾅")] == ("slam", None)

# 문턱(0.6)을 넘은 줄만 움직인다. 단어가 하나뿐이면 어느 단어인지 묻지 않는다
asked = []
assert run({"꺅": {"fear": 0.6}, "문이 쿵 닫힘": {"hit": 0.59}}, sent=asked)[1] == {(3, "꺅"): ("fear", None)}
assert not [x for x, q in asked if "word" in q]

# 답이 없으면 가만히 둔다. 다시 돌리면 지난번 표시를 지운다
assert run({"문이 쾅 닫힘": None})[0] == 0
assert M.add_motion(t, lambda bodies: [None] * len(bodies)) == 0
assert not any("effect" in w or "fly" in w for c in t["cues"] for w in c.get("words", []))

# 정해 둔 이름은 어떤 움직임인지 묻지 않는다. 화면에서 튀어나올 수 있는 것만 자리를 묻고, 답이 없어도 자막 안에서는 움직인다
assert set(M.KNOWN) <= M.FIXED and all((e in M.NOISE or e in M.GENTLE) and n < len(t.split()) for t, (e, n) in M.KNOWN.items())
# 문 닫히는 줄만 0.5초 먼저 뜨고, 화면에서 튀어나오는 줄과 다른 문은 그대로다
shut = [M.dress({"text": t, "startMs": b, "endMs": 4000}) for t, b in (("문 닫히는 소리", 2000), ("문 닫히는 소리", 200), ("문 여는 소리", 2000), ("문 닫히는 소리", 2000))]
shut[3]["words"][0]["fly"] = {"text": "탁!"}
M.early(shut)
assert [c["startMs"] for c in shut] == [1500, 0, 2000, 2000] and shut[0]["words"][0]["startMs"] == 1500, shut
assert M.KNOWN["서랍 여닫는 소리"] == M.KNOWN["문 여는 소리"] and "띵동" in M.KNOWN and "초인종 소리" not in M.FIXED
assert M.KNOWN[M.Q.DOOR] == ("rattle", 0) and M.KNOWN["물소리"] == ("flow", 0) and M.KNOWN["불타는 소리"] == ("fire", 0)  # 여는지 닫는지 모르는 문은 덜컥거리기만 한다
known = {"cues": [cue(1, 0, 900, "문이 쾅 하는 소리"), cue(2, 1000, 1900, "발소리"), cue(3, 2000, 2900, "쿵 소리")]}
for ask, fly in ((lambda bodies: [None] * len(bodies), None), (fake({}, sent=(asked := [])), flies("쾅!", 0.1, 0.4, 0, to=TO))):
    k = copy.deepcopy(known)
    assert M.add_motion(k, ask, lambda ms: b"png") == 2
    assert [(w["text"], w["effect"], w.get("fly")) for c in k["cues"] for w in c["words"] if "effect" in w] == [("쾅", "slam", fly), ("쿵", "thud", fly and fly | {"startMs": 2000})]
assert [q for _, q in asked] == [["col", "land", "row", "see"]] * 4 + [["word"]], asked  # 이름만으로 글자가 정해지는 것은 튀어나올 글자를 묻지 않는다
# 문이 움직이면 떨어지기 바로 전의 자리에서 날아간다
turn = iter(["c4", "c3"])  # 0.7 → 0.5
step = lambda bodies: [{"see": {"noul": 0.9}, "col": {"probabilities": {next(turn): 1.0}}, "row": {"probabilities": {"r3": 1.0}}, "land": {"probabilities": {"r5": 1.0}}} if "see" in b["questions"] else None for b in bodies]  # noqa: E731
k = {"cues": [cue(1, 0, 900, "문이 쾅 하는 소리")]}
M.add_motion(k, step, lambda ms: b"png")
assert [w["fly"]["to"] for w in k["cues"][0]["words"] if "fly" in w] == [{"x": 0.38, "y": 0.9}], k
# 떨어질 자리: 바닥이 안 보이거나 시작 자리보다 낮지 않으면 화면 맨 아래, 옆으로는 더 넓은 쪽
floor = lambda row: [{"land": {"probabilities": row}}]  # noqa: E731
assert M.land(floor({"r5": 1.0}), 0.6, 0.4) == {"x": 0.48, "y": 0.9} and M.land(floor({"r4": 0.4, "out": 0.6}), 0.2, 0.4) == {"x": 0.32, "y": 1.0} and M.land(floor({"r1": 1.0}), 0.2, 0.5)["y"] == 1.0
assert M.land(floor({"out": 1.0}), 0.6, 0.4, 0.88)["y"] == 0.88 == M.land(floor({"r5": 1.0}), 0.6, 0.4, 0.88)["y"]  # 검은 띠 위에 떨어진다

# 장면이 바뀌면 사라지고, 너무 빨리 바뀌면 바뀐 장면에서 띄운다. 이어지는 장면이 없으면 자막 안에서만 움직인다
laugh = lambda calm, ask=fake({}): (k := {"cues": [cue(1, 1000, 4000, "웃음소리")]}, M.add_motion(k, ask, lambda ms: b"png", calm))[0]["cues"][0]["words"][0]  # noqa: E731
assert laugh(lambda ms: 9999) == {"text": "웃음소리", "startMs": 1000, "endMs": 4000, "effect": "laugh", "fly": flies("하하", 0.1, 0.4, 1000)}
assert laugh(lambda ms: 900)["fly"] == flies("하하", 0.1, 0.4, 1000, lastMs=1900)
assert laugh(lambda ms: 500 if ms < 1500 else 9999)["fly"] == flies("하하", 0.1, 0.4, 1550)
assert "fly" not in laugh(lambda ms: 300)
# 자리는 따라가되, 크게 뛰거나 한 장이라도 안 보이거나 답이 빠지면 튀어나오지 않는다
at = lambda see, col: {"see": {"noul": see}, "col": {"probabilities": {col: 1.0}}, "row": {"probabilities": {"r3": 1.0}}}  # noqa: E731
assert M.path([100, 600], [at(0.9, "c2"), at(0.9, "c3")]) == [[100, 0.3, 0.5], [600, 0.5, 0.5]]
assert M.path([100, 600], [at(0.9, "c1"), at(0.9, "c5")]) is M.path([100, 600], [at(0.9, "c2"), at(0.7, "c2")]) is M.path([100, 600], [at(0.9, "c2"), None]) is None
assert M.path([100], [at(0.9, "c2"), at(0.7, "c2")]) == [[100, 0.3, 0.5]]  # 화면 하나에 두 번 물었으면 평균을 본다
both = at(0.9, "c2") | {"col": {"probabilities": {"c2": 0.5, "c4": 0.5}}}
assert M.path([100], [both]) is None  # 두 사람 사이의 빈 곳에 붙이지 않는다
assert set(M.WORD) <= M.FIXED
# 장면이 바뀌었는지: 밝기가 같아도 무늬가 다르면 바뀐 것이고, 조금 밝아진 것은 같은 장면이다. 양옆의 검은 띠는 보지 않는다
import numpy as np  # noqa: E402

one, two = (np.zeros((18, 32), "int16") for _ in range(2))
one[:, 8:24], two[:, 8:24] = np.arange(16) * 4 + 40, np.arange(16)[::-1] * 4 + 40
assert M.changed(one, two) and not M.changed(one, one + 3) and M.changed(one, one * 3)
# 물소리는 장면마다 다른 글자가 나온다. 모르겠다고 하거나 확률이 낮으면 글자 없이 자막만 움직이고, 비는 묻지 않는다
for text, word, odds, out in (("물소리", "쪼르륵", 0.9, "쪼르륵"), ("물소리", "보글보글", 0.7, "보글보글"), ("물소리", "보글보글", 0.5, None), ("물소리", "none", 0.9, None), ("빗소리", "쏴아", 0.9, None)):
    sent, base = [], fake({})
    ask = lambda bodies, word=word, odds=odds, sent=sent, base=base: [sent.append(b) or {"word": {"probabilities": {k: odds if k == word else 0.0 for k in M.WET}}} if b["questions"].get("word", {}).get("criteria") == M.WET else base([b])[0] for b in bodies]  # noqa: E731
    k = {"cues": [cue(1, 1000, 4000, text)]}
    M.add_motion(k, ask, lambda ms: b"png")
    w = k["cues"][0]["words"][0]
    assert w["effect"] == "flow" and w.get("fly", {}).get("text") == out and len(sent) == (text == "물소리"), (text, word, odds, w)
# 우는 소리와 비명은 말과 절반 넘게 겹치면 튀어나오지 않는다. 웃음은 말과 겹쳐도 된다
for text, end, out in (("흐느끼는 소리", 3000, False), ("흐느끼는 소리", 2000, True), ("비명", 3000, False), ("웃음소리", 3000, True)):
    k = {"cues": [cue(1, 1000, 4000, text), cue(2, 1000, end, "말", "dialogue")]}
    M.add_motion(k, fake({}), lambda ms: b"png")
    assert ("fly" in k["cues"][0]["words"][0]) == out, (text, end)
row = {"id": 1, "startMs": 0, "endMs": 900, "text": "문이 쾅 하는 소리"}
assert [w.get("effect") for w in M.dress(row)["words"]] == [None, "slam", None, None] and "words" not in row  # 라이브의 줄은 그대로 두고 새 줄을 준다
assert "effect" not in M.dress(row | {"text": "발소리"})["words"][0]
# 화면마다 소리를 함께 보내 한 번, 화면만 보내 한 번 묻는다
got = []
M.add_motion({"cues": [cue(1, 1000, 4000, "웃음소리")]}, lambda b: got.extend(b) or [None] * len(b), lambda ms: b"png", None, lambda ms: {"type": "audio", "at": ms})
assert [b["input"][-1]["type"] for b in got] == ["audio", "image"] * 3 and got[0]["input"][-1]["at"] == 1000 and "input" in got[0] and len(M.spot("웃음소리", b"png")["input"]) == 2

# AWS를 쓸 때는 화면마다 한 번만 묻는다. Claude는 소리를 듣지 못해서, 소리를 함께 주면 같은 그림을 두 번 보내고 돈도 두 번 낸다
quiet = {"rest": lambda: 0, "_clip": lambda *_: {"type": "audio"}}
video = {"frame": lambda _, ms: str(ms).encode(), "calm_ms": lambda *_: 9999, "bottom": lambda *_: 1.0, "sender": lambda key, got: lambda bodies: sent.extend(bodies) or fake({})(bodies)}
files = {"sound_file": lambda _: contextlib.nullcontext(), "loudness": lambda _: [], "read_key": lambda: ""}
with tempfile.TemporaryDirectory() as folder, patch.multiple(M, **video), patch.multiple(M.Q, **quiet), patch.multiple(M.Q.G, **files):
    for on, times in ((True, 1), (False, 2)):
        sent, path = [], Path(folder, "cues.json")
        path.write_text(json.dumps({"cues": [cue(1, 1000, 4000, "문이 쾅 하는 소리"), cue(2, 6000, 9000, "전화 소리")]}), encoding="utf-8")
        with patch.object(M.Q.A, "ON", on), patch.object(sys, "argv", ["", "film.mp4", str(path)]), contextlib.redirect_stdout(io.StringIO()):
            M.main()
        looks = [b["input"][1]["data"] for b in sent if "see" in b["questions"]]
        assert len(set(looks)) == 5 and all(looks.count(x) == times for x in looks), (on, looks)  # 문은 두 장, 전화는 석 장
        assert any(p["type"] == "audio" for b in sent for p in b["input"]) != on, on
        assert [w["fly"]["text"] for c in json.loads(path.read_text(encoding="utf-8"))["cues"] for w in c["words"] if "fly" in w] == ["쾅!", "따르릉"], on

# 웃는 얼굴을 이 컴퓨터에서 찾으면(laugh) 웃음소리는 묻지 않는다. 못 찾으면 줄만 움직인다. 다른 소리는 그대로 묻는다
got, asked = [], []
for out in (flies("하하", 0.3, 0.4, 1000, lastMs=2100), None):
    k = {"cues": [cue(1, 1000, 4000, "웃음소리"), cue(2, 6000, 8000, "전화 소리")]}
    M.add_motion(k, lambda b: asked.extend(b) or [None] * len(b), lambda ms: b"png", lambda ms: 1100, laugh=lambda *when, out=out: got.append(when) or out)
    assert k["cues"][0]["words"][0].get("fly") == out and k["cues"][0]["words"][0]["effect"] == "laugh" and "fly" not in k["cues"][1]["words"][0], k
assert got == [(1000, 1100, 4000)] * 2 and all("웃음소리" not in b["input"][0]["text"] for b in asked) and asked, got

# 붙인 단어는 줄 안에 있고, 글을 이으면 줄의 글과 같다 (I3)
for c in t["cues"][1:]:
    assert " ".join(w["text"] for w in c["words"]) == c["text"]
    assert all(c["startMs"] <= w["startMs"] < w["endMs"] <= c["endMs"] for w in c["words"]), c

# 소리의 크기: 큰 소리는 1보다 크고 작은 소리는 작다. 말이 줄을 다 덮으면 잴 수 없어 붙이지 않는다
t = {"cues": [cue(1, 0, 1000, "웃음소리"), cue(2, 2000, 3000, "웃음소리"), cue(3, 4000, 5000, "웃음소리"), cue(4, 3900, 5100, "말", "dialogue")]}
loud = [1e4] * 200
loud[:20], loud[40:60] = [1e6] * 20, [1e3] * 20
assert M.add_force(t, loud) == 2 and t["cues"][0]["force"] > 1 > t["cues"][1]["force"] and "force" not in t["cues"][2], t
print("통과")
