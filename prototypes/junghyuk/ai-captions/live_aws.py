"""라이브 대사를 구글 대신 Amazon Transcribe의 실시간 받아쓰기로 받는다. CAPTION_AI가 bedrock일 때 live_talk.py가 부른다.

boto3에는 실시간 받아쓰기가 없다. 그래서 live_talk.py의 웹소켓 연결을 그대로 쓰고, 주소의 서명과 소리를 싸는 법만 바꿨다.
받은 말은 구글이 보내는 모양으로 바꾼다. 줄을 정하고 끊긴 연결을 잇는 일은 live_talk.py가 똑같이 한다.
서버 역할에 transcribe:StartStreamTranscriptionWebSocket 권한이 있어야 하고, 8443번으로 나갈 수 있어야 한다.

진짜 AWS(시드니)에 소리 세 편을 흘려 보내 끊기지 않고 받았다 (2027-01-01). 서울 리전과 팀 서버, 방송 화면에서는 아직 해 보지 않았다.
문서 (2027-01-01 확인): https://docs.aws.amazon.com/transcribe/latest/dg/streaming-setting-up.html
"""

import json
import os
import zlib
from base64 import b64encode
from urllib.parse import urlsplit

import bedrock as A
from live_talk import Closed, Line, dial

HEADS = {":content-type": "application/octet-stream", ":event-type": "AudioEvent", ":message-type": "event"}
HEAD = b"".join(bytes([len(k)]) + k.encode() + b"\x07" + len(v).to_bytes(2, "big") + v.encode() for k, v in HEADS.items())


def pack(pcm: bytes) -> bytes:
    """소리 한 조각을 AWS의 묶음(event stream)으로 싼다. 빈 조각은 소리가 끝났다는 뜻이다"""
    front = (16 + len(HEAD) + len(pcm)).to_bytes(4, "big") + len(HEAD).to_bytes(4, "big")
    body = front + zlib.crc32(front).to_bytes(4, "big") + HEAD + pcm
    return body + zlib.crc32(body).to_bytes(4, "big")


def address(host: str) -> str:
    """서명한 주소의 길. 5분 동안만 쓸 수 있다. 서명이 들어 있어 기록에 남기지 않는다"""
    import boto3
    from botocore.auth import SigV4QueryAuth
    from botocore.awsrequest import AWSRequest

    who = boto3.Session().get_credentials()
    if who is None:
        raise Closed("AWS 권한을 찾지 못함")  # 서버가 잠깐 답하지 않은 것일 수도 있어서, 다시 잇는 중이면 live_talk.py가 몇 번 더 해 본다
    ask = AWSRequest("GET", f"https://{host}/stream-transcription-websocket", params={"language-code": "ko-KR", "media-encoding": "pcm", "sample-rate": str(A.G.SR)})
    SigV4QueryAuth(who.get_frozen_credentials(), "transcribe", A.REGION, expires=300).add_auth(ask)
    url = urlsplit(ask.url)
    return f"{url.path}?{url.query}"


class AwsLine(Line):
    """Transcribe와 이은 웹소켓 하나"""

    life = 3.5 * 3600  # 4시간에 닫히는 것으로 보고 그 전에 갈아탄다(문서에서 확인하지 못함). 먼저 닫혀도 live_talk.py가 새로 잇는다

    def __init__(self):
        from botocore.eventstream import EventStreamBuffer

        name = f"transcribestreaming.{A.REGION}.amazonaws.com"
        host = f"{name}:8443"
        hello = (f"GET {address(host)} HTTP/1.1", f"Host: {host}", "Upgrade: websocket", "Connection: Upgrade", "Sec-WebSocket-Version: 13",
                 f"Sec-WebSocket-Key: {b64encode(os.urandom(16)).decode()}", "", "")  # fmt: skip
        self.sock, self.got, self.part = dial(name, 8443), b"", b""
        self.box, self.now, self.over, self.events = [], None, False, EventStreamBuffer()  # 꺼내 갈 말, 지금 말의 번호, 소리를 다 보냈는지
        self.sock.sendall("\r\n".join(hello).encode())
        while b"\r\n\r\n" not in self.got:
            data = self.sock.recv(4096)
            if not data:
                raise Closed("연결하는 도중에 끊김")
            self.got += data
        head, self.got = self.got.split(b"\r\n\r\n", 1)
        first = head.split(b"\r\n")[0].decode("latin-1")
        if " 101 " not in first:
            raise Closed(f"연결을 받아 주지 않음: {first}")  # 나머지 글에는 계정 번호가 들어 있을 수 있다

    def sound(self, pcm: bytes) -> None:
        if pcm:  # 빈 조각을 보내면 받아쓰기가 끝난다
            self._frame(2, pack(pcm))

    def finish(self) -> None:
        self._frame(2, pack(b""))
        self.over = True

    def poll(self) -> list[dict]:
        """마지막 글과 닫는 인사가 한꺼번에 올 수 있다. 글을 먼저 주고, 닫힌 것은 다음에 알린다"""
        try:
            super().poll()
        except Closed:
            if not self.over and not self.box:
                raise
        out, self.box = self.box, []
        return out

    def open(self, data: bytes) -> list[dict]:
        self.events.add_data(data)
        for event in self.events:
            if event.headers.get(":message-type") != "event":
                raise Closed(f"AWS가 멈춤: {event.headers.get(':exception-type')}")
            for result in json.loads(event.payload).get("Transcript", {}).get("Results", []):
                self.box += self.same(result)
        return []

    def same(self, result: dict) -> list[dict]:
        """받아쓰기 하나 → 구글이 보내는 모양의 말들

        예: 처음 온 임시 글 "네" → 말을 시작함, 임시 글 "네" / 확정 글 "네." → 확정 글 "네.", 말을 끝냄
        """
        best, out = (result.get("Alternatives") or [{}])[0], []
        told = best.get("Transcript", "").strip()
        words = [(x["Content"], x["StartTime"], x["EndTime"]) for x in best.get("Items") or [] if x.get("Type") == "pronunciation" and None not in (x.get("Content"), x.get("StartTime"), x.get("EndTime"))]  # 낱말마다 말한 때. live_lines.py가 줄을 제때 놓는 데 쓴다. 때가 빠진 낱말 때문에 대사가 멈추지 않게 건너뛴다
        act = lambda kind, at: {"voiceActivity": {"type": f"ACTIVITY_{kind}", "audioOffset": f"{at}s"}}  # noqa: E731
        if not told:
            return []
        if self.now != result["ResultId"]:
            self.now = result["ResultId"]
            out.append(act("START", result["StartTime"]))
        if result["IsPartial"]:
            return [*out, {"serverContent": {"interimInputTranscription": {"text": told, "words": words}}}]
        self.now = None
        return [*out, {"serverContent": {"inputTranscription": {"text": told, "words": words}}}, act("END", result["EndTime"])]
