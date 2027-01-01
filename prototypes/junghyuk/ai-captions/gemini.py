"""Gemini에 요청을 보내고 답을 받는다. 소리를 램에 통째로 올리지 않고 파일에서 조금씩 읽어 보낸다.

서버 램이 작아서 numpy와 모델을 부르지 않는다. 가장 적게 쓰려면 sound.py나 FFmpeg로 소리를 먼저 꺼내고 .pcm 파일을 준다.
키는 KEY_FILE에 적는다. 결제를 연결하지 않은 프로젝트의 키만 쓴다. 이 프로그램은 결제가 연결됐는지 알 수 없다.
"""

import base64
import hashlib
import http.client  # urllib.request는 압축 도구까지 불러 2MB를 더 쓴다
import json
import math
import os
import re
import struct
import threading
import time
from array import array
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from sound import SR, save_sound

URL = "https://google.invalid" if os.environ.get("CAPTION_AI") == "bedrock" else "https://generativelanguage.googleapis.com/v1beta/interactions"  # AWS를 켜면 연결될 수 없는 주소라 구글로 아무것도 가지 않는다
DATA = Path(os.environ.get("CAPTION_DATA") or Path(__file__).parent / ".cache")  # 서버에서는 환경 변수로 정한다
KEY_FILE = DATA / "gemini.env"  # 바탕화면은 OneDrive에 올라가서 그 밖에 둔다
CACHE = DATA / "gemini"


class Any:
    """모든 영상을 받는다. 2026-12-24에 사용자가 시험할 때마다 허락하기 번거롭다고 해서 풀었다."""

    def __contains__(self, _):
        return True


# 무료 등급은 보낸 내용이 구글 제품 개선에 쓰인다. 다시 막으려면 {"demo-drama", "demo-sport", "demo-movie"}로 바꾼다
MAY_SEND = Any()
TIMEOUT = 300
WAITS = (5, 20)  # 바쁘다고 하면 이만큼 쉬고 다시 보낸다
BLOCK = 48 * 1024  # 한 번에 램에 올리는 소리


class GeminiError(RuntimeError):
    """Gemini에서 답을 받지 못했다. 소리가 없다는 답과 구분하려고 따로 둔다."""


class Stop(SystemExit):
    """자막을 만들지 못한 까닭. 손으로 돌릴 때는 SystemExit처럼 글만 보이고 끝난다. 서버는 code와 again을 보고 다시 할지 정한다.

    code는 팀 작업 규칙(I4)의 error.code에 넣을 이름이고, again이 False면 다시 해도 똑같이 실패하는 것이다.
    """

    def __init__(self, text: str, code: str, again: bool):
        super().__init__(text)
        self.code, self.again = code, again  # SystemExit의 code를 덮어써도 글은 str()에 남는다


DAILY = re.compile(r"per[ _]?day|daily", re.I)
REFUSED = re.compile(r"HTTP 40[13]\b|API[ _]key", re.I)  # 키가 지워졌거나 막혔다. 영상과 상관없이 모두 실패한다
log: Callable | None = None  # 구글에 보낼 때마다 부른다: log(모델, 토큰 사용량 또는 None, 됐는지). 서버가 비용을 적는 데 쓴다. 저장된 답을 다시 쓰면 부르지 않는다


def spent(model: str, reply: dict | None) -> None:
    """AI를 부른 것 하나를 적는다. 다듬기는 다른 프로세스라 log가 없다. 그래서 CAPTION_SPENT 파일에 적어 두면 caption_job.py가 읽어 log로 넘긴다"""
    row = model, (reply or {}).get("usage"), reply is not None
    if log:
        log(*row)
    elif os.environ.get("CAPTION_SPENT"):
        with open(os.environ["CAPTION_SPENT"], "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")


def stop_for(text: str, errors: list[str]) -> Stop:
    """구글이 답하지 않은 까닭들로 만든 Stop. 하루 한도는 1분 뒤 다시 해도 소용없어서 가른다."""
    if any(DAILY.search(e) for e in errors):
        return Stop(f"구글의 하루 한도를 다 썼습니다. {errors[0]}", "ai_daily_limit", again=False)
    if any(REFUSED.search(e) for e in errors):
        return Stop(f"구글이 키를 받지 않습니다. {errors[0]}", "server_setup", again=False)
    return Stop(text, "ai_unavailable", again=True)


class Clip:  # dataclass는 부르는 데만 1.6MB를 써서 직접 적었다
    """소리 파일의 한 부분. 요청의 data 자리에 넣으면 보낼 때 읽어서 WAV로 바꾼다. start, end는 몇 번째 소리값인지."""

    def __init__(self, path: Path, start: int, end: int):
        self.path, self.start, self.end = path, start, end


