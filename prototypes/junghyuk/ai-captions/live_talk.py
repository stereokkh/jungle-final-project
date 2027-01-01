"""라이브용 대사 자막. 방송 소리를 실시간 받아쓰기에 계속 흘려 보내고, 글이 오는 대로 내놓는다.
CAPTION_AI가 bedrock이면 Amazon Transcribe(live_aws.py), 아니면 구글이다. 서버는 AWS만 쓴다(captions.sh). 아래의 "구글"은 구글을 쓸 때 잰 것이다.

이 모델은 웹소켓으로만 이어진다. 패키지를 받으면 램이 늘어서, 필요한 만큼만 직접 적었다(RFC 6455).
보내기와 받기를 한 줄기에서 한다. 암호화한 연결 하나를 두 스레드가 함께 쓰면 엉킬 수 있다.
"""

import base64
import json
import os
import re
import socket
import ssl
import sys
import threading
import time
from collections.abc import Callable, Iterable

import gemini as G  # noqa: E402
from transcribe import SIR  # noqa: E402

GAP = re.compile(rf"(?<=[가-힣]) (?={SIR.pattern}(?![가-힣]))")  # "하늘 님"의 빈칸. 올린 영상의 대사와 똑같이 붙인다

HOST = "google.invalid" if os.environ.get("CAPTION_AI") == "bedrock" else "generativelanguage.googleapis.com"  # AWS를 켜면 연결될 수 없는 주소라 구글로 아무것도 가지 않는다
PATH = "/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
MODEL = "gemini-transcribe-live-1"
SETUP = {"setup": {
    "model": f"models/{MODEL}", "generationConfig": {"responseModalities": ["TEXT"]},
    "inputAudioTranscription": {"languageCodes": ["ko-KR"], "mode": "VERBATIM"},
}}  # fmt: skip
CHUNK = G.SR // 10 * 2  # 0.1초씩 보낸다. 문서가 권하는 길이다
WAIT = 10  # 연결하고 준비됐다는 답을 기다리는 가장 긴 시간(초)
LIFE = 580  # 이만큼 보냈으면 새 연결을 미리 열어 둔다(초). 구글은 590초에 닫는다. 일찍 갈아탈수록 뒤의 말을 더 놓쳐서 닫히기 바로 전까지 둔다
MORE = 40  # 새로 이을 자리가 깨끗하지 않으면 이만큼 더 기다린다(초). 그 전에 구글이 닫으면 열어 둔 연결로 바로 잇는다
HOLD = 30  # 말이 끝나지 않을 때 들고 있는 가장 긴 소리(초). 끊기면 이만큼을 새 연결에 다시 들려준다
AGAIN = 4  # 문장을 일찍 낸 뒤 들고 있는 소리(초). 그 문장 뒤의 말만 남긴다
QUIET = 2  # 말이 없을 때 들고 있는 소리(초)
LAST = 8  # 방송이 끝난 뒤 마지막 글을 기다리는 가장 긴 시간(초)


class Closed(G.GeminiError):
    """받아쓰는 쪽이 연결을 닫았다."""


def dial(host: str, port: int) -> ssl.SSLSocket:
    raw = socket.create_connection((host, port), timeout=WAIT)
    raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return ssl.create_default_context().wrap_socket(raw, server_hostname=host)


