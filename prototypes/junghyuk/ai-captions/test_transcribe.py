"""gemini.py와 transcribe.py를 이 PC 안의 가짜 서버로 시험한다. 구글에는 아무것도 보내지 않는다.

python test_transcribe.py
"""

import base64
import io
import json
import random
import os
import sys
import tempfile
import threading
import time
import wave
from array import array
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
os.environ.pop("GEMINI_API_KEY", None)  # 컴퓨터에 키가 정해져 있어도 시험은 가짜 키 파일을 읽는다
import gemini as G  # noqa: E402
import transcribe as W  # noqa: E402

assert "numpy" not in sys.modules and "av" not in sys.modules  # 부르기만 해도 램을 쓰는 것이 다시 들어오지 않게

KEY = "test-key-123"
seen, plan = [], []


class Fake(BaseHTTPRequestHandler):
    def do_POST(self):
        seen.append((self.path, self.headers, self.rfile.read(int(self.headers["Content-Length"]))))
        code, reply = plan.pop(0)
        if code is None:  # 답 없이 끊거나(None) 그만큼(초) 답하지 않는다
            time.sleep(reply or 0)
            self.close_connection = True
            return
        self.send_response(code)
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode())

    def log_message(self, *_):
        pass


def word(text, start, end, who):
    return {"type": "word_info", "text": text, "start_offset": start, "end_offset": end, "speaker": who}


def fails(body, *answers):
    plan[:] = answers
    seen.clear()
    try:
        G.ask(body, KEY, W.read_words)
    except G.GeminiError as e:
        assert KEY not in str(e)
        return str(e)
    raise SystemExit("실패해야 하는데 넘어갔다")


server = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=server.serve_forever, daemon=True).start()
G.URL, G.WAITS = f"http://127.0.0.1:{server.server_port}/v1beta/interactions", (0, 0)
good = {"status": "completed", "steps": [{"content": [{"type": "text", "annotations": [word("야", "0.5s", "0.8s", "1"), word("가자", "0.9s", "1.300s", "1"), word("왜", "1.4s", "1.6s", "2")]}]}]}

