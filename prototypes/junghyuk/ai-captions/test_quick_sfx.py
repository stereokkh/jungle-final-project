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


def want(kind, a, b, none, at, **k):
    return {"kind": kind, "p": 0.5, "yes": 0.7, "startMs": a, "endMs": b, "from": max(0, a - 1000), "to": b + 1000, "names": names(none, **k), "when": at}


loudly = {g: [0.4] * 40 for g in groups}
# 예 0.7 + 이름 0.9 + 얌넷 0.4의 절반 = 1.8이라 낸다. 가장 높은 이름의 글을 쓴다
rows = Q.decide([[want("door", 5000, 8000, 0.1, {"0.5": 0.1, "1.5": 0.9}, o1=0.9)]], loudly)
assert [(r["startMs"], r["endMs"], r["text"], r["group"], r["sure"]) for r in rows] == [(5500, 8000, "문 닫히는 소리", "door", 1.8)], rows
assert Q.decide([[want("door", 5000, 8000, 0.4, {"1.5": 1}, o1=0.6)]], loudly) == []  # 0.7 + 0.6 + 0.2 = 1.5
assert Q.decide([[want("door", 5000, 8000, 0.0, {"1.5": 1}, o1=1)]], {"door": [0.001] * 40}) == []  # 얌넷이 전혀 듣지 못했다
assert len(Q.decide([[want("door", 5000, 8000, 0.0, {"1.5": 1}, o1=1)]], {})) == 1  # 얌넷이 멈췄으면 거르지 않는다
# 앞 칸에서 난 소리(0초)보다 이 칸 안의 시각을 고르고, 짧아도 1초는 떠 있다
rows = Q.decide([[want("door", 5000, 6500, 0.0, {"0.0": 0.6, "2.0": 0.4}, o0=1)]], loudly)
assert (rows[0]["startMs"], rows[0]["endMs"]) == (6000, 7000), rows
# 같은 순간의 둘은 더 센 하나만, 이어진 칸의 같은 소리는 하나로 잇는다. 3단계 답이 없는 후보는 건너뛴다
a, b, c = want("door", 5000, 8000, 0.1, {"1.5": 1}, o0=0.9), want("bang", 5000, 8000, 0.0, {"1.5": 1}, o0=1), want("bang", 8000, 9000, 0.0, {"0.5": 1}, o0=1)
rows = Q.decide([[a, b, {"kind": "rub"}], [c]], loudly)
assert [(r["group"], r["startMs"], r["endMs"]) for r in rows] == [("bang", 5500, 9000)], rows

with tempfile.TemporaryDirectory() as folder:
    Q.OUT = Path(folder, "quick")
    pcm = Path(folder, "s.pcm")
    pcm.write_bytes(array("h", ((3000 if i // 800 % 45 else 1) * (-1) ** i for i in range(16000 * 20))).tobytes())
    # 보내는 소리는 자른 만큼만 담는다. MP3는 앞뒤에 0.2초보다 짧은 빈 소리가 붙는다
    with av.open(io.BytesIO(base64.b64decode(Q._clip(pcm, 1000, 3500)["data"]))) as f:
        assert 2.5 <= sum(x.samples for x in f.decode(audio=0)) / Q.G.SR < 2.7
    Q.N.listen = lambda _: {g: [0.4] * 60 for g in groups}
    out = Q.make(pcm, KEY)
    third = out["slots"][2]
    assert [(r["text"], r["startMs"]) for r in out["rows"]] == [("문 닫히는 소리", third[0] + 500)] and not out["errors"], out["rows"]
    assert len(out["stage"]) == len(out["slots"]) and out["asked"] == len(seen) and len(out["stages"]) == 2
    kinds = [(b["model"], len(b["questions"])) for b in seen]
    assert (Q.WIDE, 16) in kinds and out["tokens"] == {m: 100 * sum(k == m for k, _ in kinds) for m in (Q.WIDE, Q.SHARP)}
    assert {w["kind"]: w["yes"] for w in out["wants"]} == {"door": 0.9, "laugh": 0.1}  # 웃음은 2단계에서 아니오라 자막이 되지 않는다
    ledger = (Q.OUT / "sent.txt").read_text(encoding="utf-8")
    assert sum(int(x.split()[-1]) for x in ledger.splitlines()) == len(seen) and 60 < Q.rest() <= 70

    # 얌넷이 멈춰도 자막을 만들고 이유를 남긴다
    keep, Q.N.listen = Q.N.listen, lambda _: None
    out = Q.make(pcm, KEY)
    assert [r["text"] for r in out["rows"]] == ["문 닫히는 소리"] and out["errors"] == ["얌넷이 멈춤"], out["errors"]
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
server.shutdown()
print("모두 통과")
