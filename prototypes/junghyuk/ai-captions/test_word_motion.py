"""word_motion.py를 가짜 답으로 시험한다. 구글에는 아무것도 보내지 않는다.

python test_word_motion.py
"""

import copy
import sys

sys.dont_write_bytecode = True
import word_motion as M  # noqa: E402


def cue(i, start, end, text, kind="dialogue"):
    return {"id": i, "startMs": start, "endMs": end, "cueType": kind, "text": text}


def said(*words):
    return [{"text": t, "startMs": a, "endMs": b} for t, a, b in words]


TRACK = {"cues": [cue(0, 0, 1000, "오늘은 맑아요."), cue(1, 1000, 2000, "지금 당장 나가!"), cue(2, 2000, 3000, "문이 쾅 닫힘", "sfx"), cue(3, 3000, 4000, "어? 없어졌다"), cue(4, 4000, 5000, "문이 쿵 닫힘", "sfx")]}
SPOKEN = said(("오늘", 0, 300), ("은", 300, 400), ("맑아요.", 400, 1300), ("지금", 1000, 1200), ("당장", 1200, 1500), ("나가!", 1500, 2000), ("어?", 3000, 3300), ("없어졌다", 3300, 4000))


def fake(first, alone=None, see=0.9, sent=None):
    """줄의 글마다 정해 둔 확률로 답하는 ask. first는 앞뒤 줄이 붙은 물음, alone은 줄 하나만 묻는 물음의 답이다."""

    def ask(bodies):
        out = []
        for b in bodies:
            lead, q = b["input"][0]["text"], b["questions"]
            text = lead.split('"')[1]
            if sent is not None:
                sent.append((text, sorted(q), len(b["input"])))
            if "see" in q:
                out.append({"see": {"noul": see}, "col": {"probabilities": {"c1": 1.0}}, "row": {"probabilities": {"r2": 0.5, "r3": 0.5}}})
            elif "word" in q:
                keys = list(q["word"]["criteria"])
                out.append({"word": {"probabilities": {k: float(k in ("w1", "쾅!")) for k in keys}}})
            else:
                sure = first if "Lines before" in lead or "Lines after" in lead else (alone or first)
                got = sure.get(text, {})
                out.append(None if got is None else {k: {"noul": got.get(k, 0.1)} for k in q})
        return out

    return ask


def run(*a, shot=lambda ms: b"png", **k):
    t = copy.deepcopy(TRACK)
    assert M.add_words(t, SPOKEN) == 0
    n = M.add_motion(t, fake(*a, **k), shot)
    return n, {(c["id"], w["text"]): (w["effect"], w.get("fly")) for c in t["cues"] for w in c["words"] if "effect" in w}, t


# 단어 시각: 둘로 나뉜 단어는 잇고, 줄 밖으로 나간 끝은 줄 안으로 자른다
t = copy.deepcopy(TRACK)
assert M.add_words(t, SPOKEN) == 0
assert t["cues"][0]["words"] == said(("오늘은", 0, 400), ("맑아요.", 400, 1000)), t["cues"][0]
# 글자가 다르면 못 붙인 줄로 세고, 예전 단어를 남기지 않는다
t["cues"][0]["text"] = "내일은 맑아요."
assert M.add_words(t, SPOKEN) == 1 and "words" not in t["cues"][0]

# 문턱을 넘은 줄만 단어 하나가 움직이고, 나머지 줄은 가만히 둔다
n, got, t = run({"지금 당장 나가!": {"strong": 0.9}})
assert (n, got) == (1, {(1, "당장"): ("strong", None)}), got
# 앞뒤 줄 없이 다시 물은 확률이 낮으면 움직이지 않는다
assert run({"지금 당장 나가!": {"strong": 0.9}}, {"지금 당장 나가!": {"strong": 0.5}})[0] == 0
# 말이 사라지는 움직임은 0.8부터다. 못 미치면 다음 것으로 바꾸지 않고 가만히 둔다
assert run({"어? 없어졌다": {"vanish": 0.79, "strong": 0.7}})[0] == 0
assert run({"어? 없어졌다": {"vanish": 0.8}})[1] == {(3, "없어졌다"): ("vanish", None)}

# 문이 화면에 보이면 그 자리에서 튀어나오고, 보이지 않으면 자막 안에서만 움직인다. 튀어나오는 종류가 아니면 화면을 보지 않는다
slam = {"문이 쾅 닫힘": {"slam": 0.9}, "문이 쿵 닫힘": {"hit": 0.9}}
asked = []
_, got, _ = run(slam, sent=asked)
assert got == {(2, "쾅"): ("slam", {"text": "쾅!", "x": 0.1, "y": 0.4}), (4, "쿵"): ("hit", None)}, got
assert [t for t, q, _ in asked if "see" in q] == ["문이 쾅 닫힘"]
assert run(slam, see=0.4)[1][(2, "쾅")] == ("slam", None)
assert run(slam, shot=None)[1][(2, "쾅")] == ("slam", None)
# 효과음은 다시 묻지 않는다. 처음부터 앞뒤 줄 없이 묻기 때문이다
assert sum("slam" in q for t, q, _ in asked if t == "문이 쾅 닫힘") == 1

# 답이 없으면 가만히 둔다. 다시 돌리면 지난번 표시를 지운다
assert run({"지금 당장 나가!": None})[0] == 0
t["cues"][1]["words"][0]["effect"] = "urgent"
assert M.add_motion(t, lambda bodies: [None] * len(bodies)) == 0
assert not any("effect" in w or "fly" in w for c in t["cues"] for w in c["words"])

# 붙인 단어는 모두 줄 안에 있고, 글을 이으면 줄의 글과 같다 (I3)
for c in t["cues"]:
    assert " ".join(w["text"] for w in c["words"]) == c["text"]
    assert all(c["startMs"] <= w["startMs"] < w["endMs"] <= c["endMs"] for w in c["words"]), c
print("통과")