with tempfile.TemporaryDirectory() as folder:
    G.CACHE = Path(folder, "cache")
    pcm = Path(folder, "s.pcm")
    sound = array("h", random.Random(0).choices(range(-32768, 32768), k=100_001))  # BLOCK보다 길고 3으로 나누어떨어지지 않는다
    pcm.write_bytes(sound.tobytes())
    for a, b in ((0, 100_001), (5, 6), (7, 7), (1000, 60_002)):  # 조금씩 바꾼 것이 통째로 바꾼 것과 같다
        file = io.BytesIO()
        with wave.open(file, "wb") as w:
            w.setparams((1, 2, G.SR, 0, "NONE", ""))
            w.writeframes(array("h", [x - (x > 0) + (x < 0) for x in sound[a:b]]).tobytes())  # 0 쪽으로 1만큼
        body = {"input": [{"text": '한글 "따옴표"'}, {"data": G.Clip(pcm, a, b)}, {"data": G.Clip(pcm, 0, 3)}]}
        size, send = G.pieces(body)
        sent = b"".join(send())
        assert len(sent) == size and b"".join(send()) == sent  # 다시 보낼 때도 처음부터 똑같이
        assert base64.b64decode(json.loads(sent)["input"][1]["data"], validate=True) == file.getvalue(), (a, b)
    every = array("h", range(-32768, 32768))  # 소리값으로 나올 수 있는 모든 값
    assert G._quieter(every.tobytes()) == array("h", [x - (x > 0) + (x < 0) for x in every]).tobytes()

    body = W.build(G.Clip(pcm, 0, 1000))
    plan[:] = [(429, {}), (503, {}), (200, good)]
    words = W.read_words(G.ask(body, KEY, W.read_words)["reply"])
    assert len(seen) == 3 and len({s[2] for s in seen}) == 1 and json.loads(seen[0][2])["store"] is False
    assert seen[0][1]["X-Goog-Api-Key"] == KEY and KEY not in seen[0][0] and KEY.encode() not in seen[0][2]
    assert W.to_lines(words) == [(500, 1400, "야 가자"), (1400, 2400, "왜")], W.to_lines(words)  # 말하는 사람이 바뀌면 줄을 바꾸고, 짧은 줄은 1초로 늘린다
    say = lambda text, a, b, who="1": {"text": text, "startMs": a, "endMs": b, "speaker": who}  # noqa: E731
    # 단어 끝이 18.2초 늘어나 와도 말한 만큼만 남는다: 0.5초 + 네 글자 × 0.15초
    assert W.to_lines([say("그런가?", 149000, 167200), say("그럼", 168200, 168600)])[0] == (149000, 150100, "그런가?")
    # 줄의 첫 단어가 아니라 마지막 단어부터 센다
    assert W.to_lines([say("전화", 0, 2000), say("좀", 2000, 5900)]) == [(0, 2650, "전화 좀")]
    # 짧은 줄은 늘리되 다음 줄과 겹치지 않는다
    assert W.to_lines([say("응?", 0, 200, "1"), say("어", 600, 700, "2")]) == [(0, 600, "응?"), (600, 1600, "어")]
    # 이어 말하는 도중에 낀 "어", "음"만 뺀다. 첫머리와 끝, 되묻는 말, 남이 한 말, 앞뒤로 쉰 말은 남긴다
    kept = lambda *row: " ".join(w["text"] for w in W.smooth([say(t, at, at + 200, who) for t, at, who in row]))  # noqa: E731
    assert kept(("어", 0, "1"), ("오늘", 300, "1"), ("어,", 600, "1"), ("음", 900, "1"), ("이겨서", 1200, "1"), ("어", 1500, "1")) == "어 오늘 이겨서 어"
    assert kept(("왔어", 0, "1"), ("어?", 300, "1"), ("진짜", 600, "1")) == "왔어 어? 진짜" and kept(("왔어?", 0, "1"), ("어", 300, "2"), ("가자", 600, "1")) == "왔어? 어 가자"
    # 구글이 두 사람을 한 사람으로 적어도 대답은 남는다
    assert kept(("왔어?", 0, "1"), ("어", 300, "1"), ("가자", 600, "1")) == "왔어? 어 가자" and kept(("왔어", 0, "1"), ("어.", 300, "1"), ("가자", 600, "1")) == "왔어 어. 가자"
    assert kept(("왔어", 0, "1"), ("어", 300, "1"), ("가자", 1900, "1")) == "왔어 어 가자" and W.smooth([]) == []
    # 이름 뒤의 "야", "아"는 붙인다. 문장 부호 뒤, 다른 사람, 받침이 안 맞는 말, "근데" 뒤는 붙이지 않는다
    for said, want in (("민아 야.", ["민아야."]), ("수고해, 민아 야, 가자", ["수고해, 민아야, 가자"]), ("길동 아, 왔니?", ["길동아, 왔니?"]), ("뭐 야?", ["뭐야?"]), ("응? 야, 같이", ["응?", "야, 같이"]),
                       ("진짜, 야 이거", ["진짜, 야 이거"]), ("근데 야, 이거", ["근데 야, 이거"]), ("길동 야", ["길동 야"]), ("민아 아", ["민아 아"]), ("민아 야구", ["민아 야구"]), ("민아한테 가", ["민아한테 가"]),
                       ("하늘 님 왔네.", ["하늘님 왔네."]), ("민아 님도, 왔네", ["민아님도, 왔네"]), ("네, 님아 가자", ["네, 님아 가자"]), ("그래. 님 봤어", ["그래.", "님 봤어"]), ("민아 씨 왔네", ["민아 씨 왔네"])):
        got = W.to_lines([say(t, i * 300, i * 300 + 300) for i, t in enumerate(said.split())])
        assert [t for *_, t in got] == want, got
    assert [t for *_, t in W.to_lines([say("민아", 0, 300, "1"), say("야,", 300, 600, "2")])] == ["민아", "야,"]
    # 구글이 "민아"를 3.7초 일찍 적어도 "야"까지 떠 있다: "야."의 시작 + 0.5초 + 두 글자 × 0.15초
    assert W.to_lines([say("민아", 0, 3680), say("야.", 3680, 4600)]) == [(0, 4480, "민아야.")]
    assert G.ask(body, KEY, W.read_words)["cached"] and len(seen) == 3  # 같은 요청은 다시 보내지 않는다
    assert all(KEY not in f.read_text(encoding="utf-8") for f in G.CACHE.iterdir())

    body = W.build(G.Clip(pcm, 0, 2000))
    assert "403" in fails(body, (403, {"error": KEY})) and len(seen) == 1
    assert "429" in fails(body, (429, {}), (429, {}), (429, {})) and len(seen) == 3
    assert W.read_words({"status": "completed"}) == []  # 말이 없는 소리의 답 (2026-12-23에 구글이 준 모양)
    for bad in ({}, {"status": "incomplete"}, {"status": "completed", "steps": []}, good | {"status": "incomplete"}, {"status": "completed", "steps": [{"content": [{"annotations": [word("야", None, "1s", "1")]}]}]}):
        fails(body, (200, bad))
    fails(W.build(G.Clip(pcm, 0, 200_000)))  # 소리 파일이 중간에 끊겼을 때
    assert len(list(G.CACHE.iterdir())) == 1  # 읽을 수 없는 답은 저장하지 않는다
    # 연결이 끊기거나 답이 없으면 again번만 다시 보낸다. 0이면(효과음) 다시 보내지 않는다
    drop, slow = (None, None), (None, 0.4)  # 기다리는 한도 0.3초보다 길고 0.6초보다 짧게: 서버가 한 번에 하나씩 받아서, 다시 보낸 요청은 이 쉬는 시간이 끝나야 답을 받는다
    fresh = lambda n: W.build(G.Clip(pcm, 0, n))  # noqa: E731
    fails(fresh(3000), drop)
    assert len(seen) == 1
    for n, first in ((3001, drop), (3002, slow)):
        plan[:] = [first, (200, good)]
        seen.clear()
        assert len(W.read_words(G.ask(fresh(n), KEY, W.read_words, limit=0.3, again=1)["reply"])) == 3 and len(seen) == 2
    plan[:] = [drop, drop, (200, good)]
    seen.clear()
    try:
        G.ask(fresh(3003), KEY, W.read_words, again=1)
        raise AssertionError("두 번 끊겼는데 넘어갔다")
    except G.GeminiError:
        assert len(seen) == 2
    server.shutdown()
    server.server_close()
    fails(body)  # 인터넷이 끊긴 때

    G.KEY_FILE = Path(folder, "k.env")
    for text, want in (('\ufeffGEMINI_API_KEY= "abc" \r\n', "abc"), ("GEMINI_API_KEY=\nX=1", None), ("GEMINI_API_KEY=a b", None)):
        G.KEY_FILE.write_text(text, encoding="utf-8")
        try:
            assert G.read_key() == want
        except SystemExit as e:
            assert want is None and "a b" not in str(e)

