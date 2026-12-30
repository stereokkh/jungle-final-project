"""quick_sfx.py를 가짜 서버로 시험한다. 구글에는 아무것도 보내지 않는다.

python test_quick_sfx.py
"""

import base64
import io
import json
import sys
import tempfile
import threading
import time
from array import array
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
import av  # noqa: E402
import quick_sfx as Q  # noqa: E402

KEY = "test-key-123"
seen, plan = [], []


class Fake(BaseHTTPRequestHandler):
    """plan에 적힌 대로 답한다. 비면 answer()로 답한다. None이면 답 없이 끊고, 429.5는 1초에 많이 보내서 거절한 것이다."""

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append(body)
        code = plan.pop(0) if plan else 200
        if code is None:
            self.close_connection = True
            return
        self.send_response(int(code))
        self.end_headers()
        self.wfile.write(json.dumps(answer(body) if code == 200 else {"error": KEY + (" query-per-second" if code == 429.5 else "")}).encode())

    def log_message(self, *_):
        pass


def answer(body):
    """1단계는 문과 웃음이 셋째 칸에서 났다고, 2단계는 문만 맞다고, 3단계는 문이 닫혔고 1.5초에 시작했다고 답한다."""
    out = {}
    for name, q in body["questions"].items():
        if q["type"] == "noul":
            out[name] = {"type": "noul", "noul": 0.9 if name.startswith("door") else 0.1}
            continue
        keys = list(q["criteria"])
        if name in ("door", "laugh"):
            best = "c3" if "c3" in keys else "none"
        elif name.startswith("door") and "o1" in keys:
            best = "o1"
        elif name.startswith("door"):
            best = "1.5"
        else:
            best = "none" if "none" in keys else keys[0]
        out[name] = {"type": "choice", "choice": best, "probabilities": {k: float(k == best) for k in keys}}
    return {"answers": out, "usage": {"total_input_tokens": 100}}


class Line(Q.http.client.HTTPConnection):
    def __init__(self, _, timeout, context):
        super().__init__("127.0.0.1", server.server_port, timeout=timeout)


server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=server.serve_forever, daemon=True).start()
Q.http.client.HTTPSConnection = Line

# 이름: 자막 글의 묶음은 모두 팀 이름표에 있다
groups = [g for _, names in Q.NAMES.values() for _, _, g in names]
assert set(groups) <= set(Q.N.L.GROUPS)

# 자르기: 칸은 1.5~4초이고 이어지며, 소리가 없는 칸은 빠진다
loud = [1e6 if i % 50 else 1.0 for i in range(400)] + [0.0] * 200
slots = Q.cut(loud)
assert slots[0][0] == 0 and all(1500 <= b - a <= 4000 for a, b in slots) and slots[-1][1] <= 21500, slots
assert Q.cut([0.0] * 100) == []

# 고르기: 1단계 확률에 얌넷의 0.3배를 더해 순위를 매긴다. 낮은 후보와 실패한 칸(빈 답)은 빠지고, 같은 칸의 후보는 묶인다
two = [(0, 2000), (2000, 4000)]
got = Q.pick(two, [{"door": 0.8, "laugh": 0.9, "cry": 0.1}, {}], {}, 9)
assert [[(w["kind"], w["p"]) for w in p] for p in got] == [[("laugh", 0.9), ("door", 0.8)]], got
got = Q.pick(two, [{"door": 0.5}, {"laugh": 0.4}], {"laugh": [0.0] * 5 + [0.5] * 5}, 1)
assert [(w["kind"], round(w["p"], 2), w["from"], w["to"]) for p in got for w in p] == [("laugh", 0.55, 1000, 5000)], got
assert Q.pick(two, [{"door": 1}, {}], {}, 0) == []

names = lambda none, **k: {f"o{i}": 0.0 for i in range(6)} | k | {"none": none}  # noqa: E731


def want(kind, a, b, none, at, yes=0.7, **k):
    return {"kind": kind, "p": 0.5, "yes": yes, "startMs": a, "endMs": b, "from": max(0, a - 1000), "to": b + 1000, "names": names(none, **k), "when": at}