def read_key() -> str:
    if os.environ.get("CAPTION_AI") == "bedrock":  # 키 대신 서버의 AWS 권한을 쓴다
        return ""
    text = KEY_FILE.read_text(encoding="utf-8-sig") if KEY_FILE.exists() else ""
    found = re.search(r"^\s*GEMINI_API_KEY\s*=[ \t]*(.*)$", text, re.M)
    key = os.environ.get("GEMINI_API_KEY", "").strip() or (found.group(1).strip().strip("\"'") if found else "")  # 서버는 환경 변수로 준다
    if not key:
        raise Stop(f"API 키가 없습니다. {KEY_FILE}의 GEMINI_API_KEY= 뒤에 붙여 넣고 저장하세요.", "server_setup", again=False)
    if not re.fullmatch(r"[\x21-\x7e]+", key):
        raise Stop("API 키에 띄어쓰기나 한글이 섞여 있습니다. 키만 다시 붙여 넣으세요.", "server_setup", again=False)
    return key


@contextmanager
def sound_file(source: Path):
    """보낼 소리 파일. .pcm이면 그대로 쓴다. 영상이면 꺼내서 쓰고 지운다. 이때는 꺼내는 도구가 램에 남아 15MB를 더 쓴다.

    환경 변수 CAPTION_SOUND가 있으면 영상에서 꺼내지 않고 그 파일을 쓴다. caption_job.py가 이미 꺼낸 소리를 다듬는 단계들에 이렇게 넘긴다.
    """
    source = Path(os.environ.get("CAPTION_SOUND") or source)
    if source.suffix == ".pcm":
        if source.stat().st_size < 2:
            raise ValueError("소리 파일이 비어 있습니다.")
        yield source
        return
    import tempfile

    with tempfile.TemporaryDirectory(dir=DATA) as folder:  # 리눅스의 /tmp는 램일 수 있어서 디스크에 둔다
        out = Path(folder, "sound.pcm")
        save_sound(source, out)
        yield out