class Line:
    """웹소켓 연결 하나. 키는 주소가 아니라 머리말에 넣는다. 주소는 오류 글이나 기록에 남기 쉽다."""

    life = LIFE

    def __init__(self, key: str):
        self.sock, self.got, self.part = dial(HOST, 443), b"", b""
        hello = (f"GET {PATH} HTTP/1.1", f"Host: {HOST}", "Upgrade: websocket", "Connection: Upgrade", "Sec-WebSocket-Version: 13",
                 f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}", f"x-goog-api-key: {key}", "", "")  # fmt: skip
        self.sock.sendall("\r\n".join(hello).encode())
        while b"\r\n\r\n" not in self.got:
            data = self.sock.recv(4096)
            if not data:
                raise Closed("연결하는 도중에 끊김")
            self.got += data
        head, self.got = self.got.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise Closed(f"연결을 받아 주지 않음: {(head + b' ' + self.got)[:400].decode('utf-8', 'replace').replace(key, '(키)')}")
        self.send(SETUP)
        until = time.monotonic() + WAIT
        while not any("setupComplete" in m for m in self.poll()):
            if time.monotonic() > until:
                raise Closed("준비됐다는 답이 오지 않음")
            time.sleep(0.01)

    def _frame(self, kind: int, data: bytes) -> None:
        n, mask = len(data), os.urandom(4)
        size = bytes([128 | n]) if n < 126 else b"\xfe" + n.to_bytes(2, "big") if n < 65536 else b"\xff" + n.to_bytes(8, "big")
        # 보내는 쪽은 값을 가려서 보내야 한다. 한 바이트씩 하면 느려서 큰 정수 하나로 보고 한꺼번에 가린다
        hidden = int.from_bytes(data, "big") ^ int.from_bytes((mask * (n // 4 + 1))[:n], "big")
        self.sock.sendall(bytes([128 | kind]) + size + mask + hidden.to_bytes(n, "big"))

    def send(self, message: dict) -> None:
        self._frame(1, json.dumps(message, ensure_ascii=False).encode())

    def sound(self, pcm: bytes) -> None:
        self.send({"realtimeInput": {"audio": {"data": base64.b64encode(pcm).decode(), "mimeType": f"audio/pcm;rate={G.SR}"}}})

    def finish(self) -> None:
        """소리가 끝났다고 알린다"""
        self.send({"realtimeInput": {"audioStreamEnd": True}})

    def open(self, data: bytes) -> list[dict]:
        return [json.loads(data)]

    def poll(self) -> list[dict]:
        """지금까지 도착한 말만 꺼낸다. 기다리지 않는다."""
        self.sock.settimeout(0)
        try:
            while data := self.sock.recv(65536):
                self.got += data
            self.got += b"\x88\x00"  # 인사 없이 끊긴 것도 닫힌 것으로 본다
        except (ssl.SSLWantReadError, BlockingIOError):
            pass
        finally:
            self.sock.settimeout(WAIT)
        out = []
        while len(self.got) >= 2:
            first, n, at = self.got[0], self.got[1] & 127, 2
            if n > 125:
                at += 2 if n == 126 else 8
                if len(self.got) < at:
                    break
                n = int.from_bytes(self.got[2:at], "big")
            if len(self.got) < at + n:
                break
            data, self.got, kind = self.got[at : at + n], self.got[at + n :], first & 15
            if kind == 8:
                raise Closed(f"받아쓰는 쪽이 닫음 {int.from_bytes(data[:2], 'big')} {data[2:].decode('utf-8', 'replace')[:300]}")
            if kind == 9:
                self._frame(10, data)
            elif kind < 3:  # 글(1), 바이트(2), 앞에서 이어지는 조각(0). 셋 다 JSON이 들어 있다
                self.part += data
                if first & 128:
                    out += self.open(self.part)
                    self.part = b""
        return out

    def close(self) -> None:
        try:
            self._frame(8, (1000).to_bytes(2, "big"))
        except OSError:
            pass
        self.sock.close()


def cut(front: str, text: str) -> tuple[str, float]:
    """text에서 front와 가장 비슷한 앞부분을 뺀 나머지와, 그 앞부분이 다른 정도(0은 같음, 1은 모두 다름). 띄어쓰기와 문장 부호는 보지 않는다.

    예: "고맙습니다.", "고맙습니다. 잘 돼?" → ("잘 돼?", 0.0)
    """
    a, at = [c for c in front if c.isalnum()], [i for i, c in enumerate(text) if c.isalnum()]
    row = list(range(len(at) + 1))
    for n, x in enumerate(a, 1):
        new = [n]
        for j, i in enumerate(at, 1):
            new.append(min(row[j] + 1, new[-1] + 1, row[j - 1] + (x != text[i])))
        row = new
    k = max(range(len(row)), key=lambda k: (-row[k], k))
    return (text[at[k] :].strip() if len(at) - k > 1 else ""), row[k] / max(1, len(a))  # 한 글자 차이는 고쳐 적은 것으로 본다


EARLY = True  # 쉬지 않고 말하면 확정 글이 1분 넘게 오지 않는다(뉴스에서 60초). 끝난 문장은 임시 글에서 바로 낸다. 끄면 확정 글만 낸다
ENOUGH = 40  # 아직 내지 않은 글이 이만큼 쌓였을 때만 일찍 낸다. 짧게 주고받는 말은 곧 오는 확정 글이 더 맞다. 드라마 두 벌은 40에서 하나도 바뀌지 않았다
AFTER, STEADY = 6, 2  # 문장 뒤에 글자가 이만큼 더 나오고, 임시 글이 이만큼 잇달아 같을 때 낸다
END = re.compile(r"[.?!…]+(?=\s)")


def rest(gave: str, text: str) -> str:
    """이미 낸 글(gave) 뒤에 이어지는 text의 나머지. 낸 뒤에 앞글이 조금 고쳐져도 낸 글의 끝부분을 근처에서 찾아 맞춘다."""
    a, at = [c for c in gave if c.isalnum()], [i for i, c in enumerate(text) if c.isalnum()]
    if not a:
        return text.strip()
    flat = "".join(text[i] for i in at)
    for n in (10, 6, 4):
        tail, low = "".join(a[-n:]), max(0, len(a) - n - 25)
        spots = [i + n for i in range(low, min(len(flat), len(a) + 25)) if flat.startswith(tail, i)]
        if spots:
            k = min(spots, key=lambda k: abs(k - len(a)))
            break
    else:
        k = min(len(a), len(at))
    return text[at[k] :].strip() if k < len(at) else ""


def fresh(past: str, text: str) -> str:
    """앞에서 낸 글(past)의 끝이 새 임시 글의 앞에 되풀이된 것을 뺀다. 예: "…never came here.", "came here. Here is" → "Here is" """
    a, at = "".join(c for c in past if c.isalnum()), [i for i, c in enumerate(text) if c.isalnum()]
    flat = "".join(text[i] for i in at)
    k = next((k for k in range(min(len(a), len(flat), 40), 3, -1) if a.endswith(flat[:k])), 0)
    return text if not k else text[at[k] :] if k < len(at) else ""


class Reader:
    """구글의 말에서 자막 글을 정한다. 구글은 말 끝을 알리면서도 확정 글을 다음으로 미루거나(left), 아예 보내지 않을 때가 있다."""

    def __init__(self):
        self.shown = self.left = self.gave = ""  # 마지막 임시 글, 다음 확정 글로 미뤄진 글, 확정 글이 오지 않아 대신 낸 임시 글
        self.told, self.same, self.next = "", 0, ""  # 이 말에서 일찍 낸 글 모두, 다음에 낼 문장이 그대로인 횟수, 그 문장
        self.ahead = ""  # 일찍 냈는데 확정 글에는 아직 없는 부분. 다음 확정 글의 앞에 다시 온다
        self.past = ""  # 바로 앞에 낸 확정 글
        self.talking = self.fixed = False  # 말하는 중인지, 이 말의 확정 글이 왔는지

    def read(self, message: dict) -> list[str]:
        """새로 확정된 글"""
        out, told, act = [], message.get("serverContent", {}), message.get("voiceActivity", {}).get("type")
        new = told.get("interimInputTranscription", {}).get("text", self.shown)
        if "\n" in new:  # 줄바꿈이 든 글은 받아쓰기가 아니라 모델이 지어낸 글이다. 뉴스에서 방송에 없는 책 목록이 0.15초 나왔다
            return []
        self.shown = new
        if EARLY and "interimInputTranscription" in told:
            more = self.new()
            ends = [m.end() for m in END.finditer(more) if sum(c.isalnum() for c in more[m.end() :]) >= AFTER]
            ready = more[: ends[-1]].strip() if ends and sum(c.isalnum() for c in more) >= ENOUGH else ""
            self.same, self.next = (self.same + 1 if ready == self.next else 1), ready
            if ready and self.same >= STEADY:
                out.append(ready)
                self.told, self.same, self.next = f"{self.told} {ready}", 0, ""
        if "inputTranscription" in told:
            text = told["inputTranscription"].get("text", "").strip()
            self.left, self.shown, self.fixed = cut(text, self.shown)[0], "", True
            if self.gave:
                more, far = cut(self.gave, text)
                text, self.gave = more if far <= 0.4 else text, ""  # 대신 낸 글이 늦게 온 것이면 겹치는 앞부분을 뺀다
            if self.ahead:
                more, far = cut(self.ahead, text)
                text, self.ahead = more if far <= 0.4 else text, ""
            if self.told:
                self.ahead = cut(text, self.told)[0]
                self.left = rest(self.ahead, self.left) if self.ahead else self.left
                text, self.told = "" if self.ahead else rest(self.told, text), ""
            out += [text] if text else []
            self.past = text or self.past
        if act == "ACTIVITY_START":
            self.talking, self.fixed, self.shown = True, False, ""
        elif act == "ACTIVITY_END":
            if not self.fixed and self.shown.strip():
                self.gave, self.shown = self.shown.strip(), ""
                more, self.told = rest(self.told, self.gave), ""
                out += [more] if more else []
            self.talking = False
        return out

    def new(self) -> str:
        """임시 글에서 아직 내지 않은 부분"""
        return rest(self.told, self.shown) if self.told else fresh(self.past, self.shown.strip()) if EARLY else self.shown.strip()

    def end(self) -> list[str]:
        """연결을 바꾸면 미뤄진 글은 오지 않는다. 그래서 지금 낸다."""
        left, self.left = self.left, ""
        return [left] if left else []


def connect(key: str) -> Line:
    """받아쓰기와 이은 연결. CAPTION_AI가 bedrock이면 구글 대신 AWS와 잇는다"""
    if os.environ.get("CAPTION_AI") != "bedrock":
        return Line(key)
    from live_aws import AwsLine  # 서로 부르므로 여기서 연다

    return AwsLine()


def run(blocks: Iterable[bytes], show: Callable[[dict], None], hear: Callable[[float, float, dict], None] = lambda *_: None, life: float | None = None) -> dict:
    """소리를 받아 흘려 보낸다. 글이 정해질 때마다 show({"at": 정해진 때, "text": 글, "final": 확정인지})를 부른다. 때는 방송이 시작한 뒤의 초다.
    hear(도착한 때, 이 연결이 시작한 때, 받은 말)는 구글의 말을 그대로 적어 둘 때 쓴다.

    연결 하나는 10분까지라, 그 전에 새 연결을 열어 두고 말이 끝난 자리에서 갈아탄다. 마지막으로 말이 끝난 뒤의 소리를 들고 있다가
    새 연결에 먼저 들려준다. 확정되지 않고 남은 글이 있으면 기다리고, 갑자기 끊겨서 기다릴 수 없으면 남은 글을 확정 글로 내놓는다.
    """
    key, begin, sec = G.read_key(), None, G.SR * 2  # sec는 1초의 바이트 수
    kept, sent = b"", 0  # 아직 안 보낸 소리, 보낸 소리의 바이트 수
    tail, base, reader = b"", 0, Reader()  # 마지막 말이 끝난 뒤에 보낸 소리, 이 연결의 첫 소리가 몇 번째 바이트인지
    spare: list[Line] = []  # 미리 열어 둔 연결
    opener, count = None, {"moved": [], "broken": [], "late": 0.0}
    line = connect(key)
    life = life or line.life
    now = lambda: time.monotonic() - begin  # noqa: E731

    def ready() -> None:
        try:
            spare.append(connect(key))
        except (G.GeminiError, OSError):
            pass  # 다음 소리가 올 때 다시 연다

    def again() -> Line:
        for wait in (1, 2, 5, 10):
            try:
                return connect(key)
            except (G.GeminiError, OSError):
                time.sleep(wait)
        return connect(key)

    def tell(texts: list[str], final: bool = True) -> None:
        for text in texts:
            show({"at": round(now(), 3), "text": GAP.sub("", text), "final": final})

    def move(new: Line) -> None:
        nonlocal line, base, reader
        tell(reader.end())
        line, base, reader = new, sent - len(tail), Reader()
        for i in range(0, len(tail), CHUNK):
            line.sound(tail[i : i + CHUNK])

    def mend(why: Exception) -> None:
        """끊긴 연결을 새로 잇는다. 소리를 다시 들려주는 도중에 또 끊기면 한 번 더 한다."""
        while True:
            count["broken"].append([round(now(), 1), f"{type(why).__name__} {why}"[:200]])
            hear(now(), base / sec, {"broken": count["broken"][-1]})
            if len(count["broken"]) > 5 and count["broken"][-6][0] > now() - 60:  # 1분에 여섯 번 끊기면 고칠 수 없는 문제다
                raise why
            line.sock.close()  # 끊긴 연결에는 인사를 보내지 않는다. 보내다 실패하면 그 오류가 새 연결의 것으로 읽혀 새 연결까지 버리게 된다
            try:
                return move(spare.pop() if spare else again())
            except (Closed, OSError) as e:
                why = e

    def listen() -> None:
        nonlocal tail
        for message in line.poll():
            hear(now(), base / sec, message)
            told = reader.told
            tell(reader.read(message))
            if reader.told and reader.told != told:
                tail = tail[-AGAIN * sec :]  # 이미 낸 문장은 끊겨도 다시 들려주지 않는다
            if "interimInputTranscription" in message.get("serverContent", {}):
                tell([reader.new()], final=False)  # 이미 낸 문장은 임시 글에서 뺀다
            act = message.get("voiceActivity", {})
            if act.get("type") == "ACTIVITY_END":  # 여기까지의 소리는 다시 들려주지 않아도 된다
                done = base + round(float(act["audioOffset"].rstrip("s")) * G.SR) * 2
                tail = tail[max(0, done - (sent - len(tail))) :]
        most = (HOLD if reader.talking else QUIET) * sec
        tail = tail[-most:]

    try:
        for block in blocks:
            begin = begin or time.monotonic() - len(block) / sec
            kept += block
            try:
                if len(kept) >= CHUNK:
                    pcm, kept = kept, b""
                    sent, tail = sent + len(pcm), tail + pcm  # 보내다 끊겨도 새 연결에 들려주도록 먼저 적는다
                    line.sound(pcm)
                    count["late"] = max(count["late"], round(now() - sent / sec, 3))
                listen()
                if spare and not reader.talking and (not reader.left or sent - base > (life + MORE) * sec):
                    count["moved"].append([round(now(), 1), round(len(tail) / sec, 2), reader.left])
                    old = line
                    move(spare.pop())
                    old.close()
            except (Closed, OSError) as e:
                mend(e)
            if sent - base > life * sec and not spare and not (opener and opener.is_alive()):
                opener = threading.Thread(target=ready, daemon=True)
                opener.start()
        pcm, until = kept, time.monotonic() + LAST
        sent, tail, done = sent + len(pcm), tail + pcm, False
        while time.monotonic() < until:
            try:
                if not done:
                    if pcm:
                        line.sound(pcm)
                    line.finish()
                    pcm, done = b"", True
                listen()
            except (Closed, OSError) as e:
                mend(e)
                pcm, done = b"", False  # 남은 소리는 새 연결에 이미 들려줬다
            time.sleep(0.02)
        tell(reader.end())
    finally:
        line.close()
    return count | {"sent": round(sent / sec, 2)}