loudly = {g: [0.4] * 40 for g in groups}
# 예 0.7 + 이름 0.9 + 얌넷 0.4의 절반 = 1.8이라 낸다. 가장 높은 이름의 글을 쓴다
rows = Q.decide([[want("door", 5000, 8000, 0.1, {"0.5": 0.1, "1.5": 0.9}, o1=0.9)]], loudly)
assert [(r["startMs"], r["endMs"], r["text"], r["group"], r["sure"]) for r in rows] == [(5500, 8000, "문 닫히는 소리", "door", 1.8)], rows
assert Q.decide([[want("door", 5000, 8000, 0.4, {"1.5": 1}, o1=0.6)]], loudly) == []  # 0.7 + 0.6 + 0.2 = 1.5
assert Q.decide([[want("door", 5000, 8000, 0.0, {"1.5": 1}, o1=1)]], {"door": [0.001] * 40}) == []  # 얌넷이 전혀 듣지 못했다
assert [len(Q.decide([[want("door", 5000, 8000, 0.0, {"1.5": 1}, o1=1)]], {"door": [x] * 40})) for x in (0.004, 0.007)] == [0, 1]  # 0.005가 경계다. 라이브의 0.01과 다르다
assert len(Q.decide([[want("door", 5000, 8000, 0.0, {"1.5": 1}, o1=1)]], {})) == 1  # 얌넷이 멈췄으면 거르지 않는다
# 박수와 환호는 1.4부터 낸다. 다른 소리는 그대로 1.6이다
for kind, yes, count in (("crowd", 0.25, 1), ("crowd", 0.15, 0), ("door", 0.25, 0)):
    assert len(Q.decide([[want(kind, 5000, 8000, 0.0, {"1.5": 1}, yes=yes, o0=1)]], loudly)) == count, (kind, yes)
# 앞 칸에서 난 소리(0초)보다 이 칸 안의 시각을 고르고, 짧아도 1초는 떠 있다
rows = Q.decide([[want("door", 5000, 6500, 0.0, {"0.0": 0.6, "2.0": 0.4}, o0=1)]], loudly)
assert (rows[0]["startMs"], rows[0]["endMs"]) == (6000, 7000), rows
# 같은 순간의 둘은 더 센 하나만, 이어진 칸의 같은 소리는 하나로 잇는다. 3단계 답이 없는 후보는 건너뛴다
a, b, c = want("door", 5000, 8000, 0.1, {"1.5": 1}, o0=0.9), want("bang", 5000, 8000, 0.0, {"1.5": 1}, o0=1), want("bang", 8000, 9000, 0.0, {"0.5": 1}, o0=1)
# 구글이 고른 시작이 얌넷이 처음 크게 들은 때보다 1초 넘게 늦으면 얌넷의 때를 쓴다. 1초 안이면 구글을 따른다
early = {"door": [0, 0, 0, 0, 0.8, 0.8] + [0] * 34}  # 4번 창, 1950ms에서 처음 크게 들었다
assert [Q.decide([[want("door", 2000, 5000, 0.0, {t: 0.6}, o0=1, yes=1)]], early)[0]["startMs"] - 1950 - Q.RISE for t in ("2.5", "1.0")] == [0, Q.decide([[want("door", 2000, 5000, 0.0, {"1.0": 0.6}, o0=1, yes=1)]], {})[0]["startMs"] - 1950 - Q.RISE]
rows = Q.spread(Q.decide([[a, b, {"kind": "rub"}], [c]], loudly))
assert [(r["group"], r["startMs"], r["endMs"]) for r in rows] == [("bang", 5500, 9000)], rows

# 시작 시각: 구글의 확률이 0.2보다 낮으면 얌넷이 처음 크게 들은 창(6번째, 2925ms)에서 0.3초 뒤로 본다. 0.2 이상이거나 얌넷이 거의 못 들었으면 구글의 시각을 쓴다
bump = {"door": [0.01] * 6 + [0.6] * 3 + [0.01] * 20}
for p, yam, start in ((0.1, bump, 3225), (0.3, bump, 2500), (0.1, {"door": [0.02] * 29}, 2500)):
    assert [r["startMs"] for r in Q.decide([[want("door", 2000, 5000, 0.0, {"1.5": p}, o0=1, yes=1)]], yam)] == [start], (p, start)
# 자막으로 낼 수 있는 종류만 묻는다
assert set(Q.ASK) == {"scream", "laugh", "cry", "body", "crowd", "door", "bang", "signal"} and all(k in Q.ASK or not ({g for *_, g in n} & (Q.SHOW | Q.DOUBT)) for k, (_, n) in Q.NAMES.items())

