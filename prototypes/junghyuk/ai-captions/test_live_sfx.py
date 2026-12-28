"""live_sfx.py를 가짜 답으로 시험한다. 구글에는 아무것도 보내지 않는다.

python test_live_sfx.py
"""

import json
import math
import socket
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
import live_sfx as V  # noqa: E402

G, N, Q = V.G, V.N, V.Q
assert len({w[0] for w in V.WHAT}) == len(V.WHAT) == sum(len(names) for _, names in Q.NAMES.values())


def answer(*sounds):
    """소리마다 나는지와 이름을 고를 확률. sounds는 (종류, 이름표에서 몇 번째, 난다, 이름 확률)이다"""
    out, chosen = {k: {"noul": 0.1} for k in Q.NAMES}, {w[0]: 0 for w in V.WHAT} | {f"{kind}{name}": p for kind, name, _, p in sounds}
    return out | {kind: {"noul": yes} for kind, _, yes, _ in sounds} | {"what": {"probabilities": chosen | {Q.NONE: 1 - sum(chosen.values())}}}


# 내는 소리: 더 확실한 쿵과 발소리가 있어도 웃음소리가 밀려나지 않고, "한숨"은 "숨소리"로, 기침은 내지 않는다. 라이브는 편집 소리인지 되물을 틈이 없어 쿵을 내지 않는다
loud = answer(("bang", 1, 0.95, 0.3), ("steps", 1, 0.9, 0.3), ("laugh", 0, 0.86, 0.2), ("body", 1, 0.85, 0.2))
apart = {"laugh": [0.9, 0.9, 0, 0], "body": [0, 0, 0, 0.9]}  # 시작이 0.6초 넘게 떨어져 있어야 둘 다 나온다
assert [r["text"] for r in V.judge(0, 2000, loud, apart)] == ["웃음소리", "숨소리"] and [r["text"] for r in V.judge(0, 2000, loud, {})] == ["웃음소리"] and V.judge(0, 2000, answer(("body", 2, 0.9, 0.9)), {}) == []
assert V.judge(0, 2000, answer(("bang", 2, 0.9, 0.9)), {}) == []  # 라이브는 어느 분류에서나 총소리를 내지 않는다
# 구글이 알람으로 골라도 얌넷이 사이렌을 확신하면 사이렌으로 낸다. 확신이 모자라면 알람이라 내지 않는다
bell = answer(("signal", 3, 0.8, 0.3))
assert Q.NAMES["signal"][1][3][1] == "알람 소리" and [r["text"] for r in V.judge(0, 2000, bell, {"siren": [0.8] * 4})] == ["사이렌 소리"] and V.judge(0, 2000, bell, {"siren": [0.6] * 4}) == []
# 우는 장면: 방금까지 울었고 지금도 우는 소리가 나면 비명을 흐느낌으로 적는다. 얌넷도 비명을 들었거나, 오래전에 울었거나, 울음이 안 들리면 그대로 둔다
wail, wept = answer(("scream", 0, 0.8, 0.4), ("cry", 0, 0.6, 0.0)), [{"group": "cry", "endMs": 5000}]
shriek = V.judge(8000, 10000, wail, {})
turn = lambda rows, yam={}, answers=wail: [(r["text"], r["group"], r.get("important")) for r in V.sobbing(shriek, rows, answers, yam, 8000, 10000)]  # noqa: E731
assert turn(wept) == [("흐느끼는 소리", "cry", True)] and shriek[0]["text"] == "비명"
assert turn([]) == turn([{"group": "cry", "endMs": -3000}]) == turn(wept, {"scream": [0.3] * 21}) == turn(wept, {}, answer(("cry", 0, 0.4, 0.0))) == [("비명", "scream", True)]
giggle = V.judge(8000, 10000, answer(("laugh", 0, 0.8, 0.4), ("cry", 0, 0.6, 0.0)), {})
assert V.sobbing(giggle, [], wail, {"cry": [0.4] * 21, "laugh": [0.1] * 21}, 8000, 10000) == [] and V.sobbing(giggle, [], wail, {"cry": [0.1] * 21, "laugh": [0.4] * 21}, 8000, 10000) == giggle
# "아기 울음소리"는 흐느낌보다 뚜렷하게 높을 때만 쓴다
assert [V.judge(0, 2000, answer(("cry", 0, 0.9, a), ("cry", 1, 0.9, b)), {})[0]["text"] for a, b in ((0.09, 0.11), (0.08, 0.2), (0.05, 0.2), (0.17, 0.45), (0.5, 0.4))] == ["흐느끼는 소리", "흐느끼는 소리", "아기 울음소리", "아기 울음소리", "흐느끼는 소리"]
only, Q.only = Q.only, lambda rows, doubt=True: rows  # 아래는 어느 소리에나 같은 규칙을 문소리로 시험한다. 그래서 위의 거르기를 끈다

