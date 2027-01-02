"""bedrock.py와 own_sfx.py 시험. AWS 대신 이 PC에 띄운 흉내 서버에 보낸다. boto3가 요청을 진짜와 똑같이 만들어 모양이 틀리면 여기서 걸린다."""

import base64
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.dont_write_bytecode = True
how, hits, files = {"deny": False, "fail": False, "stop": "end_turn", "drop": False, "s3": False, "gone": 0, "twice": False, "said": None, "soon": "ok", "sure": {}}, [], {}
early, full = threading.Event(), threading.Event()  # 빠른 답이 먼저 왔다, 제대로 받아쓴 답이 먼저 왔다. 시험이 차례를 정하는 데 쓴다
full.set()


class Aws(BaseHTTPRequestHandler):
    def reply(self, code: int, body: bytes = b"", kind: str = "application/json", **head) -> None:
        self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), **head}.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(body)

    def body(self) -> bytes:
        if "chunked" in self.headers.get("Transfer-Encoding", "") or "aws-chunked" in self.headers.get("Content-Encoding", ""):
            out = b""
            while size := int(self.rfile.readline().split(b";")[0] or b"0", 16):
                out += self.rfile.read(size)
                self.rfile.readline()
            while self.rfile.readline().strip():
                pass
            return out
        return self.rfile.read(int(self.headers.get("Content-Length", 0)))

    def do_PUT(self):
        sound = self.body()
        if how["s3"]:
            return self.reply(403, b"<Error><Code>AccessDenied</Code><Message>arn:aws:iam::123456789012:role/x</Message></Error>")
        files[self.path.split("?")[0]] = sound
        self.reply(200, ETag='"x"')

    def do_DELETE(self):
        files.pop(self.path.split("?")[0], None)
        self.reply(204)

    def do_GET(self):
        if how["gone"]:
            how["gone"] -= 1
            return self.reply(503)
        at = lambda a, b, text, who: {"type": "pronunciation", "start_time": str(a), "end_time": str(b), "speaker_label": who, "alternatives": [{"content": text} | ({"confidence": sure} if (sure := how["sure"].get(text, "0.9")) else {})]}  # noqa: E731
        dot = {"type": "punctuation", "alternatives": [{"content": ".", "confidence": "0.0"}]}
        items = [at(0.5, 0.9, "안녕하세요", "spk_0"), dot, at(2.0, 2.4, "니가", "spk_1"), at(2.4, 2.8, "이겼노", "spk_1"), dot, at(3.5, 3.9, "Nice", "spk_0"), at(3.9, 4.3, "weather", "spk_0"), at(4.3, 4.8, "today", "spk_0"), dot]
        self.reply(200, json.dumps({"results": {"transcripts": [], "items": items}}).encode())

    def do_POST(self):
        body, job = json.loads(self.body()), self.headers.get("X-Amz-Target", "").split(".")[-1]
        hits.append((job or self.path, body))
        if how["deny"] is True or how["deny"] == "claude" and not job:
            return self.reply(400 if job else 403, json.dumps({"__type": "AccessDeniedException", "message": "arn:aws:iam::123456789012:role/x"}).encode(), x_amzn_ErrorType="AccessDeniedException")
        if job == "TranscribeAudio":
            if how["soon"] == "deny" or body["Media"].get("MediaBytes") == "Y2hlY2s=":  # 글자 check는 소리가 아니다
                name = "AccessDeniedException" if how["soon"] == "deny" else "BadRequestException"
                return self.reply(400, json.dumps({"__type": name, "message": "arn:aws:iam::123456789012:role/x"}).encode())
            if how["soon"] == "late":
                full.wait(20)
            if how["soon"] == "odd":  # 못 읽는 답을 받아 본 뒤에 제대로 받아쓴 답이 오게 한다
                threading.Timer(1, early.set).start()
            at = lambda a, b, text, who: {"Content": text, "StartTime": a, "EndTime": b, "SpeakerLabel": who}  # noqa: E731
            items = [at(0.5, 0.9, "안녕하세요", "spk_0"), {"Content": "."}, at(2.0, 2.4, "네가", "spk_1"), at(2.4, 2.8, "이겼노", "spk_1"), {"Content": "."}]
            return self.reply(200, json.dumps({"TranscriptResponse": {"Results": {"Items": items}} if how["soon"] != "odd" else {}}).encode())
        if job == "GetTranscriptionJob" and not full.is_set() and how["soon"] in ("ok", "odd"):
            early.wait(20)
        if job == "StartTranscriptionJob" and how["twice"]:  # 첫 답이 사라져 boto3가 다시 보냈는데, 앞의 것은 이미 들어가 있다
            first, how["twice"] = how["twice"] == "first", "again"
            return self.reply(500) if first else self.reply(400, json.dumps({"__type": "ConflictException", "message": "x"}).encode())
        if job:
            state = "FAILED" if how["fail"] else "COMPLETED"
            return self.reply(200, json.dumps({"TranscriptionJob": {"TranscriptionJobStatus": state, "Transcript": {"TranscriptFileUri": f"http://127.0.0.1:{port}/words"}}}).encode())
        said, keys = body["messages"][0]["content"][-1]["text"], body["output_config"]["format"]["schema"]["properties"]
        if "answers" in keys:
            rows = []
            for name, rest in re.findall(r"^\[(\w+)\](.*?)(?=^\[\w+\]|\Z)", said, re.S | re.M):
                names = re.findall(r"^- (\w+)", rest, re.M)
                rows += [{"question": name, "option": o, "percent": 90 if o == "true" else 80 if i == 0 else 20 // max(1, len(names) - 1)} for i, o in enumerate(names)]
            got = {"answers": rows[1:] if how["drop"] else rows}
        else:
            got = {"sentences": [{"from": 1, "to": len(re.findall(r"^\d+ \(", said, re.M)), "language": "영어", "korean": "오늘 날씨가 좋네요."}]}
        out = {"content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": how["said"] or json.dumps(got, ensure_ascii=False)}], "stop_reason": how["stop"], "usage": {"input_tokens": 100, "output_tokens": 10}}
        self.reply(200, json.dumps(out, ensure_ascii=False).encode())

    def log_message(self, *a):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Aws)