# 내는 소리: "한숨"은 "숨소리"가 되고, 숨이 아닌 것(기침), 발소리, 편집으로 넣은 소리는 빠진다
heard = [("웃음소리", "laugh"), ("한숨", "body"), ("거친 숨소리", "body"), ("기침 소리", "body"), ("쿵 하고 울리는 효과음", "bang"), ("비명", "scream"), ("쿵 소리", "bang"), ("문 여는 소리", "door"), ("발소리", "steps")]
assert [r["text"] for r in Q.only([{"text": t, "group": g} for t, g in heard])] == ["웃음소리", "숨소리", "거친 숨소리", "비명", "쿵 소리", "문 여는 소리"]
assert "쿵 소리" not in [r["text"] for r in Q.only([{"text": t, "group": g} for t, g in heard], doubt=False)]
# 여는지 닫는지 0.5를 못 넘으면 "문소리"로만 적는다. 다른 소리의 이름은 확률이 낮아도 그대로다
name = lambda kind, **p: Q.picked({"kind": kind, "names": dict.fromkeys((f"o{i}" for i in range(9)), 0.0) | p})  # noqa: E731
assert name("door", o1=0.45, o0=0.2)[1:] == ("문소리", "door") and name("door", o1=0.5)[1] == "문 닫히는 소리" and name("door", o2=0.6)[1] == "문이 쾅 하는 소리"
assert name("body", o0=0.3)[1] == "숨소리" and not Q.important({"text": Q.DOOR, "group": "door"})
# 비명, 울음, 문이 쾅 하는 소리만 중요하다. 그냥 여닫거나 흔드는 문 소리는 아니다
doors = [("비명", "scream"), ("흐느끼는 소리", "cry"), ("아기 울음소리", "cry"), ("문이 쾅 하는 소리", "door"), ("문이 거칠게 덜컹 열리는 소리", "door"), ("문 닫히는 소리", "door"), ("잠긴 문을 거세게 흔드는 소리", "door"), ("웃음소리", "laugh"), ("쿵 소리", "bang")]
assert ["important" in r for r in Q.only([{"text": t, "group": g} for t, g in doors])] == [True] * 5 + [False] * 4

# 먹방: 먹는 소리가 들은 창의 8%보다 많이 나면 먹방이다. 듣지 않은 창(None)은 빼고 센다. 얌넷이 멈췄으면 먹방으로 보지 않는다
assert Q.meal({"eat": [0.5] * 9 + [0.0] * 91}) and not Q.meal({"eat": [0.5] * 8 + [0.0] * 92}) and Q.meal({"eat": [0.5] + [0.0] * 9 + [None] * 90})
assert not any(Q.meal(y) for y in ({}, {"eat": []}, {"eat": [None] * 5}, {"eat": [0.09] * 50}))

# 감탄: 웃음과 비명이 8할 넘게 겹치면 한 줄로 묶고 중요 표시를 뺀다. 조금만 겹친 비명과 웃음은 그대로 둔다
cue = lambda g, a, b, **k: {"group": g, "startMs": a, "endMs": b, "text": g, "kind": g, "sure": 1.7} | k  # noqa: E731
out = Q.exclaim([cue("door", 0, 1000), cue("laugh", 350850, 354650), cue("scream", 351800, 354650, important=True, sure=1.9)])
assert [(r["text"], r["startMs"], r["endMs"], r["sure"], "important" in r) for r in out] == [("door", 0, 1000, 1.7, False), ("감탄", 350850, 354650, 1.9, False)], out
apart = [cue("scream", 130700, 131700, important=True), cue("laugh", 131650, 132700)]
half = [cue("laugh", 131150, 132700), cue("scream", 130700, 131700, important=True)]
assert Q.exclaim(apart) == apart and Q.exclaim(half) == half and Q.exclaim([]) == []

# 음악: 말 없이 3초 이어지면 한 번 낸다. 잠깐 끊긴 것은 잇고, 10초 넘게 멎고 2분이 지나야 다시 낸다
quiet = lambda n: [0.0] * n  # noqa: E731
music = [*quiet(4), *[0.9] * 3, 0.1, *[0.9] * 20, *quiet(10), *[0.9] * 8, *quiet(25), *[0.9] * 8, *quiet(230), *[0.9] * 8]
tunes = lambda rows, talk=0.0, end=600_000: [(r["startMs"], r["endMs"]) for r in Q.with_tunes(rows, {"music": music, "speech": [talk] * len(music)}, 0, end) if r["group"] == "music"]  # noqa: E731
assert tunes([]) == [(1950, 6950), (round(309 * 487.5), round(309 * 487.5) + 5000)] and tunes([], 0.4) == [] and tunes([], end=1000) == [] == Q.with_tunes([], {}, 0, 9000)
assert tunes([cue("laugh", 4000, 5000)])[0] == (1950, 4000) and len(tunes([cue("laugh", 1000, 3000)])) == 1 == len(tunes([cue("laugh", 2500, 5000)]))  # 다른 소리와 겹치면 줄이거나 뺀다