# 자막 정하기: "없음"을 고를 확률이 더 높아도, 난다고 답한 소리는 낸다. 이름은 그 종류의 이름 가운데 확률이 가장 높은 것이다
door, seen = ("door", 1, 0.8, 0.3), {"door": [0, 0, 0, 0.1, 0.35, 0.6, 0.2, 0]}
[row] = V.judge(10000, 14000, answer(door), seen, 9000)
assert (row["text"], row["sure"], row["endMs"]) == ("문 닫히는 소리", 1.338, 14000)  # 0.8 + 0.3 + (0.35 + 0.6)/2/2
assert row["startMs"] == round(9000 + 5 * 487.5 + V.RISE)  # 앞 창과 평균 내면 0.05, 0.225, 0.475, 0.4다. 꼭대기의 절반을 처음 넘은 5번 창이 시작이다
assert V.smooth([0.2, None, 0.4, 0.8, 0.0]) == [0.1, None, 0.2, (0.4 + 0.8) / 2, 0.4]  # 듣지 않은 창(None)은 그대로 두고, 0점인 창은 앞 창과 평균 낸다
assert V.judge(10000, 14000, answer(door), {})[0]["startMs"] == 10000  # 얌넷이 모르는 묶음이면 토막의 시작을 쓴다
assert V.judge(10000, 14000, answer(("door", 1, 0.5, 0.3)), {}) == [] and V.judge(10000, 14000, answer(("door", 1, 0.5, 0.3)), seen, 9000)  # 얌넷이 들으면 더 확실하다
assert V.judge(10000, 14000, answer(door), {"door": [0.001] * 9}, 9000) == []  # 얌넷이 전혀 못 들었으면 내지 않는다
assert V.judge(10000, 14000, answer(door), {"door": [0.9, 0, 0, 0, 0.1, 0.35, 0.6, 0, 0] + [0] * 3 + [0.9]}, 8512.5)[0]["startMs"] == row["startMs"]  # 토막 밖의 점수는 보지 않는다. 바로 앞 창만 평균에 절반 섞인다
two = V.judge(10000, 14000, answer(("bang", 0, 0.9, 0.5), door, ("knock", 0, 0.85, 0.1)), seen | {"bang": [0] * 7 + [0.8], "knock": [0.02] * 7}, 9000)
assert [r["kind"] for r in two] == ["door", "bang"]  # 확실한 순서로 둘까지만 고르고, 난 순서대로 준다

# 휘파람은 얌넷이 확신하면 구글이 망설여도 내고, 이름은 휘파람 가운데서 고른다. 다른 종류는 얌넷 혼자 확신해도 내지 않는다
[lone] = V.judge(10000, 14000, answer(("signal", 0, 0.3, 0.2)), {"whistle": [0, 0, 0, 0.2, 0.95, 0.9]}, 9000)
assert V.judge(10000, 14000, answer(("signal", 0, 0.2, 0.2)), {"whistle": [0, 0, 0, 0.2, 0.95, 0.9]}, 9000) == []  # 구글이 뚜렷이 아니라고 하면 내지 않는다
assert lone["group"] == "whistle" and lone["endMs"] == 14000 and\
    V.judge(10000, 14000, answer(("signal", 5, 0.3, 0.4)), {"whistle": [0, 0, 0, 0.2, 0.95, 0.9]}, 9000)[0]["text"] == "호루라기 소리" and\
    V.judge(10000, 14000, answer(), {"whistle": [0.89] * 6, "clap": [1.0] * 6}, 9000) == []