def loudness(sound: Path, rate: int = 20) -> list[float]:
    """1초에 rate번 잰 소리의 세기"""
    loud = []
    with sound.open("rb") as f:
        while block := array("h", f.read(SR // rate * 2)):
            loud.append(math.sumprod(block, block) / len(block))
    return loud


def together(work: Callable, items) -> list:
    """work를 항목마다 같이 돌리고 답을 항목 순서대로 준다. ThreadPoolExecutor는 1.8MB를 더 쓴다."""
    got: dict[int, object] = {}
    threads = [threading.Thread(target=lambda i=i, x=x: got.update({i: work(x)})) for i, x in enumerate(items)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return [got[i] for i in range(len(threads))]  # 뜻밖의 오류로 멈춘 것이 있으면 여기서 KeyError로 드러난다


def _quieter(block: bytes) -> bytes:
    """소리값을 0 쪽으로 1만큼 줄인다. 예: [3, -2, 0] → [2, -1, 0]

    하나씩 고치면 6분 영상에 0.5초가 걸리고 그동안 다른 요청이 멈춘다. 그래서 전체를 큰 정수 하나로 보고 한꺼번에 계산한다.
    16비트 값 사이에 빈 16비트를 두려고(넘친 1이 옆 값을 건드리지 않게) 짝수째와 홀수째를 따로 한다.
    """
    one = int.from_bytes(b"\1\0\0\0" * (len(block) // 4 + 1), "little")
    low, every, out = one * 0xFFFF, int.from_bytes(block, "little"), 0
    for shift in (0, 16):
        x = every >> shift & low
        minus = x >> 15 & one  # 음수인 칸만 1
        plus = x + one * 0x7FFF >> 15 & (one ^ minus)  # 양수인 칸만 1
        out |= (x + minus - plus & low) << shift
    return out.to_bytes(len(block) + 4, "little")[: len(block)]


def _wav(clip: Clip):
    """WAV를 base64로 바꿔 조금씩 내놓는다. 3바이트씩 끊어야 이어 붙였을 때 통째로 바꾼 것과 같다."""
    left = (clip.end - clip.start) * 2
    rest = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + left, b"WAVE", b"fmt ", 16, 1, 1, SR, SR * 2, 2, 16, b"data", left)
    with clip.path.open("rb") as f:
        f.seek(clip.start * 2)
        while left:
            block = f.read(min(left, BLOCK))
            if not block:
                raise GeminiError("소리 파일이 생각보다 짧음")
            left -= len(block)
            # 처음 채점한 요청과 내용이 똑같아야 저장된 답을 다시 쓴다. 그때 0 쪽으로 1만큼 줄여 보냈다 (들리지 않는 차이)
            rest += _quieter(block)
            cut = len(rest) // 3 * 3
            yield base64.b64encode(rest[:cut])
            rest = rest[cut:]
    yield base64.b64encode(rest)


def pieces(body: dict) -> tuple[int, Callable]:
    """(요청의 바이트 수, 부를 때마다 요청을 처음부터 조금씩 내놓는 함수)"""
    clips: list[Clip] = []

    def mark(clip: Clip) -> str:
        clips.append(clip)
        return "\0"

    texts = [t.encode() for t in json.dumps(body, ensure_ascii=False, default=mark).split("\\u0000")]
    assert len(texts) == len(clips) + 1, "글에 쓸 수 없는 문자(0번)가 있음"

    def send():
        yield texts[0]
        for clip, text in zip(clips, texts[1:]):
            yield from _wav(clip)
            yield text

    return sum(map(len, texts)) + sum((44 + (c.end - c.start) * 2 + 2) // 3 * 4 for c in clips), send


def _live(reply, begin: float, log: Path, key: str, got: Callable[[str], None]) -> dict:
    """조금씩 오는 답을 끝까지 받아, 한꺼번에 받은 답과 같은 모양으로 준다. 글이 올 때마다 got(지금까지의 글)을 부른다.

    중간에 끊겨도 받은 데까지 준다. 이때 status는 completed가 아니라 끊긴 까닭이다.
    """
    text, end = "", {"status": "끝났다는 신호 없이 끊김"}
    with log.open("w", encoding="utf-8", buffering=1) as f:
        try:
            for raw in reply:
                line = raw.decode("utf-8", "replace").replace(key, "(키)").strip()
                f.write(f"{time.perf_counter() - begin:.2f} {line}\n")  # 답의 모양이 문서와 다르면 다시 보내지 않고 이 파일로 읽는다
                if not line.startswith("data:") or line.endswith("[DONE]"):
                    continue
                event = json.loads(line[5:])
                kind = event.get("event_type")
                if kind == "step.delta" and event["delta"].get("type") == "text":
                    text += event["delta"]["text"]
                    got(text)
                elif kind == "interaction.completed":
                    end = event["interaction"]
                elif kind == "error":
                    end = {"status": f"오류 {json.dumps(event.get('error'), ensure_ascii=False)[:300]}"}
        except (OSError, ValueError, KeyError, http.client.HTTPException) as e:
            end = {"status": f"끊김 {type(e).__name__}"}
    return end | {"steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}]}


def ask(body: dict, key: str, read, got: Callable[[str], None] | None = None, limit: int = TIMEOUT, again: int = 0) -> dict:
    """답과 걸린 초. 같은 요청은 저장해 둔 답을 써서 무료 사용량을 아낀다. read는 답을 읽을 수 없으면 GeminiError를 낸다.

    limit초 동안 아무것도 오지 않거나 연결이 끊기면 again번까지 다시 보낸다. 하루 횟수가 적은 모델은 again을 0으로 둔다.
    body에 stream이 있으면 답을 조금씩 받으며 got을 부른다(_live). 답이 오기 시작한 뒤에는 끊겨도 다시 보내지 않는다.
    """
    import bedrock  # 서로 부르므로 여기서 연다

    if bedrock.ON:
        return bedrock.write(body, read)
    size, send = pieces(body)
    mark = hashlib.sha256()
    for piece in send():
        mark.update(piece)
    saved = CACHE / f"{mark.hexdigest()[:24]}.json"
    if saved.exists():
        return json.loads(saved.read_text(encoding="utf-8")) | {"cached": True}
    head = {"x-goog-api-key": key, "Content-Type": "application/json", "Api-Revision": "2026-05-20", "Content-Length": str(size)}
    to = urlsplit(URL)
    line = (http.client.HTTPSConnection if to.scheme == "https" else http.client.HTTPConnection)(to.netloc, timeout=limit)
    CACHE.mkdir(exist_ok=True)
    for wait in (*WAITS, None):
        start = time.perf_counter()
        try:
            line.request("POST", to.path, send(), head)
            reply = line.getresponse()
            if reply.status == 200 and body.get("stream"):
                answer = {"reply": _live(reply, start, saved.with_suffix(".sse"), key, got), "seconds": time.perf_counter() - start}
                break
            text = reply.read()
            if reply.status == 200:
                answer = {"reply": json.loads(text), "seconds": time.perf_counter() - start}
                spent(body["model"], answer["reply"])
                break
            spent(body["model"], None)
        except (OSError, ValueError, http.client.HTTPException) as e:
            spent(body["model"], None)
            if not again or wait is None:
                raise GeminiError(type(e).__name__) from None
            again -= 1
            print(f"{type(e).__name__}, 다시 보냄", flush=True)
            continue
        finally:
            line.close()
        if reply.status not in (429, 500, 503) or wait is None or DAILY.search(text.decode("utf-8", "replace")):
            why = text[:2000].decode("utf-8", "replace").replace(key, "(키)")
            raise GeminiError(f"HTTP {reply.status}: {' '.join(why.split())[:300]}")
        print(f"HTTP {reply.status}, {wait}초 쉬고 다시 보냄", flush=True)
        time.sleep(wait)
    read(answer["reply"])  # 읽을 수 없는 답은 저장하지 않는다
    saved.write_text(json.dumps(answer, ensure_ascii=False, indent=1), encoding="utf-8")
    return answer