# 지어낸 말 빼기: 짧고 앞뒤에 다른 말이 없을 때만
for spans, want in (
    ([(0, 40)], [0]),  # 말 하나뿐
    ([(0, 40), (840, 900), (1000, 1500)], [0]),  # 0.8초 떨어지면 혼자, 붙어 있으면 짧아도 진짜
    ([(0, 40), (839, 1500)], []),
    ([(0, 500), (1300, 1400), (2200, 2700)], [1]),
    ([(0, 500), (1300, 1401), (2300, 2700)], []),  # 0.1초보다 길면 남긴다
    ([(0, 500), (5000, 5020)], [1]),
):
    some = [{"startMs": a, "endMs": b, "text": "네"} for a, b in spans]
    assert [i for i in range(len(some)) if W.is_ghost(some, i)] == want, spans

# 개 짖는 소리에 구글이 적은 "개 짖는 소리"는 다섯 글자가 0.12초다. 덩어리째 뺀다. 사람이 말할 수 있는 빠르기이거나 다른 말과 이어지면 남긴다
bark = lambda end, *more: [{"startMs": 0, "endMs": 24, "text": "개"}, {"startMs": 24, "endMs": 72, "text": "짖는"}, {"startMs": 72, "endMs": end, "text": "소리."}, *more]  # noqa: E731
for some, want in ((bark(120), 3), (bark(400), 0), (bark(120, {"startMs": 500, "endMs": 1500, "text": "들려?"}), 0), (bark(120, {"startMs": 920, "endMs": 1500, "text": "들려?"}), 3)):
    assert sum(W.is_ghost(some, i) for i in range(len(some))) == want, some
long = [{"startMs": i * 200, "endMs": i * 200 + 200, "text": "말이"} for i in range(5000)]  # 쉬지 않는 말 5,000단어도 금방 끝난다
begin = time.perf_counter()
assert not any(W.is_ghost(long, i) for i in range(len(long))) and time.perf_counter() - begin < 1