port = server.server_port
threading.Thread(target=server.serve_forever, daemon=True).start()
folder = tempfile.TemporaryDirectory()
for name in ("CAPTION_QUICK", "AWS_PROFILE", "AWS_SESSION_TOKEN", "GEMINI_API_KEY", "HTTP_PROXY", "HTTPS_PROXY"):
    os.environ.pop(name, None)
os.environ |= {"CAPTION_AI": "bedrock", "AWS_ENDPOINT_URL": f"http://127.0.0.1:{port}", "AWS_ACCESS_KEY_ID": "test", "AWS_SECRET_ACCESS_KEY": "test", "AWS_REGION": "ap-northeast-2",
               "AWS_CONFIG_FILE": os.devnull, "AWS_SHARED_CREDENTIALS_FILE": os.devnull, "MEDIA_BUCKET": "bucket", "CAPTION_DATA": folder.name}  # fmt: skip

import boto3  # noqa: E402
import numpy as np  # noqa: E402
from botocore.exceptions import ClientError  # noqa: E402

import bedrock as A  # noqa: E402
import caption_job as J  # noqa: E402
import demo_captions as D  # noqa: E402
import own_sfx as O  # noqa: E402
import sure_sfx as S  # noqa: E402
import word_motion as M  # noqa: E402

G, Q, W = A.G, J.V.Q, D.W
A.POLL = 0
G.DATA.mkdir()
spent = []
G.log = lambda model, usage, ok: spent.append((model, usage, ok))
sound = Path(folder.name, "a.pcm")
sound.write_bytes((np.sin(np.arange(16000 * 6) / 8) * 3000).astype("<i2").tobytes())

# 받아쓰기: 부호는 앞 단어에 붙고, 사람 번호와 시각이 남고, 올린 소리는 지운다
words = A.words(sound)
assert [w["text"] for w in words] == ["안녕하세요.", "니가", "이겼노.", "Nice", "weather", "today."] and words[1] == {"text": "니가", "startMs": 2000, "endMs": 2400, "speaker": "1-spk_1", "sure": 0.9}, words
# 못 믿겠다고 한 말이 이어진 곳만 뺀다
assert [w["sure"] for w in A.heard([{"sure": x} for x in (0.9, 0.05, 0.9, 0.01, 0.0, 0.07, 0.9, 0.02, 0.03, 0.9, 0.9)])] == [0.9, 0.05, 0.9, 0.9, 0.9, 0.9] and A.heard([]) == []
# Transcribe가 자신 없어 한 영상에만 "잘못 들은 곳이 많을 수 있음"을 적는다. 낱말이 적으면 따지지 않고, 자신 값은 자막에 넣지 않는다
said = lambda sure, many=40: [{"text": "네.", "startMs": 2000 * i, "endMs": 2000 * i + 500, "stopMs": 2000 * i + 500, "speaker": "1-spk_0", "sure": sure} for i in range(many)]  # noqa: E731
noted = lambda row: D.talk("x", A.heard(row))["credit"] == D.SHAKY  # noqa: E731
assert [noted(said(*x)) for x in ((0.7,), (0.8,), (0.7, 20))] == [True, False, False] and not {"sure", "shaky"} & {*D.talk("x", A.heard(said(0.7)))["cues"][0]}
start = hits[0][1]
assert hits[0][0] == "StartTranscriptionJob" and start["LanguageCode"] == "ko-KR" and start["Media"]["MediaFileUri"].startswith("s3://bucket/captions-tmp/") and not files
assert [h for h, _ in hits] == ["StartTranscriptionJob", "GetTranscriptionJob", "DeleteTranscriptionJob"] and spent == [("amazon-transcribe", {"audio_ms": 6000}, True)]
A.save_wav(sound, Path(folder.name, "a.wav"))
with wave.open(str(Path(folder.name, "a.wav"))) as w:
    assert (w.getframerate(), w.getnchannels(), w.getnframes()) == (16000, 1, 96000) and w.readframes(96000) == sound.read_bytes()

