"""구글에 보내지 않고 끓는 소리의 후보와 줄을 시험한다. python test_boil_sfx.py"""

import boil_sfx as B
import quick_sfx as Q

cook = [None, 0.1, 0.4, 0.7, 0.4] + [0.0] * 6 + [0.3] + [0.0] * 7 + [0.9]
rows = B.doubts(cook)
assert [(r["startMs"], r["last"], r["at"], r["score"]) for r in rows[1:]] == [(5362, 6337, 5849, 0.3), (9262, 10237, 9749, 0.9)], rows
assert (rows[0]["startMs"], rows[0]["at"], rows[0]["score"]) == (975, 1949, 0.7), rows  # 가장 크게 들린 때의 화면을 묻는다
assert len(B.doubts([0.5, None, None, None, None, None, 0.5])) == 1 and len(B.doubts([0.5] + [0.0] * 6 + [0.5])) == 2  # 3초 안은 한 자리
assert B.doubts([None, 0.29]) == [] and B.doubts([0.5] * 100)[0]["endMs"] == B.X.LONG
cues = [{"id": 1, "startMs": 0, "endMs": 900, "text": "말", "cueType": "dialogue"}]
B.X.add(cues, [(rows[0], "water")], Q.rule_of(None))
assert [(c["id"], c["text"]) for c in cues] == [(1, "말"), (2, "물소리")] and cues[1]["endMs"] - cues[1]["startMs"] <= 4000, cues
print("통과")
