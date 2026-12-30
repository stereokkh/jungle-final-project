"""maybe_sfx.py 시험. 구글에 보내지 않는다."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
import numpy as np

import maybe_sfx as X

S, Q = X.S, X.Q


def heat(**on):
    p = np.zeros((500, len(S.GROUPS)))
    for g, (a, b, v) in on.items():
        p[a:b, S.GROUPS.index(g)] = v
    return p


def line(a, b, text, kind="sfx"):
    return {"cueType": kind, "startMs": a, "endMs": b, "text": text}


# 후보: 약하게 들은 곳도 모으고, 1초 안에 다시 나면 잇고, 너무 짧은 것과 숨, 노크, 비, 파도는 버린다
assert [(r["startMs"], r["endMs"], r["score"]) for r in X.doubts(heat(dog=(100, 120, 0.12)))] == [(4000, 4800, 0.12)]
assert len(X.doubts(heat(dog=(100, 110, 0.2), cat=(130, 140, 0.2)))) == 1 and len(X.doubts(heat(dog=(100, 110, 0.2), cat=(140, 150, 0.2)))) == 2
assert X.doubts(heat(dog=(100, 104, 0.9))) == [] and X.doubts(heat(dog=(100, 120, 0.09))) == []
# 알림음과 물은 약하게 들려도(0.05) 묻는다. 나머지 소리와 0.2초보다 짧은 것은 그대로 뺀다
assert [r["family"] for r in X.doubts(heat(alarm=(100, 120, 0.06), flow=(300, 320, 0.06), dog=(500, 520, 0.06)))] == ["signal", "water"]
assert X.doubts(heat(alarm=(100, 104, 0.06), flow=(300, 320, 0.04))) == []
# 문은 아주 짧게(한 칸), 약하게 들려도 따로 모으고, 0.6 이상이면 낸다. 다른 갈래로 물었을 때의 문은 그대로 0.8이다
assert [(r["family"], r["startMs"], r["endMs"]) for r in X.doubts(heat(door=(100, 101, 0.05), laugh=(90, 120, 0.3)))] == [("other", 3600, 4800), ("door", 4000, 4040)]
assert X.doubts(heat(door=(100, 120, 0.04))) == []
assert X.pick({"name": {"probabilities": {"door": 0.6, "quiet": 0.4}}}, "door") == ("door", 0.6) and X.pick({"name": {"probabilities": {"door": 0.59}}}, "door") is None
assert X.pick({"name": {"probabilities": {"laugh": 0.9}}}, "door") is None and X.pick({"name": {"probabilities": {"knock": 0.8}}}, "door") == ("knock", 0.8)
assert X.pick({"name": {"probabilities": {"door": 0.7}}}) is X.pick({"name": {"probabilities": {"knock": 0.7}}}, "door") is X.pick({"name": {"probabilities": {"water": 0.7}}}, "door") is None
assert X.doubts(heat(body=(0, 90, 0.9), knock=(100, 190, 0.9), music=(200, 290, 0.9), wave=(300, 390, 0.9))) == []
assert X.doubts(heat(cry=(0, 400, 0.3)))[0]["endMs"] == X.LONG
assert X.doubts(heat(cry=(10, 30, 0.3))[:, :8]) and X.doubts(np.zeros((0, len(S.GROUPS)))) == []  # 칸이 적은 옛 모델 파일, 빈 소리

# 알림음과 물은 다른 소리와 붙어 있어도 따로 모은다. 비인지도 적어 둔다
two = X.doubts(heat(ding=(100, 140, 0.4), cough=(150, 170, 0.3), wet=(150, 190, 0.8), rain=(300, 400, 0.6), flow=(300, 400, 0.2)))
assert [(r["family"], r["startMs"], r["endMs"], r.get("rain")) for r in two] == [("signal", 4000, 5600, None), ("other", 6000, 6800, None), ("water", 6000, 7600, None), ("water", 12000, 16000, True)], two
assert set(X.body({}, [], "signal")["questions"]["name"]["criteria"]) == set(X.SIGNAL) and set(X.body({}, [])["questions"]["name"]["criteria"]) == set(X.NAMES)

# 이미 있는 효과음 가까이는 묻지 않는다. 대사는 상관없다. 점수가 높은 것부터 묻는다
rows = X.doubts(heat(dog=(100, 120, 0.12), cat=(300, 320, 0.4)))
assert [r["startMs"] for r in X.missing(rows, [])] == [12000, 4000]
assert [r["startMs"] for r in X.missing(rows, [line(5500, 6500, "웃음소리")])] == [12000]
laugh, pour = [line(5000, 6000, "웃음소리")], X.doubts(heat(flow=(100, 150, 0.4)))
assert [r.get("beside") for r in X.missing(pour, laugh)] == [True] and "beside" not in X.missing(pour, [])[0]
assert len(X.missing(pour, laugh)) == 1 and X.missing(pour, [line(5000, 6000, "물소리")]) == X.missing(X.doubts(heat(rain=(100, 150, 0.4))), laugh) == X.missing(X.doubts(heat(flow=(0, 450, 0.4))), laugh) == []
assert len(X.missing(rows, [line(4000, 6000, "네", "dialogue"), line(4000, 6000, "음악", "bgm")])) == 2

# 0.8 이상으로 답한 이름만 쓴다. "소리 없음"은 확률이 높아도 내지 않는다
answer = lambda **odds: {"name": {"probabilities": odds}}
assert X.pick(answer(dog=0.8, talk=0.2)) == ("dog", 0.8)
assert X.pick(answer(dog=0.79, talk=0.2)) is X.pick(answer(talk=0.99)) is X.pick(None) is X.pick({}) is X.pick(answer(모름=0.9)) is None

assert X.pick(answer(phone=0.4, ding=0.25, added=0.35), "signal") == ("phone", 0.65) and X.pick(answer(phone=0.3, ding=0.25, added=0.45), "signal") is None
assert X.pick(answer(added=0.99, ding=0.01), "signal") is X.pick(None, "signal") is None
assert X.pick(answer(water=0.6, music=0.4), "water") == ("water", 0.6) and X.pick(answer(water=0.6, music=0.4)) is X.pick(answer(fire=0.7), "water") is None

# 더하기: 원래 줄은 그대로, 번호는 차례대로, 비명과 울음은 알림, 물은 다른 효과음이 없을 때만
at = lambda a, b: {"startMs": a, "endMs": b}
cues = [line(30000, 31000, "웃음소리") | {"id": 1}]
X.add(cues, [(at(4000, 4300), "scream"), (at(28000, 29000) | {"last": 60000}, "water"), (at(60000, 60200), "phone")], Q.rule_of(None))
assert [(c["id"], c["text"], c["startMs"], c["endMs"], c.get("important")) for c in cues] == [(1, "비명", 4000, 5000, True), (2, "웃음소리", 30000, 31000, None), (3, "전화벨이나 초인종", 60000, 61000, None)], cues
kinds = []
X.add(kinds, [(at(4000, 4300) | {"family": "signal", "score": 0.3}, "doorbell"), (at(4100, 4900) | {"score": 0.2}, "door"), (at(60000, 90000) | {"family": "water", "rain": True}, "water")], Q.rule_of(None))
assert [(c["text"], c["startMs"], c["endMs"]) for c in kinds] == [("띵동", 4000, 5000), ("빗소리", 60000, 64000)], kinds  # 거의 같은 때의 두 이름은 더 크게 들은 것만
game = []
X.add(game, [(at(0, 900), "boom"), (at(5000, 6000), "scream")], Q.rule_of("게임"))
assert [(c["text"], c.get("important")) for c in game] == [("비명", None)]
dog = []
X.add(dog, [(at(4000, 4800), "dog")], Q.rule_of(None))
assert dog[0]["heard"] == [[4000, 4800]]

# 답을 못 받거나 화면을 못 읽어도 나머지는 받고, 시간이 지나면 더 묻지 않는다
keep = Q.send, Q.note
Q.note = lambda *_: None
Q.send = lambda q, *_: {"error": "HTTP 503"} if q == 1 else {"reply": {"answers": q}}


def broken():
    raise OSError


got, errors = X.ask_all([lambda: 0, lambda: 1, broken, lambda: 3], "k", time.perf_counter() + 9)
assert got == [0, None, None, 3] and sorted(errors) == ["HTTP 503", "화면을 읽지 못함: OSError"], (got, errors)
assert X.ask_all([lambda: 0], "k", time.perf_counter() - 1) == ([None], ["시간이 다 되어 묻지 않음"])
Q.send, Q.note = keep

with tempfile.TemporaryDirectory() as d:  # 후보 파일이 없거나 물을 것이 없으면 자막 파일을 건드리지 않고, 후보 파일은 지운다
    out, before = Path(d, "a.json"), '{"cues": []}'
    out.write_text(before, encoding="utf-8")
    run = lambda: subprocess.run([sys.executable, "-X", "utf8", "-B", Path(__file__).with_name("maybe_sfx.py"), Path(d, "a.mp4"), out], capture_output=True, encoding="utf-8", env=os.environ)  # noqa: E731
    r = run()
    assert r.returncode == 0 and "후보가 없음" in r.stdout and out.read_text(encoding="utf-8") == before, r
    X.side(out).write_text(json.dumps([]), encoding="utf-8")
    r = run()
    assert r.returncode == 0 and out.read_text(encoding="utf-8") == before and not X.side(out).exists(), r
print("통과")