# 못 믿는 말이 많아 빼고 나면 남은 낱말이 적거나 평균이 올라가도, 알림은 빼기 전의 값으로 정한다
for low, rest in ((0.05, [0.5] * 25), (0.02, [0.8] * 30)):
    row = [w | {"sure": x} for w, x in zip(said(0), [low] * 10 + rest)]
    assert len(A.heard(row)) == len(rest) and noted(row) and not A.shaky(A.heard(row)), rest
# 받아쓴 답에서 바로 뺀다. 자신 값이 안 온 말은 빼지 않는다. 모두 0이거나 말이 몇 마디뿐이면 자막이 비지 않게 하나도 빼지 않는다
every = [w["text"] for w in words]
for how["sure"], left in (({"니가": "0.05", "이겼노": "0.02"}, [every[0], *every[3:]]), ({"니가": None, "이겼노": None}, every), (dict.fromkeys((t.strip(".") for t in every), "0.0"), every)):
    assert [w["text"] for w in A.words(sound)] == left, how["sure"]
how["sure"] = {}
hits[:], spent[:] = hits[:3], spent[:1]
assert A.heard([{"sure": 0.08}, {"sure": 0.05}]) == [{"sure": 0.08}, {"sure": 0.05}] and len(A.heard([{"sure": x} for x in (0.9, 0.9, 0.9, 0.01, 0.01)])) == 3

# 사람 번호가 문장 도중에 바뀌면 그 문장을 더 오래 말한 사람으로 맞춘다. 마침표 뒤, 쉰 뒤, "~요"로 끝난 말 뒤에서 바뀐 것은 그대로 둔다
say = lambda row: [{"text": t, "startMs": a, "endMs": b, "speaker": f"1-{who}"} for t, a, b, who in row]  # noqa: E731
who = lambda row: [w["speaker"][2:] for w in A.one_voice(say(row))]  # noqa: E731
assert who([("좋아합니다.", 0, 500, "a"), ("그러면", 500, 800, "a"), ("내일", 800, 1300, "b"), ("만날까요?", 1300, 2000, "b")]) == ["a", "b", "b", "b"]  # 한 낱말 늦게 바뀜
assert who([("저녁에", 0, 400, "a"), ("우산", 400, 800, "a"), ("갖고", 800, 1200, "a"), ("나가요?", 1200, 1700, "b"), ("네.", 1700, 1900, "b")]) == ["a", "a", "a", "a", "b"]  # 한 낱말 일찍 바뀜
assert who([("그래서", 0, 400, "a"), ("갔는데", 400, 800, "a"), ("왜", 1100, 1300, "b")]) == ["a", "a", "b"]  # 0.3초 쉬었다
assert who([("괜찮아요", 0, 600, "a"), ("네", 600, 700, "b"), ("그럼", 700, 900, "b")]) == ["a", "b", "b"]
assert who([("어", 0, 100, "None"), ("그게", 100, 500, "a"), ("맞아.", 500, 900, "a")]) == ["a"] * 3 and who([("응", 5, 5, "None")]) == ["None"] and A.one_voice([]) == []

# 실패: 소리는 그래도 지우고, 권한이 없으면 다시 해 보지 않으며, 계정 번호를 글에 넣지 않는다
for key, code, again in (("fail", "ai_unavailable", True), ("deny", "server_setup", False)):
    how[key] = True
    try:
        A.words(sound)
        raise SystemExit("멈췄어야 한다")
    except G.Stop as e:
        assert (e.code, e.again) == (code, again) and "1234" not in str(e) and not files, (key, e.code, str(e))
    how[key] = False
assert spent[1:] == [("amazon-transcribe", {"audio_ms": None}, False)] and hits[-2][0] == "DeleteTranscriptionJob", (spent, hits)  # 실패한 받아쓰기도 적고 AWS에서 지운다

# 소리를 올리는 권한만 없을 때. boto3가 오류를 감싸서 이름이 다르게 온다. 영상 탓으로 보고 세 번 해 본 뒤 실패로 남기면 안 된다
how["s3"] = True
try:
    A.words(sound)
    raise SystemExit("멈췄어야 한다")