# 나눠 보내기: 100초 소리는 셋으로 나뉜다. 35초와 70초만 조용하다
real_ask = G.ask
with tempfile.TemporaryDirectory() as folder:
    G.DATA, G.KEY_FILE = Path(folder), Path(folder, "k.env")
    G.KEY_FILE.write_text("GEMINI_API_KEY=abc", encoding="utf-8")
    pcm, srt = Path(folder, "demo-drama.pcm"), Path(folder, "demo-drama.transcribe.srt")
    pcm.write_bytes(b"".join(array("h", [0 if s in (35, 70) else 3000, 0 if s in (35, 70) else -3000] * (G.SR // 2)).tobytes() for s in range(100)))
    parts = W.cut(pcm)
    assert len(parts) == 3 and parts[0][0] == 0 and parts[2][1] == 100_000 and parts[0][1] == parts[1][0] and parts[1][1] == parts[2][0]
    assert 35_000 < parts[1][0] < 36_000 and 70_000 < parts[2][0] < 71_000, parts
    broken = False

    def answer(body, key, read, **_):
        start = body["input"][0]["data"].start // (G.SR // 1000)
        if start == parts[1][0]:
            if broken:
                raise G.GeminiError("HTTP 503")
            return {"reply": {"status": "completed"}}  # 가운데 조각에는 말이 없다
        if start:
            ghost = [word("네.", "20s", "20.04s", "1")]  # 마지막 조각 뒤쪽에 지어낸 말이 하나 있다
            return {"reply": {"status": "completed", "steps": [*good["steps"], {"content": [{"annotations": ghost}]}]}}
        return {"reply": good}

    G.ask = answer
    W.main(pcm)
    words = json.loads(srt.with_suffix(".json").read_text(encoding="utf-8"))
    assert [(w["startMs"], w["speaker"]) for w in words] == [(s + ms, f"{n}-{who}") for n, s in ((1, 0), (3, parts[2][0])) for ms, who in ((500, "1"), (900, "1"), (1400, "2"))], words
    assert srt.read_text(encoding="utf-8").count("-->") == 4
    srt.unlink()
    broken = True
    try:
        W.main(pcm)
        raise AssertionError("한 조각이 실패했는데 자막을 만들었다")
    except SystemExit as e:
        assert "3개 중 1개 실패" in str(e) and not srt.exists()
    pcm.write_bytes(bytes(G.SR * 2 * 59))
    assert W.cut(pcm) == [(0, 59_000)]  # 짧은 영상은 나누지 않는다
    loud, G.loudness = G.loudness, lambda sound: [1.0] * (3943 * 20)  # 65분 43초
    pcm.write_bytes(b"")
    parts = W.cut(pcm)
    G.loudness = loud
    assert len(parts) == 10 and max(b - a for a, b in parts[:-1]) < 460_000  # 긴 영상은 7분 남짓으로 더 잘게 나눈다. 7분 40초가 넘으면 구글이 받지 않는다
G.ask = real_ask

# 영상에서 소리 꺼내기: 화면이 h264인 영상. mp2는 sound.SOUND_ONLY에 없지만 그래도 꺼내져야 한다
import av  # noqa: E402

with tempfile.TemporaryDirectory() as folder:
    G.DATA = Path(folder)
    for codec, end in (("aac", "mp4"), ("libmp3lame", "mp4"), ("libopus", "mp4"), ("mp2", "mkv")):
        video, pcm = Path(folder, f"{codec}.{end}"), Path(folder, "s.pcm")
        with av.open(str(video), "w") as f:
            screen, s = f.add_stream("libx264", rate=10), f.add_stream(codec, rate=48000)
            look = screen.codec_context
            look.width, look.height, look.pix_fmt, s.codec_context.layout = 64, 64, "yuv420p", "mono"
            for _ in range(10):
                f.mux(screen.encode(av.VideoFrame(64, 64, "yuv420p")))
            f.mux(screen.encode(None))
            to = av.AudioResampler(format=s.codec_context.format, layout="mono", rate=48000, frame_size=s.codec_context.frame_size or 1024)
            tone = av.AudioFrame(format="s16", layout="mono", samples=48000)
            tone.sample_rate = 48000
            tone.planes[0].update(array("h", (8000 if i // 50 % 2 else -8000 for i in range(48000))).tobytes())
            for part in to.resample(tone) + to.resample(None):
                f.mux(s.encode(part))
            f.mux(s.encode(None))
        with G.sound_file(video) as out:  # 영상을 주면 꺼내서 쓰고 지운다
            pcm.write_bytes(out.read_bytes())
        assert not out.exists()
        count = pcm.stat().st_size // 2
        assert 15000 < count < 18000 and max(array("h", pcm.read_bytes())) > 4000, (codec, count)

    with G.sound_file(pcm) as out:  # 이미 꺼낸 소리는 그대로 쓰고 지우지 않는다
        assert out == pcm
    os.environ["CAPTION_SOUND"] = str(pcm)  # 다듬는 단계는 영상을 받아도 caption_job.py가 넘긴 소리를 쓴다
    with G.sound_file(Path("영상.mp4")) as out:
        assert out == pcm
    del os.environ["CAPTION_SOUND"]
    assert pcm.exists()
    pcm.write_bytes(b"")
    try:
        with G.sound_file(pcm):
            raise SystemExit("빈 소리 파일을 받아들였다")
    except ValueError:
        pass

assert "아무거나" in G.MAY_SEND  # 2026-12-24에 사용자가 모든 영상을 풀었다
# 말하는 사람이 바뀐 줄. 조각이 바뀌는 자리(1- → 2-)와 번호가 없는 말은 알 수 없다
said = [{"startMs": i * 1000, "speaker": who} for i, who in enumerate(["1-spk:0", "1-spk:0", "1-spk:1", "1-spk:0", "2-spk:1", "2-None", "2-spk:1"])]
assert W.turns(said, [(w["startMs"], w["startMs"] + 900, "말") for w in said]) == [False, False, True, True, False, False, False]
assert W.turns([], []) == []

# 한국어 말 사이에 튀어나온 외국어 낱말: 그 자리만 다시 받아써서 한국어로 돌아오면 바꾼다
say = lambda text, at=0: [{"text": t, "startMs": at + i * 400, "endMs": at + i * 400 + 300, "speaker": "1"} for i, t in enumerate(text.split())]  # noqa: E731
assert W.odd("ocean") and W.odd("만들어geries") and W.odd("耶!") and W.odd("also") and not any(map(W.odd, ("2kg", "LED", "오세요.", "11,800원", "A", "600ml")))
assert W.strays(say("노란 우산으로 어서 ocean 강아지 산책")) == [(3, 4)] and W.strays(say("같이 가실 my helper. 안녕하십니까.")) == [(2, 4)]
assert W.strays(say("So if we carry this box home")) == [] == W.strays(say("네, they liked me to go"))  # 외국어로 한 말은 dialogue.py가 통째로 옮긴다
assert W.swap("박수 also 한 입.".split(), "박수내도 한 입.".split(), 1, 2) == (0, 2, ["박수내도"])
assert W.swap("어서 ocean 강아지".split(), "어서 오세요. 강아지".split(), 1, 2) == (1, 2, ["오세요."])
assert W.swap("어서 ocean 강아지".split(), "어서 oceans 강아지".split(), 1, 2) is None  # 새 말도 외국어다
assert W.swap("어서 ocean 강아지".split(), "전혀 다른 말만 잔뜩 왔다".split(), 1, 2) is None  # 앞뒤가 맞지 않는다
assert W.swap("빨간 Sunshine 구불구불 언덕길".split(), "빨간 썬샤인. 구부지 언덕길".split(), 1, 2) == (1, 2, ["썬샤인."])  # 옆말은 그대로 둔다
assert W.swap("박수 also 한 입.".split(), "박a내도 한 입.".split(), 1, 2) is None
row, asks = say("노란 우산으로 어서 ocean 강아지 산책", 10_000), []
got, done = W.mend(row, lambda a, b: asks.append((a, b)) or say("노란 우산으로 어서 오세요. 강아지 산책"))
assert [w["text"] for w in got] == "노란 우산으로 어서 오세요. 강아지 산책".split() and done == [("ocean", "오세요.")] and asks == [(7200, 15700)], (got, asks)
assert got[3]["startMs"] == row[3]["startMs"] and got[:3] + got[4:] == row[:3] + row[4:] and row[3]["text"] == "ocean"
asks.clear()
assert W.mend(row, lambda a, b: asks.append(a) or row) == (row, []) and len(asks) == 1  # 다시 들어도 같으면 정말 그렇게 말한 것이라 더 묻지 않는다
asks.clear()
assert W.mend(row, lambda a, b: asks.append(a) or say("딴 말")) == (row, []) and len(asks) == 2  # 맞지 않으면 길게 한 번 더 묻는다


def silent(a, b):
    raise G.GeminiError("바쁨")


assert W.mend(row, silent) == (row, []) and W.mend(say("모두 한국어 말입니다"), silent) == (say("모두 한국어 말입니다"), [])
many = [w for k in range(20) for w in say("이것은 ocean 한국어 말입니다 그래서", k * 20_000)]
asks.clear()
assert W.mend(many, lambda a, b: asks.append(a) or [])[0] == many and len(asks) == W.MOST

# 한글 낱말에 낀 로마자 한 글자
assert W.STRAY.sub("", "친구들a아.") == "친구들아." and W.STRAY.sub("", "2kg이나") == "2kg이나" and W.STRAY.sub("", "x는") == "x는"
assert W.STRAY.sub("", "ㅓ어") == "어" and W.STRAY.sub("", "ㅋㅋ") == "ㅋㅋ" and W.STRAY.sub("", "ㅠㅠ") == "ㅠㅠ"
print("모두 통과")