short = lambda middle: [r["startMs"] for r in Q.with_tunes([], {"music": [0.9] * 10 + [0.0] * 300 + [0.9] * 10 + [0.0] * 300 + [0.9] * 10, "speech": [0.0] * 630}, 0, 400_000, middle)]  # noqa: E731
assert len(short(True)) == 3 and short(False) == [short(True)[0], short(True)[2]]  # 중간의 음악은 빼고 처음과 끝만 남긴다

run = lambda n, at: [0.9 if at <= i else 0.0 for i in range(n)]  # noqa: E731
assert not [r for r in Q.with_tunes([], {"music": run(800, 300), "speech": [0.0] * 800}, 0, 400_000, False)]  # 중간부터 끝까지 깔린 음악은 끝 경계에서 새로 시작한 것이 아니다

# 종류가 같아도 내지 않는 소리에 내는 소리를 잇지 않는다: 웅성거림 바로 뒤의 박수
crowd = lambda a, top: {"startMs": a, "endMs": a + 2000, "from": a, "kind": "crowd", "yes": 0.9, "p": 0.5, "when": {"0.0": 1.0}, "names": {f"o{i}": 0.9 if i == top else 0.0 for i in range(3)} | {Q.NONE: 0.1}}  # noqa: E731
assert [r["text"] for r in Q.only(Q.decide([[crowd(0, 2)], [crowd(2000, 0)]], {}))] == ["박수 소리"]

# 한도 장부: 새해가 되어도 지난 12월 때문에 기다리지 않는다
real_out, real_time = Q.OUT, Q.datetime
with tempfile.TemporaryDirectory() as folder:
    Q.OUT = Path(folder)
    for now, line, low, high in (("2027-01-04 10:00:00", "12-25 18:00:00 m 5", 0, 0), ("2027-01-01 00:00:10", "2026-12-31 23:59:50 m 5", 50, 50), ("2026-12-25 18:00:00", "2027-01-04 10:00:00 m 5", 70, 70)):
        (Q.OUT / "sent.txt").write_text(line + "\n", encoding="utf-8")
        Q.datetime = type("Clock", (real_time,), {"now": classmethod(lambda cls, tz=None, now=now: real_time.strptime(now, "%Y-%m-%d %H:%M:%S"))})
        assert low <= Q.rest() <= high, (now, Q.rest())
Q.OUT, Q.datetime = real_out, real_time

# 분류마다 다른 규칙: 팀이 정한 이름만 쓰고, 모르는 분류는 기본 규칙이다
assert set(Q.RULES) <= {"드라마", "다큐", "뉴스", "교육", "예능", "스포츠", "연예", "기타", "요리", "게임", "음악", "여행", "연예·일상", "나레이션"}
assert Q.rule_of(None) == Q.rule_of("드라마") == Q.rule_of("없는 분류") == Q.Rule() and Q.rule_of("음악").middle and Q.rule_of("게임").twice and not Q.rule_of("요리").sounds

# 알림 카드: 게임의 비명만 카드가 빠지고 자막은 남는다
loud = Q.only([cue("scream", 0, 1000), cue("cry", 2000, 3000)])
marks = lambda kind: [(r["group"], r.get("important", False)) for r in Q.cards(loud, Q.rule_of(kind))]  # noqa: E731
assert marks("게임") == [("scream", False), ("cry", True)] and marks("드라마") == marks(None) == [("scream", True), ("cry", True)]

# 이어진 두 칸: 둘 다 뚜렷해야 하고, 떨어져 있거나 다른 소리면 아니다
part = lambda a, yes, top=0, kind="laugh": {"startMs": a, "endMs": a + 2000, "from": a, "kind": kind, "yes": yes, "p": 0.2, "when": {"0.0": 1.0}, "names": {f"o{i}": 0.3 if i == top else 0.0 for i in range(len(Q.NAMES[kind][1]))} | {Q.NONE: 0.7}}  # noqa: E731
assert [(r["startMs"], r["endMs"]) for r in Q.decide([[part(0, 0.8)], [part(2000, 0.9)]], {}, True)] == [(0, 4000)] and Q.decide([[part(0, 0.8)], [part(2000, 0.9)]], {}) == []
assert not any(Q.decide(p, {}, True) for p in ([[part(0, 0.8)], [part(2000, 0.6)]], [[part(0, 0.8)], [part(4000, 0.9)]], [[part(0, 0.8, 0, "crowd")], [part(2000, 0.9, 2, "crowd")]]))