except G.Stop as e:
    assert (e.code, e.again) == ("server_setup", False) and "1234" not in str(e), str(e)
how["s3"] = False
# 받아쓴 글을 받다가 잠깐 끊기거나, 시작하라는 말이 두 번 가도 돈을 내고 처음부터 다시 하지 않는다
rest, A.time.sleep = A.time.sleep, lambda _: None
for key, value in (("gone", 2), ("twice", "first")):
    hits.clear()
    how[key] = value
    assert A.words(sound) == words and not files and [h for h, _ in hits].count("GetTranscriptionJob") == 1, (key, hits)
    how[key] = False
A.time.sleep = rest

# 빠른 첫 자막: 같은 소리를 TranscribeAudio로도 보내서 먼저 온 답을 넘긴다. 마지막 글은 어느 때나 지금 방식의 것이다
def race(mode: str, sound: Path = sound) -> tuple[list, str]:
    """(빠른 답으로 넘어온 것들, 찍힌 말). 제대로 받아쓴 글이 지금과 같은지도 본다"""
    got, note = [], io.StringIO()
    hits.clear(), spent.clear(), early.clear(), full.clear()
    how["soon"] = mode
    with contextlib.redirect_stdout(note):
        assert A.words(sound, lambda words: (got.append(words), early.set())) == words and not files
        full.set()
        for one in [t for t in threading.enumerate() if t.name == "quick"]:  # 늦게 온 빠른 답까지 기다린다
            one.join(20)
    how["soon"] = "ok"
    return got, note.getvalue()


got, note = race("ok")
body = next(b for h, b in hits if h == "TranscribeAudio")
assert got == [[{"text": "안녕하세요.", "startMs": 500, "endMs": 900, "speaker": "1-spk_0"}, {"text": "네가", "startMs": 2000, "endMs": 2400, "speaker": "1-spk_1"}, {"text": "이겼노.", "startMs": 2400, "endMs": 2800, "speaker": "1-spk_1"}]] and not note
with wave.open(io.BytesIO(base64.b64decode(body["Media"].pop("MediaBytes")))) as w:
    assert (w.getframerate(), w.getnchannels()) == (16000, 1) and w.readframes(96000) == sound.read_bytes()
assert body == {"Media": {}, "Language": "ko", "ShowSpeakerLabels": True, "MaxSpeakerLabels": 10}, body
assert sorted(spent) == [("amazon-transcribe", {"audio_ms": 6000}, True), ("amazon-transcribe-sync", {"audio_ms": 6000}, True)]
for mode, paid, said in (("deny", False, "AccessDeniedException"), ("odd", True, "KeyError"), ("late", True, "")):  # 권한이 없거나, 답의 모양이 다르거나, 늦으면 지금과 똑같다
    got, note = race(mode)
    assert got == [] and said in note and "1234" not in note, (mode, got, note)
    assert [m for m, *_ in spent].count("amazon-transcribe-sync") == paid and ("amazon-transcribe", {"audio_ms": 6000}, True) in spent, (mode, spent)
# 1시간이 넘거나 0.5초가 안 되는 소리는 이 방식이 받지 않아 보내지 않는다. 13분 39초가 넘으면 S3에 올려 둔 것을 읽게 한다
size, keep = A.SOON_BYTES, A.SOON_MS
for A.SOON_MS in ((500, 5999), (6001, 3_600_000)):
    assert race("late") == ([], "") and [h for h, _ in hits] == ["StartTranscriptionJob", "GetTranscriptionJob", "DeleteTranscriptionJob"], hits
A.SOON_MS, A.SOON_BYTES = keep, 96000
assert len(race("ok")[0]) == 1 and next(b for h, b in hits if h == "TranscribeAudio")["Media"] == next(b for h, b in hits if h == "StartTranscriptionJob")["Media"]
A.SOON_BYTES = size
# 켜고 끄기(captions.sh on quick=…): 안 적으면 지금과 같다. 꺼졌거나 정한 길이보다 길면 보내지 않아 돈도 안 든다. 잘못 적은 것은 돈이 안 드는 쪽이다
hour = A.SOON_MS[1]
for said, most in ((None, hour), ("", hour), ("on", hour), (" ON ", hour), ("15", 900_000), ("1", 60_000), ("60", hour), ("9999", hour), ("0", 0), ("off", 0), ("Off", 0), ("false", 0), ("no", 0), ("15분", 0), ("-15", 0), ("1.5", 0), ("99999", 0), ("１５", 0)):
    with patch.dict(os.environ, {} if said is None else {A.QUICK: said}):
        if said is None:
            os.environ.pop(A.QUICK, None)
        assert A.quick_most() == most, (said, A.quick_most())
