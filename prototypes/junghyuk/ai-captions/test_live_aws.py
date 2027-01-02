"""AWS에 보내지 않는 시험. 이 PC에 띄운 흉내 서버와 이어 본다. python test_live_aws.py"""

import json
import os
import socket
import ssl
import sys
import threading
import time
import zlib
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
os.environ |= {"CAPTION_AI": "bedrock", "AWS_REGION": "ap-northeast-2", "AWS_ACCESS_KEY_ID": "test", "AWS_SECRET_ACCESS_KEY": "test", "AWS_SESSION_TOKEN": "test/+="}
from botocore.eventstream import EventStreamBuffer  # noqa: E402

import live_aws as L  # noqa: E402
import live_talk as T  # noqa: E402


class Fake(socket.socket):  # 아직 안 온 것을 암호화 소켓처럼 알린다
    def recv(self, n):
        try:
            return super().recv(n)
        except BlockingIOError:
            raise ssl.SSLWantReadError from None


def event(heads: dict, body: dict) -> bytes:
    """AWS가 보내는 묶음. 웹소켓 조각 하나에 넣는다"""
    head = b"".join(bytes([len(k)]) + k.encode() + b"\x07" + len(v).to_bytes(2, "big") + v.encode() for k, v in heads.items())
    data = json.dumps(body, ensure_ascii=False).encode()
    front = (16 + len(head) + len(data)).to_bytes(4, "big") + len(head).to_bytes(4, "big")
    out = front + zlib.crc32(front).to_bytes(4, "big") + head + data
    out += zlib.crc32(out).to_bytes(4, "big")
    return b"\x82" + (bytes([len(out)]) if len(out) < 126 else b"\x7e" + len(out).to_bytes(2, "big")) + out


def say(name: str, text: str, start: float, end: float, partial: bool) -> bytes:
    row = {"ResultId": name, "StartTime": start, "EndTime": end, "IsPartial": partial, "Alternatives": [{"Transcript": text, "Items": [{"Content": text.rstrip(".?"), "StartTime": start, "EndTime": end, "Type": "pronunciation"}, {"Content": ".", "StartTime": end, "EndTime": end, "Type": "punctuation"}]}]}
    return event({":message-type": "event", ":event-type": "TranscriptEvent"}, {"Transcript": {"Results": [row]}})


door = socket.create_server(("127.0.0.1", 0))
asked, heard, how = [], [], {"deny": False, "error": False, "cut": False}


def serve(sock: socket.socket) -> None:
    flow, sound, step = sock.makefile("rb"), 0, 0
    asked.append(flow.readline().decode())
    while flow.readline().strip():
        pass
    if how["deny"]:
        sock.sendall(b"HTTP/1.1 403 Forbidden\r\n\r\n{\"Message\":\"arn:aws:iam::123456789012:user/x\"}")
        return sock.close()
    sock.sendall(b"HTTP/1.1 101 Switching Protocols\r\n\r\n")
    events = EventStreamBuffer()
    while first := flow.read(1):
        n = flow.read(1)[0] & 127
        n = int.from_bytes(flow.read(2), "big") if n == 126 else n
        mask, data = flow.read(4), flow.read(n)
        if first[0] & 15 == 8:
            return sock.close()
        events.add_data(bytes(x ^ mask[i % 4] for i, x in enumerate(data)))  # 검사값이 틀리면 여기서 오류가 난다
        for e in events:
            assert e.headers == L.HEADS, e.headers
            if not e.payload:  # 소리가 끝남: 마지막 글과 닫는 인사를 한꺼번에 보낸다
                heard.append(sound)
                sock.sendall(say("b", "잘 지냈어?", 1.2, 1.9, False) + b"\x88\x02\x03\xe8")
                return sock.close()
            sound += len(e.payload)
        if step == 0 and sound >= 16000:
            step = 1
            if how["error"]:
                sock.sendall(event({":message-type": "exception", ":exception-type": "LimitExceededException"}, {"Message": "x"}))
                sock.shutdown(socket.SHUT_WR)  # 말을 다 보내고 닫는다
                flow.read()
                return sock.close()
            sock.sendall(say("a", "안녕", 0.2, 0.5, True))
            if how["cut"]:
                how["cut"] = False
                heard.append(sound)
                return sock.close()
        elif step == 1 and sound >= 28000:
            step = 2
            sock.sendall(say("a", "안녕하세요.", 0.2, 0.9, False) + say("b", "잘 지냈", 1.2, 1.5, True))


def accept() -> None:
    while True:
        threading.Thread(target=serve, args=(door.accept()[0],), daemon=True).start()


def dial(host: str, port: int) -> Fake:
    assert (host, port) == ("transcribestreaming.ap-northeast-2.amazonaws.com", 8443)
    return Fake(fileno=socket.create_connection(door.getsockname()).detach())