# 마지막 정하기: 올린 영상과 라이브가 같이 쓴다. 얌넷이 확신한 휘파람은 구글이 못 들어도 낸다
yam = {"whistle": [0.0] * 4 + [0.95, 0.98] + [0.0] * 40 + [0.89] + [None] * 4}
[w] = Q.settle([], yam, [(0, 9000)])
assert (w["text"], w["startMs"], w["endMs"]) == ("휘파람 소리", 2250, round(5 * 487.5 + 300) + 1000), w
assert Q.settle([], yam, [(9000, 20000)]) == [] and Q.settle([], yam, [(9000, 20000)], 9000)[0]["startMs"] == 11250  # 나눠 만들 때 다른 부분의 휘파람은 넣지 않는다
assert Q.settle([], yam, [(0, 9000)], 0, [(0, 9000, "호루라기 소리")])[0]["text"] == "호루라기 소리"
assert Q.settle([], yam, [(0, 9000)], 0, [(0, 9000, "")]) == []  # 구글이 뚜렷이 아니라고 했다
assert len(Q.settle([], yam, [(0, 9000)], 0, [(0, 2500, ""), (2500, 9000, "휘파람 소리")])) == 1  # 칸 경계에 걸렸다. 한 칸이라도 들었으면 둔다
heard = {"kind": "signal", "startMs": 0, "endMs": 2000}
assert [t for *_, t in Q.signals([heard | {"yes": 0.1, "names": {f"o{i}": 0.1 for i in range(9)}}, heard | {"yes": 0.3}, heard | {"kind": "door", "yes": 0.1}, heard])] == ["", "휘파람 소리"]
# 우는 소리와 같은 때의 웃음은 얌넷이 울음 쪽일 때만 뺀다
both = [cue("cry", 1000, 4000), cue("laugh", 2000, 4000)]
assert [r["group"] for r in Q.settle(both, {"cry": [0.4] * 9, "laugh": [0.03] * 9}, [(0, 9000)])] == ["cry"]
assert len(Q.settle(both, {"cry": [0.03] * 9, "laugh": [0.4] * 9}, [(0, 9000)])) == 2
assert [r["group"] for r in Q.settle([cue("cry", 1000, 2000), cue("laugh", 4000, 6000)], {"cry": [0.4] * 20}, [(0, 9000)])] == ["cry"]  # 흐느낌이 끊긴 사이의 웃음도 뺀다
assert len(Q.settle([cue("cry", 1000, 2000), cue("laugh", 4000, 6000)], {"cry": [0.03] * 20, "laugh": [0.4] * 20}, [(0, 9000)])) == 2  # 얌넷이 웃음으로 들었으면 둔다
assert len(Q.settle([cue("cry", 1000, 2000), cue("laugh", 5500, 7000)], {"cry": [0.4] * 20}, [(0, 9000)])) == 2  # 멀리 떨어진 웃음은 둔다
assert [r["group"] for r in Q.settle([r | {"startMs": r["startMs"] + 90000, "endMs": r["endMs"] + 90000} for r in both], {"cry": [0.4] * 9}, [(90000, 99000)], 90000)] == ["cry"]
# 짧게 다시 묻기: 얌넷이 희미하게 들은 순간만, 창 두 개까지, 이미 낸 줄과 겹치지 않게
faint = {"clap": [0] * 4 + [0.06, 0.2, 0.3] + [0] * 5 + [0.5] + [0] * 3, "laugh": [None, 0.04] + [0] * 14, "whistle": [0.9] * 16}
got = Q.moments(faint, [(0, 9000)], [])
assert [(w["kind"], w["startMs"], w["endMs"], w["heard"]) for p in got for w in p] == [("crowd", 1950, 3412, 0.2), ("crowd", 2925, 3900, 0.3), ("crowd", 5850, 6825, 0.5)], got
assert len(Q.moments(faint, [(0, 9000)], [cue("laugh", 1000, 3000)])) == 1 and Q.moments(faint, [(20000, 30000)], []) == [] == Q.moments({}, [(0, 9000)], [])
opened = {"o0": 0.2, "o1": 0.1, "o2": 0.6} | {Q.NONE: 0.1}
short = [[w | {"yes": 0.8, "names": opened} for w in p] for p in got]
assert [(r["text"], r["startMs"], r["endMs"]) for r in Q.brief(short)] == [("박수 소리", 2250, 4225), ("박수 소리", 6150, 7150)]  # 이어진 두 순간은 한 줄. 웅성거림이 더 높아도 얌넷이 들은 박수로 적는다
assert Q.brief([[w | {"yes": 0.5} for w in p] for p in short]) == [] == Q.brief(got) and Q.brief([]) == []
assert Q.whistle_name({f"o{i}": 0.12 if i == 5 else 0.11 for i in range(9)}) == "휘파람 소리"  # 거의 같으면 휘파람이다
assert len(Q.settle([cue("whistle", 2000, 4000)], yam, [(0, 9000)])) == 1  # 구글도 들었으면 한 줄이다
assert [r["text"] for r in Q.settle([cue("laugh", 0, 2000, sure=1.9), cue("scream", 0, 2000), cue("door", 300, 2000)], {}, [(0, 2000)])] == ["감탄"]  # 묶고, 한 순간에는 하나