with patch.dict(os.environ, {A.QUICK: "off"}):
    assert race("late") == ([], "") and [h for h, _ in hits] == ["StartTranscriptionJob", "GetTranscriptionJob", "DeleteTranscriptionJob"], hits
    assert spent == [("amazon-transcribe", {"audio_ms": 6000}, True)], spent
with patch.object(A, "quick_most", return_value=5999):
    assert race("late") == ([], "") and "TranscribeAudio" not in [h for h, _ in hits], hits
with patch.object(A, "quick_most", return_value=6000):  # 딱 그 길이까지는 쓴다
    assert len(race("ok")[0]) == 1
turn_on = (Path(__file__).parents[3] / "infra/captions/captions.sh").read_text("utf-8")  # 적은 값이 서버의 프로그램까지 간다
assert A.QUICK + "=${QUICK#quick=}" in turn_on and f" {A.QUICK} CAPTION_AI=bedrock" in turn_on and f"-e {A.QUICK}" in turn_on

real = A.client


class Stuck:  # 올린 소리를 지우지 못하는 S3
    def __init__(self, s3):
        self.s3 = s3

    def __getattr__(self, name):
        return getattr(self.s3, name)

    def delete_object(self, **_):
        raise OSError("지우지 못함")


A.client = lambda name: Stuck(real(name)) if name == "s3" else real(name)
assert A.words(sound) == words  # 받은 글은 그대로 쓴다
A.client = real
files.clear()

# 확률 묻기: 구글과 같은 모양으로 돌려주고, 소리는 보내지 않고, 들어야 아는 질문은 고르게 둔다. 틀은 질문이 달라도 같다
hits.clear()
ask = {"model": Q.SHARP, "input": [{"type": "text", "text": "x"}, {"type": "image", "data": "AAAA", "mime_type": "image/png"}, Q._clip(sound, 0, 1000)],
       "questions": {"see": {"type": "noul", "instructions": "Seen?"}, "col": {"type": "choice", "instructions": "Where?", "criteria": {"c1": "left", "c2": "right"}}, "voice": {"type": "choice", "instructions": "Whose?", "criteria": {"man": "", "woman": ""}}}}  # fmt: skip
got = Q.send(ask, "", 0)["reply"]
assert got["answers"] == {"see": {"noul": 0.9}, "col": {"probabilities": {"c1": 0.8, "c2": 0.2}}, "voice": {"probabilities": {"man": 0.5, "woman": 0.5}}} and got["usage"]["total_tokens"] == 110, got
sent = hits[0][1]["messages"][0]["content"]
assert [p["type"] for p in sent] == ["text", "image", "text"] and "No sound is attached" in sent[-1]["text"] and "[voice]" not in sent[-1]["text"] and "global.anthropic.claude-haiku-5-5" in hits[0][0]
assert hits[0][1]["output_config"]["format"]["schema"] == A.SHAPE
for key, value in (("drop", True), ("stop", "refusal"), ("stop", "max_tokens"), ("deny", True)):  # 빠졌거나 잘렸거나 거절한 답은 쓰지 않는다
    before, how[key] = how[key], value
    assert "error" in Q.send(ask, "", 0), key
    how[key] = before
# Claude가 붐빌 때: 잠깐이면 그사이의 몇 줄만 잃고, 길면 단계가 꺼지기 전에 그만 묻는다. 권한은 열리자마자 다시 쓴다. 시간은 흉내 시계로 센다
clock, real = [0.0], A.client
tick = lambda sec: clock.__setitem__(0, clock[0] + sec)  # noqa: E731