threading.Thread(target=accept, daemon=True).start()
L.dial, T.LAST = dial, 0.5
import quick_sfx as Q  # noqa: E402
assert "google.invalid" in L.A.G.URL and Q.HOST == T.HOST == "google.invalid"  # AWS를 켜면 구글로 가는 길이 없다


def go(seconds: float = 2.0) -> tuple[list[str], list[dict], dict]:
    shown, told = [], []

    def blocks():
        for i in range(round(seconds * 10)):
            time.sleep(0.02)
            yield b"" if i == 3 else b"\x01\x00" * 1600  # 소리가 없는 차례가 끼어도 받아쓰기가 끝나지 않아야 한다

    count = T.run(blocks(), shown.append, lambda _, base, m: told.append(m))
    return [s["text"] for s in shown if s["final"]], told, count


texts, told, count = go()
assert texts == ["안녕하세요.", "잘 지냈어?"], texts
acts = [(m["voiceActivity"]["type"][9:], m["voiceActivity"]["audioOffset"]) for m in told if "voiceActivity" in m]
assert acts == [("START", "0.2s"), ("END", "0.9s"), ("START", "1.2s"), ("END", "1.9s")], acts
assert not count["broken"] and heard == [19 * 3200], (count, heard)  # 소리가 빠짐없이 갔다
finals = [m["serverContent"]["inputTranscription"]["words"] for m in told if "inputTranscription" in m.get("serverContent", {})]
assert finals == [[("안녕하세요", 0.2, 0.9)], [("잘 지냈어", 1.2, 1.9)]], finals  # 낱말마다 말한 때. 부호는 뺀다
bare = L.AwsLine.__new__(L.AwsLine)
bare.now = None  # 때가 빠진 낱말이 와도 멈추지 않고 그 낱말의 때만 뺀다
(_, one, _) = bare.same({"ResultId": "r", "StartTime": 0, "EndTime": 2, "IsPartial": False, "Alternatives": [{"Transcript": "네 좋아요", "Items": [{"Type": "pronunciation", "Content": "네"}, {"Type": "pronunciation", "Content": "좋아요", "StartTime": 1, "EndTime": 2}]}]})
assert one["serverContent"]["inputTranscription"] == {"text": "네 좋아요", "words": [("좋아요", 1, 2)]}, one
query = parse_qs(urlsplit(asked[0].split()[1]).query)
assert {k: query[k][0] for k in ("language-code", "media-encoding", "sample-rate", "X-Amz-Expires", "X-Amz-Security-Token")} == {
    "language-code": "ko-KR", "media-encoding": "pcm", "sample-rate": "16000", "X-Amz-Expires": "300", "X-Amz-Security-Token": "test/+="}  # fmt: skip
assert "/transcribe/aws4_request" in query["X-Amz-Credential"][0] and query["X-Amz-Signature"]

how["cut"] = True  # 말하는 중에 끊기면 새로 잇고, 들고 있던 소리를 다시 들려준다
texts, _, count = go()
assert len(count["broken"]) == 1 and texts[-1] == "잘 지냈어?" and "안녕하세요." in texts, (texts, count)

how["error"] = True
T.time.sleep, real = (lambda _: None), time.sleep
try:
    T.run((b"\x01\x00" * 1600 for _ in range(4000) if real(0.001) is None), lambda _: None)
    raise SystemExit("거절을 모름")
except T.Closed as e:
    assert "LimitExceededException" in str(e), e
how["deny"] = True
try:
    L.AwsLine()
    raise SystemExit("권한이 없는 것을 모름")
except T.Closed as e:
    assert "403" in str(e) and "123456789012" not in str(e) and "Signature" not in str(e), e
how["deny"] = False

# 권한을 찾지 못하면 대사만 끄고 까닭을 적는다. 켜진 채로 두면 방송이 끝날 때까지 소리가 램에 쌓인다
import contextlib  # noqa: E402
import io  # noqa: E402

import boto3  # noqa: E402

import live_lines  # noqa: E402

boto3.Session.get_credentials, note = (lambda _: None), io.StringIO()
with contextlib.redirect_stdout(note):
    talk = live_lines.Talk()
    talk._run()
talk.feed(b"\0" * 3200)
assert not talk.on and talk.box.empty() and "대사를 멈춤: Closed AWS 권한을 찾지 못함" in note.getvalue(), note.getvalue()
def stop(*_):
    raise L.A.G.Stop("키가 없음", "server_setup", again=False)


T.run, talk = stop, live_lines.Talk()  # SystemExit으로 멈춘 것도 안다
with contextlib.redirect_stdout(note):
    talk._run()
assert not talk.on
print("통과")
