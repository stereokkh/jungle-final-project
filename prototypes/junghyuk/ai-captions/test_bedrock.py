"""bedrock.py와 own_sfx.py 시험. AWS 대신 이 PC에 띄운 흉내 서버에 보낸다. boto3가 요청을 진짜와 똑같이 만들어 모양이 틀리면 여기서 걸린다."""

import json
import os
import re
import sys
import tempfile
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
how, hits, files = {"deny": False, "fail": False, "stop": "end_turn", "drop": False}, [], {}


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
        files[self.path.split("?")[0]] = self.body()
        self.reply(200, ETag='"x"')

    def do_DELETE(self):
        files.pop(self.path.split("?")[0])
        self.reply(204)

    def do_GET(self):
        at = lambda a, b, text, who: {"type": "pronunciation", "start_time": str(a), "end_time": str(b), "speaker_label": who, "alternatives": [{"content": text, "confidence": "0.9"}]}  # noqa: E731
        dot = {"type": "punctuation", "alternatives": [{"content": ".", "confidence": "0.0"}]}
        items = [at(0.5, 0.9, "안녕하세요", "spk_0"), dot, at(2.0, 2.4, "니가", "spk_1"), at(2.4, 2.8, "이겼노", "spk_1"), dot, at(3.5, 3.9, "Nice", "spk_0"), at(3.9, 4.3, "weather", "spk_0"), at(4.3, 4.8, "today", "spk_0"), dot]
        self.reply(200, json.dumps({"results": {"transcripts": [], "items": items}}).encode())

    def do_POST(self):
        body, job = json.loads(self.body()), self.headers.get("X-Amz-Target", "").split(".")[-1]
        hits.append((job or self.path, body))
        if how["deny"]:
            return self.reply(400 if job else 403, json.dumps({"__type": "AccessDeniedException", "message": "arn:aws:iam::123456789012:role/x"}).encode(), x_amzn_ErrorType="AccessDeniedException")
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
        out = {"content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": json.dumps(got, ensure_ascii=False)}], "stop_reason": how["stop"], "usage": {"input_tokens": 100, "output_tokens": 10}}
        self.reply(200, json.dumps(out, ensure_ascii=False).encode())

    def log_message(self, *a):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Aws)
port = server.server_port
threading.Thread(target=server.serve_forever, daemon=True).start()
folder = tempfile.TemporaryDirectory()
for name in ("AWS_PROFILE", "AWS_SESSION_TOKEN", "GEMINI_API_KEY", "HTTP_PROXY", "HTTPS_PROXY"):
    os.environ.pop(name, None)
os.environ |= {"CAPTION_AI": "bedrock", "AWS_ENDPOINT_URL": f"http://127.0.0.1:{port}", "AWS_ACCESS_KEY_ID": "test", "AWS_SECRET_ACCESS_KEY": "test", "AWS_REGION": "ap-northeast-2",
               "AWS_CONFIG_FILE": os.devnull, "AWS_SHARED_CREDENTIALS_FILE": os.devnull, "MEDIA_BUCKET": "bucket", "CAPTION_DATA": folder.name}  # fmt: skip

import numpy as np  # noqa: E402

import bedrock as A  # noqa: E402
import caption_job as J  # noqa: E402
import own_sfx as O  # noqa: E402
import sure_sfx as S  # noqa: E402

G, Q = A.G, J.V.Q
A.POLL = 0
G.DATA.mkdir()
spent = []
G.log = lambda model, usage, ok: spent.append((model, usage, ok))
sound = Path(folder.name, "a.pcm")
sound.write_bytes((np.sin(np.arange(16000 * 6) / 8) * 3000).astype("<i2").tobytes())

# 받아쓰기: 부호는 앞 단어에 붙고, 사람 번호와 시각이 남고, 올린 소리는 지운다
words = A.words(sound)
assert [w["text"] for w in words] == ["안녕하세요.", "니가", "이겼노.", "Nice", "weather", "today."] and words[1] == {"text": "니가", "startMs": 2000, "endMs": 2400, "speaker": "1-spk_1"}, words
start = hits[0][1]
assert hits[0][0] == "StartTranscriptionJob" and start["LanguageCode"] == "ko-KR" and start["Media"]["MediaFileUri"].startswith("s3://bucket/captions-tmp/") and not files
assert [h for h, _ in hits] == ["StartTranscriptionJob", "GetTranscriptionJob", "DeleteTranscriptionJob"] and spent == [("amazon-transcribe", {"audio_ms": 6000}, True)]
A.save_wav(sound, Path(folder.name, "a.wav"))
with wave.open(str(Path(folder.name, "a.wav"))) as w:
    assert (w.getframerate(), w.getnchannels(), w.getnframes()) == (16000, 1, 96000) and w.readframes(96000) == sound.read_bytes()

# 실패: 소리는 그래도 지우고, 권한이 없으면 다시 해 보지 않으며, 계정 번호를 글에 넣지 않는다
for key, code, again in (("fail", "ai_unavailable", True), ("deny", "server_setup", False)):
    how[key] = True
    try:
        A.words(sound)
        raise SystemExit("멈췄어야 한다")
    except G.Stop as e:
        assert (e.code, e.again) == (code, again) and "1234" not in str(e) and not files, (key, e.code, str(e))
    how[key] = False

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
    import contextlib
    import io

    import dialect

    assert dialect.is_local(words)  # 사투리 영상이다. 그래도 소리를 들어야 하는 단계는 부르지 않는다
    first, note = [], io.StringIO()
    with contextlib.redirect_stdout(note):
        got = J.run(video, "v_1", None, first=first.append)
    ran = re.findall(r"^(\w+\.py)", note.getvalue(), re.M)
    assert ran == ["sure_sfx.py", "music_bars.py", "clap_beats.py", "word_motion.py", "dialogue.py"] and "Traceback" not in note.getvalue(), note.getvalue()
    said = [c["text"] for c in got["track"]["cues"] if c["cueType"] == "dialogue"]
    assert len(first) == 1 and any("안녕하세요" in t for t in said) and any("날씨가" in t for t in said) and not any("weather" in t for t in said), (got, first)
    assert not files
server.shutdown()
folder.cleanup()
print("모두 맞음")