class Claude:  # until초까지 막힌다. 한 번 막힐 때마다 cost초를 쓴다
    def __init__(self, code, until, cost):
        self.code, self.until, self.cost, self.asked = code, until, cost, 0

    def invoke_model(self, **_):
        self.asked += 1
        if clock[0] < self.until:
            tick(self.cost)
            raise ClientError({"Error": {"Code": self.code}}, "InvokeModel")
        tick(2)
        return {"body": io.BytesIO(json.dumps({"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"answers": [{"question": "see", "option": "true", "percent": 90}]}'}]}).encode())}


def lines(claude, count=80):
    """말하는 사람이 80번 바뀌는 영상 한 편 → (답을 받은 줄 수, 걸린 시간(초))"""
    clock[0], A.client, A.closed_until = 0.0, lambda *_: claude, 0.0
    return sum("reply" in Q.send(ask | {"questions": {"see": ask["questions"]["see"]}}, "", 0) for _ in range(count)), clock[0]


A.time = SimpleNamespace(time=lambda: clock[0], monotonic=lambda: clock[0], perf_counter=lambda: clock[0], sleep=tick)
os.environ["CAPTION_UNTIL"] = str(J.PATIENCE - J.SPARE)  # caption_job.py가 단계마다 넘기는 값
assert lines(Claude("ThrottlingException", 20, 7.5)) == (77, 22.5 + 77 * 2)  # 20초만 붐비면 3줄만 잃는다
assert lines(Claude("ThrottlingException", 300, 7.5)) == (40, 300 + 40 * 2)  # 5분을 붐벼도 풀린 뒤의 40줄은 받는다
got, took = lines(Claude("ThrottlingException", 1e9, 7.5))
assert got == 0 and took < J.PATIENCE - J.SPARE + 10, took  # 내내 붐비면 10분이 되기 전에 끝나서 노래 표시가 남는다
assert lines(Claude("ExpiredTokenException", 1, 0.5)) == (78, 1 + 78 * 2)  # 서버의 임시 권한이 바뀌는 잠깐은 거절로 보지 않는다
got, took = lines(Claude("", 0, 0), 400)
assert got > 250 and took < J.PATIENCE - J.SPARE + 10, (got, took)  # 줄이 아주 많아도 받은 것까지는 남는다
late = Claude("AccessDeniedException", 1, 0.5)  # 1초 뒤에 권한이 열린다
assert lines(late) == (0, 0.5) and late.asked == 1  # 권한이 없으면 한 번만 거절당하고 그 단계에서는 더 묻지 않는다
tick(A.HOLD)
os.environ["CAPTION_UNTIL"] = "1e9"
see = ask | {"questions": {"see": ask["questions"]["see"]}}
assert "reply" in Q.send(see, "", 0) and not A.shut()  # 시간이 지나면 저절로 다시 물어, 그사이 열렸으면 답을 받는다
made, got = [], {"asked": 0, "tokens": 0, "errors": []}
late, clock[0], A.closed_until = Claude("AccessDeniedException", 1e9, 0.5), 0.0, 0.0
A.client = lambda *_: late
answers = M.sender("", got)(M.Later(((i,) for i in range(10)), lambda i: made.append(i) or see))
assert answers == [None] * 10 and made == [0] and late.asked == 1 and got["errors"] == ["AWS: AccessDeniedException"] + [A.SHUT] * 9, (answers, made, got)  # 묻지 않을 화면은 영상에서 꺼내지 않는다
A.closed_until = 0.0
del os.environ["CAPTION_UNTIL"]
assert lines(Claude("", 0, 0), 400)[0] == 400  # 단계 밖에서는 시간을 재지 않는다
A.time, A.client = time, real


# 연결이 늦거나 답이 조금씩 와서 boto3의 시간 제한에 안 걸려도, 단계가 꺼지기 15초 전에는 그만 기다린다
assert A.LAST <= J.SPARE - 15
slow, last = lambda **_: time.sleep(3) or {"body": io.BytesIO(b"{}")}, A.LAST
A.client, A.LAST, os.environ["CAPTION_UNTIL"] = (lambda *_: SimpleNamespace(invoke_model=slow)), 0.2, str(time.time() + 0.2)
begin = time.time()
assert Q.send(ask, "", 0)["error"] == "AWS: TimeoutError" and time.time() - begin < 1.5
del os.environ["CAPTION_UNTIL"]
A.client, A.LAST = real, last


class Silent:  # 답이 안 오거나 연결이 닫히는 AWS
    def __init__(self, e):
        self.e = e

    def __getattr__(self, _):
        def ask(**_):
            raise self.e

        return ask


from botocore.exceptions import ConnectionClosedError, ReadTimeoutError  # noqa: E402

from dialogue import translate  # noqa: E402

for e in (ReadTimeoutError(endpoint_url="x"), ConnectionClosedError(endpoint_url="x")):  # 이 오류들은 response가 있지만 None이다
    A.client = lambda *_, e=e: Silent(e)
    new, done, bad = translate([{"startMs": 0, "endMs": 2000, "cueType": "dialogue", "text": "I saw a cat"}], lambda body, check, i: A.write(body, check)["reply"])
    assert (new[0]["text"], done, bad) == ("I saw a cat", 0, [f"AWS: {type(e).__name__}"]), (new, bad)  # 그 묶음만 원래 말로 남고, 단계는 죽지 않는다
    A.tidy("받아쓸 때 올린 소리를", lambda e=e: Silent(e).delete_object())  # 지우지 못했다고 다 받은 글을 버리지 않는다
    assert A.stop(e).again
A.client = real
for said, right in (('{"answers": [{"question": "[see]", "option": "- true", "percent": 70}]}', True), ("[]", False), ('{"answers": [{"question": "see"}]}', False), ('{"answers": [{"question": "see", "option": "true", "percent": "70"}]}', False)):
    how["said"] = said  # 이름을 꾸며 적은 것은 읽고, 모양이 틀린 답은 그 줄만 건너뛴다
    got = Q.send(ask | {"questions": {"see": ask["questions"]["see"]}}, "", 0)
    assert (got.get("reply", {}).get("answers") == {"see": {"noul": 0.7}}) == right and ("error" in got) != right, (said, got)
how["said"] = None

# 켜기 전에 보기: 대사에 쓰는 권한이 없으면 멈추고, Claude만 막혔으면 알리고 이어 간다


def check() -> str:
    note = io.StringIO()
    with contextlib.redirect_stdout(note):
        A.ready()
    return note.getvalue()


assert check().count(": 돼요") == 3 and not files
how["soon"] = "deny"  # 서버에 새 권한을 아직 안 줬다. 켜는 것을 막지 않는다
assert "빠른 첫 자막(TranscribeAudio): 안 돼요(AccessDeniedException)" in check()
how["soon"] = "ok"
for said, line in (("on", "돼요. 60분까지인 영상에 써요"), ("15", "돼요. 15분까지인 영상에 써요"), ("off", "껐어요(CAPTION_QUICK=off)"), ("15분", "껐어요(CAPTION_QUICK=15분)")):  # 켜는 사람이 어떻게 읽혔는지 본다
    hits.clear()
    with patch.dict(os.environ, {A.QUICK: said}):
        assert f"빠른 첫 자막(TranscribeAudio): {line}" in check() and ("TranscribeAudio" in [h for h, _ in hits]) == line.startswith("돼요"), (said, hits)
how["s3"] = True
try:
    check()
    raise SystemExit("멈췄어야 한다")
except SystemExit as e:
    assert "AccessDenied captions.sh allow-bedrock" in str(e) and "1234" not in str(e), e
how["s3"] = False
how["deny"] = "claude"
assert "이름표와 번역(Claude): 안 돼요(AWS: AccessDeniedException)" in check() and A.shut()
how["deny"] = False
assert check().count(": 돼요") == 3  # 조금 전에 거절됐어도 지금 되는지 다시 묻는다
assert Q.rest() == 0 and G.read_key() == ""

# 효과음: 구글 없이도 벨과 비를 내고, 끊겨 울린 벨은 한 줄이다
p = np.zeros((1500, len(S.GROUPS)))
p[50:80, S.GROUPS.index("phone")] = p[120:150, S.GROUPS.index("phone")] = 0.5
p[1000:1100, S.GROUPS.index("rain")] = 0.6
track = {"cues": []}
S.add(track, p, Q.rule_of(None))
assert [(c["text"], c["startMs"], c["endMs"]) for c in track["cues"]] == [("벨 소리", 2000, 6000), ("빗소리", 40000, 44000)], track
p[:] = 0
for i in range(5):
    p[100 + 75 * i : 105 + 75 * i, S.GROUPS.index("alarm")] = 0.2
assert [(r["text"], r["startMs"], r["endMs"]) for r in O.sounds(p)] == [("삐 소리", 4000, 8000)]
# 게임의 흐느낌은 여기서도 더 뚜렷할 때만 낸다. 서버에서 도는 길은 이쪽이다
p[:] = 0
p[50:80, S.GROUPS.index("cry")] = 0.34
assert [[r["text"] for r in S.add({"cues": []}, p, Q.rule_of(c))] for c in ("드라마", "게임")] == [["흐느끼는 소리"], []]

# 다듬는 단계마다 그만 물을 때를 넘기고, 단계가 꺼져 반쪽만 적힌 비용 줄이 있어도 자막을 버리지 않는다
until, run, out = [], J.subprocess.run, Path(folder.name, "cut.json")


def cut(_, env, timeout, **__):
    until.append(float(env["CAPTION_UNTIL"]) - time.time() - timeout)
    Path(env["CAPTION_SPENT"]).write_text('["claude", null, false]\n["cla', encoding="utf-8")
    raise J.subprocess.TimeoutExpired("x", timeout)


J.subprocess.run, before = cut, len(spent)
with contextlib.redirect_stdout(io.StringIO()):
    J.polish(Path(folder.name, "x.mp4"), out)
    J.subprocess.run = lambda *_, **__: SimpleNamespace(returncode=0, stdout="", stderr="")
    J.steps(Path(folder.name, "x.mp4"), out, [["speaker_spot.py"]])  # 얼굴 자리는 따로 돌린다. 앞에서 적은 비용을 또 적지 않는다
J.subprocess.run = run
assert len(until) == 6 and all(-J.SPARE - 5 < u <= -J.SPARE for u in until) and spent[before:] == [("claude", None, False)], (until, spent)

# 대사를 기다리는 동안 소리를 미리 듣는다. 첫 자막은 기다리지 않고, 다듬기는 기다린다. 받아쓰기가 실패하면 끄고, 효과음을 안 내는 영상에서는 듣지 않는다
class Hears:
    def __init__(self, words, **_):
        events.append(Path(words[4]).name + " " + words[5])
        self.returncode = None
        assert Path(words[6]) == Path(job[0]["sound"])

    def wait(self, _=None):
        self.returncode = 0 if self.returncode is None else self.returncode
        events.append("기다림")

    def kill(self):
        events.append("끔")


def part(category, meal=False, fail=False) -> list[str]:
    def make(x):
        job[:] = [x]
        J.D.SOUNDS(Path(x["sound"]), "", category=category)
        if fail:
            raise G.Stop("x", "ai_unavailable", again=True)
        Path(x["out"]).write_text('{"cues": []}', encoding="utf-8")

    events.clear()
    with patch.object(J.subprocess, "Popen", Hears), patch.object(J.D, "make", make), patch.object(J.V, "swift", lambda *_, **__: {"rows": [], "errors": [], "meal": meal}), patch.multiple(J, polish=lambda *_: events.append("다듬기"), steps=lambda *_: None):
        got = J.run(Path(folder.name, "x.mp4"), "x", category, first=lambda _: events.append("첫 자막"))
    assert ("error" in got) == fail, got
    return [*events]


job, events = [], []
assert part("드라마") == ["sure_sfx.py --hear", "첫 자막", "기다림", "다듬기", "끔", "기다림"], events
assert part("드라마", fail=True) == ["sure_sfx.py --hear", "끔", "기다림"], events
assert part("요리") == part("드라마", meal=True) == ["첫 자막", "다듬기"], events

# 끝까지: 영상 하나를 처음 자막과 다듬은 자막까지 만든다. 다듬기는 다른 프로세스라 구글로 새는 곳이 있으면 키가 없어 드러난다
if "--quick" not in sys.argv:
    import av

    video = Path(folder.name, "film.mp4")
    with av.open(str(video), "w") as box:
        v, a = box.add_stream("mpeg4", 10), box.add_stream("aac", 16000)
        v.width, v.height, v.pix_fmt = 320, 180, "yuv420p"
        for i in range(60):
            box.mux(v.encode(av.VideoFrame.from_ndarray(np.full((180, 320, 3), i * 4, "uint8"), "rgb24")))
        f = av.AudioFrame.from_ndarray(np.frombuffer(sound.read_bytes(), "<i2").reshape(1, -1), "s16", "mono")
        f.sample_rate = 16000
        box.mux(a.encode(f))
        box.mux(v.encode())
        box.mux(a.encode())
    import dialect

    assert dialect.is_local(words)  # 사투리 영상이다. 그래도 소리를 들어야 하는 단계는 부르지 않는다
    first, better, note = [], [], io.StringIO()
    hits.clear(), spent.clear(), early.clear(), full.clear()
    with contextlib.redirect_stdout(note):
        got = J.run(video, "v_1", None, first=lambda track: (first.append(track), early.set()), better=better.append, log=lambda *row: spent.append(row))
    full.set()
    claude = [(model, usage["total_tokens"], ok) for model, usage, ok in spent if model == A.MODEL]  # 다듬기는 다른 프로세스에서 묻지만 비용은 빠짐없이 적는다
    assert claude == [(A.MODEL, 110, True)] * sum("invoke" in h for h, _ in hits) and claude and {m for m, *_ in spent[:2]} == {"amazon-transcribe", "amazon-transcribe-sync"}, (spent, hits)
    ran = re.findall(r"^(\w+\.py)", note.getvalue(), re.M)
    assert ran == ["sure_sfx.py", "music_bars.py", "boil_sfx.py", "clap_beats.py", "word_motion.py", "dialogue.py", "speaker_spot.py"] and "Traceback" not in note.getvalue(), note.getvalue()
    said = [c["text"] for c in got["track"]["cues"] if c["cueType"] == "dialogue"]
    plain = lambda track: [{k: v for k, v in c.items() if k != "near"} for c in track["cues"]]  # noqa: E731
    assert len(better) == 1 and plain(better[0]) == plain(got["track"]) != plain(first[1])  # 얼굴 자리 말고는 먼저 보여 준 다듬은 자막과 같다
    assert [c["text"] for c in first[0]["cues"]] == ["안녕하세요.", "네가 이겼노."] and W.SOON is None and {*first[0]["cues"][0]} == {*first[1]["cues"][0]}, first  # 빠른 자막이 먼저, 같은 모양으로 온다
    assert len(first) == 2 and any("안녕하세요" in t for t in said) and any("날씨가" in t for t in said) and not any("weather" in t for t in said), (got, first)
    assert not files
server.shutdown()
folder.cleanup()
print("모두 맞음")