# 1단계에서 아깝게 떨어진 웃음은 따로 되묻고, 같은 칸의 울음도 함께 묻는다. 지금 후보와 너무 낮은 것은 빠진다
spots = [(0, 2000), (2000, 4000), (4000, 6000)]
less = Q.faint(spots, [{"laugh": 0.1, "door": 0.1}, {"laugh": 0.5, "scream": 0.07}, {"laugh": 0.05}], {}, [{"kind": "cry", "startMs": 2000}], 9)
assert [(w["kind"], w["startMs"]) for p in less for w in p] == [("laugh", 0), ("cry", 0), ("scream", 2000)] and Q.faint(spots, [{"laugh": 0.1}] * 3, {}, [], -5) == []
sob = {"kind": "cry", "startMs": 2000, "yes": 0.8}
smile = want("laugh", 2000, 4000, 0.1, {"1.0": 0.9}, o0=0.9, yes=0.9)
assert [r["text"] for r in Q.late([], [smile], [], loudly)] == ["웃음소리"] and Q.late([], [smile], [sob], loudly) == [] == Q.late([], [smile, sob], [], loudly)  # 울음도 난다고 하면 우는 소리다
assert Q.late([cue("cry", 3000, 5000)], [smile], [], loudly) == [] == Q.late([cue("laugh", 3000, 5000)], [smile], [], loudly)  # 이미 낸 울음이나 웃음과 겹친다