# 이어진 같은 소리는 앞줄을 늘리고, 다른 소리는 붙어 있어도 새 줄이다
rows: list = []
assert V.add(rows, dict(row))["id"] == 1 and V.add(rows, row | {"startMs": 14200, "endMs": 18000}) is rows[0] and rows[0]["endMs"] == 18000
assert V.add(rows, row | {"kind": "knock", "startMs": 12000})["id"] == 2 and len(rows) == 2

# 자르기: 칸마다 값이 다른 소리에서, 정한 창만 들린다고 하면 그 창부터 LONG초를 낸다. 조각의 크기를 바꿔도 같다
data = b"".join(n.to_bytes(4, "little")[:3] + b"\1" for n in range(G.SR * 30 // 2))  # 30초


def cut(loud, size=V.BLOCK, sound=data):
    turn = iter(range(1000))
    hear = lambda pcm: (n := next(turn), pcm == sound[n * N.HOP * 2 : (n * N.HOP + N.WIN) * 2] or 1 / 0) and (None if n % 7 == 6 else {"door": 0.9 if n in loud else 0.0})  # noqa: E731
    return list(V.pieces((sound[i : i + size] for i in range(0, len(sound), size)), hear))


assert cut(()) == []  # 들리는 것이 없으면 한 번도 묻지 않는다
LOUD = (0, 5, 19, 20, 26, 57)
got = cut(LOUD)  # 창은 0.4875초마다 시작한다
long, first = round(V.LONG * 1000), [n * N.HOP // 16 for n in (0, 5, 19, 26, 57)]
assert [(a, b) for a, b, *_ in got] == [(a, min(a + long, 30_000)) for a in first], [g[:2] for g in got]  # 20번은 19번 토막 안에서 끝나 또 묻지 않는다
for (a, b, pcm, *_), n in zip(got, (0, 5, 19, 26, 57)):  # 앞에 EARLY만큼 지나간 소리를 붙인 원래 소리다. 방송의 처음이면 있는 만큼만 붙인다
    at = max(0, n * N.HOP - V.EARLY * 16)
    assert pcm == data[at * 2 : min(n * N.HOP + long * 16, len(data) // 2) * 2], (a, b)
assert all(max(x for _, x in V.scores(yam, "door", a - shift, b - shift)) == 0.9 for a, b, _, yam, shift in got) and cut(LOUD, 2000) == cut(LOUD, 99998) == got

seen = []
with tempfile.TemporaryDirectory() as folder:

    class Google(BaseHTTPRequestHandler):
        """요청마다 seen에 적고, 정해 둔 차례에는 거절하거나 모양이 다른 답을 준다"""

        protocol_version = "HTTP/1.1"

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((body["model"], self.client_address[1], len(body["questions"])))
            how = codes.get(len(seen))
            text = {"again": b"query-per-second", "limit": b"per minute"}.get(how) or json.dumps({"answers": {} if how == "odd" else answer(door)}).encode()
            self.send_response(429 if how in ("again", "limit") else 200)
            self.send_header("Content-Length", str(len(text)))
            self.end_headers()
            self.wfile.write(text)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Google)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    V.http.client.HTTPSConnection = lambda host, timeout, context: V.http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=timeout)
    G.DATA, G.read_key, V.yamnet.load = Path(folder), lambda: "abc", lambda: None
    V.yamnet.window = lambda model, pcm: {"door": 0.9 if pcm[3] else 0.0}
    noted, Q.OUT = [], Path(folder, "quick")
    assert V.TALK_ON  # 말소리 구간도 묻는 것이 기본이다. 아래는 소리가 들려서 묻는 토막만 세려고 끄고 본다
    V.TALK_ON = False
    Q.note = lambda model, times: noted.append((model, times))
    sound = data[: 32000 * 9] + bytes(32000 * 6) + data[: 32000 * 9]  # 들리는 9초, 조용한 6초, 들리는 9초

    def run(refuse, show=None, kind=None):
        global codes
        codes, shown = refuse, []
        seen.clear()
        return V.run((sound[i : i + V.BLOCK] for i in range(0, len(sound), V.BLOCK)), show or (lambda r: shown.append(dict(r))), kind), shown

    air = []
    count, shown = run({2: "again"})
    asked = count["asked"]
    assert count["failed"] == 0 and asked == 13 and len(seen) == asked + 1 and noted == [(Q.WIDE, asked)], (count, len(seen))  # 토막마다 한 번이다. 몰렸다는 거절만 다시 보낸다
    assert {(m, q) for m, _, q in seen} == {(Q.WIDE, len(Q.NAMES) + 1)} and len({port for _, port, _ in seen}) == 1  # 모델 하나에 질문을 모아 보내고, 연결을 다시 쓴다
    ids = [r["id"] for r in shown]
    n = ids.count(1)
    assert ids == [1] * n + [2] * (asked - n) and shown[n - 1]["endMs"] <= 11000 < shown[n]["startMs"], shown  # 방송 순서대로 나온다. 조용한 6초 앞뒤가 두 줄이다
    assert not list(Path(folder).glob("tmp*"))
    count, shown = run({3: "limit", 5: "odd"})
    assert count == {"asked": asked, "skipped": 0, "failed": 2} and len(seen) == asked and len(shown) == asked - 2, count  # 한도에 걸리거나 뜻밖의 답이 와도 뒤의 자막은 나온다
    rest, V.yamnet.window = V.yamnet.window, lambda model, pcm: {"door": 0.0, "music": 0.9 if pcm[3] else 0.0, "speech": 0.0}  # 음악은 묻지 않고 3초 뒤에 내고, 4초 멎으면 지운다
    count, shown = run({})
    assert count["asked"] == 0 and {r["text"] for r in shown} == {"음악"} and shown[0]["startMs"] == 0 and shown[0]["endMs"] == round(5 * 487.5 + 975) + 1500, (count, shown)
    # 음악이 흐르는 동안 0.5초마다 같은 id로 막대가 나오고, 멎으면 지우라는 줄이 한 번 나온다. 다시 흐르면 새 id다
    first = [r for r in shown if r["id"] == 1]
    assert [r["music"]["on"] for r in first] == [True] * (len(first) - 1) + [False] and [len(r["music"]["bars"]) for r in first] == [25 * 6] + [25] * (len(first) - 1) and 8500 < first[-1]["endMs"] <= 9500
    assert {round(b["music"]["fromMs"] - a["music"]["fromMs"]) for a, b in zip(first[1:], first[2:])} <= {487, 488} and {r["id"] for r in shown} == {1, 2}
    assert run({}, kind="뉴스")[1] == [] and run({}, kind="드라마")[1] == shown  # 뉴스는 시작 음악을 내지 않는다
    V.yamnet.window = lambda model, pcm: {"door": 0.0, "music": 0.9, "speech": 0.9}  # 말소리만으로는 묻지도 내지도 않는다
    assert run({}) == ({"asked": 0, "skipped": 0, "failed": 0}, [])
    V.yamnet.window = rest
    assert run({}, kind="요리") == ({"asked": 0, "skipped": 0, "failed": 0}, []) and not seen  # 요리는 묻지 않는다
    V.EATING, eaten, V.yamnet.window = 5, V.yamnet.window, lambda model, pcm: {"door": 0.9, "eat": 0.5}  # 먹방이면 잠깐 들은 뒤로는 묻지 않는다
    assert run({})[0]["asked"] <= 2
    V.EATING, V.yamnet.window = 120, eaten
    # 방송 순서대로: 첫 토막에서 울고 뒤의 토막이 비명으로 나오면 흐느낌으로 적는다. 울음의 답이 늦게 와도 뒤의 토막은 그것을 기다린다
    real, turns = V.ask, []

    def slow(body, key):
        turns.append(1)
        time.sleep(0.5 if len(turns) == 1 else 0)
        return {"answers": answer(("cry", 0, 0.9, 0.9)) if len(turns) == 1 else wail}

    V.ask = slow
    count, shown = run({})
    assert count["asked"] == len(turns) > 3 and shown[0]["text"] == "흐느끼는 소리" and {r["text"] for r in shown if r["startMs"] < 9000} == {"흐느끼는 소리"}, shown
    turns.append(1)  # 처음부터 비명이면 그대로 비명이다
    assert {r["text"] for r in run({})[1]} == {"비명"}
    V.ask = real
    V.PER_MINUTE = 3  # 1분 한도가 차면 묻지 않고 건너뛰고, 몇 번인지 알려 준다
    count, shown = run({})
    assert count == {"asked": 3, "skipped": asked - 3, "failed": 0} and len(seen) == len(shown) == 3 and noted[-1] == (Q.WIDE, 3), count
    V.SHARED, Q.rest = 2, lambda: 30  # VOD를 만드는 중이면 더 적게 묻고, 방송 중이라고 남긴 표시는 끝나면 지운다
    mark, Q.air = Q.air, lambda: mark() or air.append(Q.on_air())
    assert run({})[0]["asked"] == 2 and len(air) == 3 and all(air) and not Q.on_air(), air  # 24초 방송이면 약 10초마다 세 번 남긴다
    Q.air = mark
    Q.rest = lambda: 0
    short, sound = sound, data[: 32000 * 9] + bytes(32000 * 60) + data[: 32000 * 9]  # 1분이 지나면 다시 묻는다
    assert run({})[0]["asked"] == 6
    sound = short
    V.PER_MINUTE = 27
    try:
        run({}, lambda r: 1 / 0)
        raise SystemExit("자막을 보내다 난 오류가 숨었다")
    except ZeroDivisionError:
        pass
    server.shutdown()

    # 토막 안에서 가장 높은 점수가 WORTH보다 낮으면 묻지 않는다
    V.yamnet.window = lambda model, pcm: {"door": V.WAKE if pcm[3] else 0.0}
    assert run({}) == ({"asked": 0, "skipped": 0, "failed": 0}, []) and not seen

    # 말소리 구간도 묻기를 켜면, 들리는 것이 없어도 말이 이어지는 2초를 묻는다. 1분에 보낸 것이 많으면 묻지 않고, 조용하면 켜도 묻지 않는다
    V.yamnet.window = lambda model, pcm: {"door": 0.0, "speech": 0.9 if pcm[3] else 0.0}
    assert run({})[0]["asked"] == 0
    V.TALK_ON = True
    talk = run({})[0]
    assert 6 <= talk["asked"] <= 9 and talk["skipped"] == 0, talk
    V.TALK_CAP = 3
    assert run({})[0] == {"asked": 3, "skipped": 0, "failed": 0}
    V.TALK_CAP, V.yamnet.window = 20, lambda model, pcm: {"door": 0.0, "speech": 0.0}
    assert run({})[0]["asked"] == 0
    spoken, marks = V.deque(maxlen=1), []
    ear = lambda pcm: spoken.append(True) or {"door": 0.9 if pcm[0:2] == b"\x01\x01" else 0.0}  # noqa: E731
    line = bytearray(32000 * 10)
    line[32000 * 5 : 32000 * 6] = b"\x01" * 32000  # 말이 이어지는 10초의 5초에 문소리
    marks = [(a, b, len(p)) for a, b, p, *_ in V.pieces((bytes(line[i : i + V.BLOCK]) for i in range(0, len(line), V.BLOCK)), ear, spoken)]
    assert all(b - a == 2000 for a, b, _ in marks[:-1]) and all(x[1] <= y[0] + 600 for x, y in zip(marks, marks[1:])) and any(4800 <= a <= 5500 for a, *_ in marks), marks  # 겹치지 않고, 문소리에서 새로 시작한다
    V.TALK_ON = False

    # 라이브 서버처럼 내보내는 방송을 받는다. 소리의 길이와 크기가 보낸 것과 같다
    import av

    with socket.socket() as free:  # 비어 있는 번호를 하나 얻는다
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    wave = b"".join(round(9000 * math.sin(i / 20)).to_bytes(2, "little", signed=True) for i in range(G.SR * 3))

    def send():
        with av.open(f"http://127.0.0.1:{port}/live", "w", format="mpegts", options={"listen": "1"}) as out:
            track = out.add_stream("aac", rate=G.SR, layout="mono")
            for i in range(0, len(wave), 2048):
                frame = av.AudioFrame(format="s16", layout="mono", samples=len(wave[i : i + 2048]) // 2)
                frame.planes[0].update(wave[i : i + 2048])
                frame.sample_rate, frame.pts = G.SR, i // 2
                out.mux(track.encode(frame))
            out.mux(track.encode(None))

    sender = threading.Thread(target=send, daemon=True)
    sender.start()
    time.sleep(0.5)
    V.RETURN = 5
    heard, voiced = b"".join(V.stream(f"http://127.0.0.1:{port}/live")), lambda d: sum(d[i : i + 2] != b"\0\0" for i in range(0, len(d), 2)) / G.SR  # voiced는 채운 조용한 소리를 뺀 길이(초)다
    sender.join()
    loud = [abs(int.from_bytes(heard[i : i + 2], "little", signed=True)) for i in range(32000, 64000, 2)]
    assert abs(voiced(heard) - 3) < 0.2 and 8000 < max(loud) < 10000, (voiced(heard), max(loud))

    # 끊겼다 다시 나오면 이어 듣는다. 끊긴 동안은 조용한 소리로 채워 시각이 당겨지지 않는다
    real, clock = time.monotonic, [0.0]
    V.time.monotonic = lambda: real() + clock[0]

    class Gap:
        """두 번째로 이을 때 벽시계가 10초 지나 있고, 세 번째부터는 받을 소리가 없는 방송"""

        def __init__(self, *_, **__):
            opened.append(1)
            if len(opened) == 2:
                clock[0] = 10.0
            if len(opened) > 2:
                raise IndexError if len(opened) == 3 else av.FFmpegError(1, "끝")  # 소리가 없는 방송, 끝난 방송

        __enter__ = lambda self: self
        __exit__ = lambda *_: None

        def decode(self, audio):
            for i in range(10):
                frame = av.AudioFrame(format="s16", layout="mono", samples=1600)
                frame.planes[0].update(b"\1\1" * 1600)
                frame.sample_rate, frame.pts = G.SR, i * 1600
                yield frame

    V.RETURN, opened, keep, av.open = 2, [], av.open, Gap
    try:
        whole = b"".join(V.stream("rtmp://x/live"))
    finally:
        av.open, V.time.monotonic = keep, real
    joined = whole.rstrip(b"\0")
    assert len(whole) - len(joined) > 32000  # 이어지기를 기다리는 동안에도 조용한 소리가 나와서, 듣던 토막을 바로 물을 수 있다
    assert joined[:32000] == b"\1" * 32000 and joined[-32000:] == b"\1" * 32000 and abs(joined.count(b"\0") / 32000 - 10) < 1.2, joined.count(b"\0") / 32000
    try:
        V.RETURN = 1
        list(V.stream("http://127.0.0.1:9/없음"))
        raise AssertionError("없는 방송인데 조용히 끝났다")
    except SystemExit as e:
        assert "나오지 않았습니다" in str(e)
print("모두 통과")