with tempfile.TemporaryDirectory() as folder:
    Q.OUT = Path(folder, "quick")
    pcm = Path(folder, "s.pcm")
    pcm.write_bytes(array("h", ((3000 if i // 800 % 45 else 1) * (-1) ** i for i in range(16000 * 20))).tobytes())
    # 보내는 소리는 자른 만큼만 담는다. MP3는 앞뒤에 0.2초보다 짧은 빈 소리가 붙는다
    with av.open(io.BytesIO(base64.b64decode(Q._clip(pcm, 1000, 3500)["data"]))) as f:
        assert 2.5 <= sum(x.samples for x in f.decode(audio=0)) / Q.G.SR < 2.7
    Q.N.listen = lambda _: {g: [0.04] * 60 for g in groups}  # FAINT보다 작아 짧게 다시 묻지 않는다
    out = Q.make(pcm, KEY)
    third = out["slots"][2]
    found = lambda: Q.decide(out["places"], out["yam"])  # noqa: E731  거르기 전의 줄
    assert [(r["text"], r["startMs"]) for r in found()] == [("문 닫히는 소리", third[0] + 500)] and out["rows"] == found() and not out["errors"], out["rows"]
    assert len(out["stage"]) == len(out["slots"]) and out["asked"] == len(seen) and len(out["stages"]) == 2
    kinds = [(b["model"], len(b["questions"])) for b in seen]
    before = len(seen)
    before_food = len(seen)
    assert Q.make(pcm, KEY, category="요리")["rows"] == [] and len(seen) == before_food  # 요리는 아무것도 묻지 않는다
    eats = Q.make(pcm, KEY, yam={g: [0.4] * 60 for g in [*groups, "eat"]} | {"whistle": [0.95] * 60})  # 먹방은 1단계만 묻고 자막을 내지 않는다
    assert eats["rows"] == [] and not eats["errors"] and {b["model"] for b in seen[before:]} == {Q.WIDE}
    assert (Q.WIDE, len(Q.ASK)) in kinds and out["tokens"] == {m: 100 * sum(k == m for k, _ in kinds) for m in (Q.WIDE, Q.SHARP)}
    assert {w["kind"]: w["yes"] for w in out["wants"]} == {"door": 0.9, "laugh": 0.1}  # 웃음은 2단계에서 아니오라 자막이 되지 않는다
    ledger = (Q.OUT / "sent.txt").read_text(encoding="utf-8")
    assert sum(int(x.split()[-1]) for x in ledger.splitlines()) == len(seen) and 60 < Q.rest() <= 70
    # 짧게 다시 묻기를 켜면 놓친 소리가 더해지고, 그 요청이 실패해도 errors에 남지 않는다
    keep = Q.N.listen, Q.BRIEF_ON
    Q.N.listen, Q.BRIEF_ON = (lambda _: {g: [0.04] * 60 for g in groups} | {"clap": [0] * 30 + [0.9] + [0] * 29}), True
    assert len(Q.make(pcm, KEY)["short"]) == 1
    Q.N.listen, Q.BRIEF_ON = keep
    assert Q.make(pcm, KEY)["short"] == []

    # 따로 되묻기를 켜도 지금 자막은 그대로다. 쓴 토큰은 함께 센다
    Q.LOW_ON, floor, Q.LOW = True, Q.LOW, 0.0
    more = Q.make(pcm, KEY)
    assert more["rows"] == out["rows"] and not more["errors"] and set(more["tokens"]) == {Q.WIDE, Q.SHARP} and more["tokens"][Q.SHARP] >= out["tokens"][Q.SHARP]
    Q.LOW_ON, Q.LOW = False, floor
    # 견주는 질문을 켜면, 두 모델이 모두 웃음이라고 한 되살린 줄만 더한다. 한 모델이 울음이라고 하거나 답하지 않으면 내지 않는다
    giggle = {"kind": "laugh", "startMs": 9000, "endMs": 11000, "from": 8000, "to": 12000, "yes": 0.9, "names": {"o0": 0.9, Q.NONE: 0.1}, "when": {"1.0": 1.0}}
    none_yam = {g: [0.0] * 60 for g in groups}
    assert Q.only(Q.decide([[giggle]], none_yam)) == [] and [r["text"] for r in Q.revived([], [[giggle]], [], none_yam)] == ["웃음소리"]
    assert Q.revived([{"group": "cry", "startMs": 9000, "endMs": 11000}], [[giggle]], [], none_yam) == []  # 이미 낸 울음과 겹치면 되살리지 않는다
    send0, revived0 = Q.send, Q.revived
    Q.revived = lambda *_: [{"startMs": 9000, "endMs": 11000, "cueType": "sfx", "group": "laugh", "text": "웃음소리", "kind": "laugh", "sure": 1.8, "show": True}]
    for p2, p1, hits in ((0.7, 0.6, 1), (0.7, 0.4, 0), (0.7, None, 0)):
        votes = {Q.SHARP: p2, Q.WIDE: p1}

        def voter(body, *rest, votes=votes):
            if "v1" not in body["questions"]:
                return send0(body, *rest)
            p = votes[body["model"]]
            return {"error": "HTTP 503", "again": 0} if p is None else {"reply": {"answers": {"v1": {"probabilities": {"laugh": p, "cry": 1 - p}}}, "usage": {"total_input_tokens": 100}}, "again": 0}

        Q.VOICE_ON, Q.send = True, voter
        made = Q.make(pcm, KEY)
        assert sum(r["group"] == "laugh" for r in made["rows"]) == hits and not made["errors"] and set(made["tokens"]) == {Q.WIDE, Q.SHARP}, (p2, p1, made["rows"], made["errors"], made["tokens"])
    Q.VOICE_ON, Q.send, Q.revived = False, send0, revived0
    # 웃음 줄만 견줘서 울음이 더 크면 울음으로 바꾼다. 답이 없거나 같으면 그대로다. 다른 소리는 묻지 않는다
    lines = [{"startMs": 0, "endMs": 900, "group": "door", "kind": "door", "text": "노크"}, *({"startMs": t, "endMs": t + 900, "group": "laugh", "kind": "laugh", "text": "웃음소리"} for t in (2000, 5000, 8000, 11000))]
    told = Q.tell(lines, [{"laugh": 0.08, "cry": 0.82}, {"laugh": 0.6, "cry": 0.1}, {}, {"laugh": 0.3, "cry": 0.3}])
    assert [r["text"] for r in told] == ["노크", "흐느끼는 소리", "웃음소리", "웃음소리", "웃음소리"] and told[1]["important"] and told[1]["group"] == told[1]["kind"] == "cry"
    decide0 = Q.decide
    Q.decide = lambda *_: [{"startMs": 9000, "endMs": 11000, "cueType": "sfx", "group": "laugh", "text": "웃음소리", "kind": "laugh", "sure": 1.8, "show": True}]
    for sob, name in ((0.8, "흐느끼는 소리"), (0.1, "웃음소리"), (None, "웃음소리")):

        def teller(body, *rest, sob=sob):
            if "v1" not in body["questions"]:
                return send0(body, *rest)
            assert body["model"] == Q.WIDE
            return {"error": "HTTP 429", "again": 0} if sob is None else {"reply": {"answers": {"v1": {"probabilities": {"laugh": 0.2, "cry": sob}}}, "usage": {"total_input_tokens": 100}}, "again": 0}

        Q.TELL_ON, Q.send = True, teller
        made = Q.make(pcm, KEY)
        assert [r["text"] for r in made["rows"]] == [name] and not made["errors"] and set(made["tokens"]) == {Q.WIDE, Q.SHARP}, (sob, made["rows"], made["errors"])
    Q.TELL_ON, Q.send, Q.decide = False, send0, decide0
    # 얌넷이 멈춰도 자막을 만들고 이유를 남긴다
    keep, Q.N.listen = Q.N.listen, lambda _: None
    out = Q.make(pcm, KEY)
    assert [r["text"] for r in found()] == ["문 닫히는 소리"] and out["errors"] == ["얌넷이 멈춤"], out["errors"]
    Q.N.listen = keep

    # 1단계가 모두 실패해도 멈추지 않고 이유를 남긴다. 키는 이유에 나오지 않는다. 한도(429)는 다시 보내지 않는다
    seen.clear()
    plan[:] = [429] * 6
    out = Q.make(pcm, KEY)
    assert out["rows"] == [] and len(out["errors"]) == len(seen) > 1 and all("429" in e and KEY not in e for e in out["errors"]), out["errors"]

    # 거절된 요청도 토큰을 쓴 것으로 센다. 그래야 3단계에서 1분 한도를 넘지 않는다
    seen.clear()
    plan[:] = [429.5]
    out = Q.make(pcm, KEY)
    assert sum(out["tokens"].values()) == 100 * len(seen) == 100 * (out["asked"] + 1) and not out["errors"], out["tokens"]

    # 끊기거나 서버가 붐비면 한 번만 다시 보낸다. 시간이 다 되면 보내지 않는다
    # 비슷한 요청이 몰렸다는 거절은 쉬었다가 두 번까지 다시 보낸다
    body, soon = Q.first(pcm, slots[:2]), lambda: time.perf_counter() + 5
    for first in (None, 503, 429.5):
        seen.clear()
        plan[:] = [first]
        assert "reply" in Q.send(body, KEY, soon()) and len(seen) == 2
    for times, ok in ((2, True), (3, False)):
        seen.clear()
        plan[:] = [429.5] * times
        out = Q.send(body, KEY, soon())
        assert ("reply" in out) is ok and out["again"] == times and len(seen) == 3
    seen.clear()
    plan[:] = [None, None, 200]
    assert "error" in Q.send(body, KEY, soon()) and len(seen) == 2
    seen.clear()
    assert "error" in Q.send(body, KEY, time.perf_counter()) and not seen
    # 쿵 소리는 장면에서 난 것이라고 0.8 넘게 답할 때만 낸다. 답이 없으면 뺀다. 문소리는 묻지 않는다
    door, bang = {"startMs": 1000, "endMs": 2000, "group": "door"}, {"startMs": 15000, "endMs": 19000, "group": "bang"}
    real_send, asked = Q.send, []
    for reply, want in (({"reply": {"answers": {"from": {"probabilities": {"real": 0.8}}}}}, [door, bang]), ({"reply": {"answers": {"from": {"probabilities": {"real": 0.79}}}}}, [door]), ({"error": "HTTP 503"}, [door])):
        Q.send = lambda body, key, until, reply=reply: asked.append(body) or reply
        assert Q.really(pcm, [door, bang], KEY, soon()) == (want, ["HTTP 503"] if "error" in reply else [])
    assert len(asked) == 3 and Q.really(pcm, [door], KEY, soon()) == ([door], []) and len(asked) == 3
    Q.send = real_send
server.shutdown()
print("모두 통과")
