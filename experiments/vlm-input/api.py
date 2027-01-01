"""분석 한 번에 쓸 LLM API 설정. 키는 메모리와 분석 프로그램의 환경변수에만 있고 파일·기록·명령줄에는 적지 않는다."""

import hashlib
import os
import re
import threading
import time
from dataclasses import dataclass, field

import vlm
from jobs import Refused

KEYS = ("GEMINI_API_KEY", "GOOGLE_API_KEY")
MODELS = re.compile(r"gemini-[a-z0-9.-]{1,60}", re.ASCII)
VOICES = ("none", "windows", "gemini")
WINDOWS = os.name == "nt"  # 무료 목소리는 윈도우에만 있다. 다른 곳에서는 글만 남긴다
# 화면에 보여 줄 모델. Interactions API를 쓸 수 있다고 2026-12-31 구글 문서에 적힌 것만 둔다
KNOWN = {
    "model": {
        "gemini-3.5-flash-lite": "가볍고 빠름, 기본", "gemini-3.1-flash-lite": "가볍고 빠름, 2027년 5월 종료", "gemini-3.6-flash": "중간",
        "gemini-3-flash-preview": "중간, 미리보기", "gemini-3.8-flash": "중간", "gemini-helium": "중간", "gemini-4-hydrogen": "중간",
        "gemini-4-neon": "무겁고 비쌈", "gemini-4-carbon": "가장 무겁고 비쌈", "gemini-3.1-pro-preview": "무겁고 비쌈, 미리보기",
        "gemini-2.5-flash-lite": "예전에 쓰던 계정만"},
    "tts": {"gemini-3.8-flash-lite-tts": "빠르고 저렴, 기본", "gemini-3.8-flash-tts": "품질 우선", "gemini-3.1-flash-tts-preview": "2027년 1월 30일 종료"}}
OTHER = re.compile(r"image|banana|live|embedding|transcri|translat|robotics|computer|audio|omni")  # 글로 답하는 모델이 아니다
VERSION = "v1beta"  # 모델 목록을 받는 곳과 부르는 곳이 같아야 확인한 모델을 실제로 쓸 수 있다
KEEP = 300  # 초. 확인한 모델 목록을 이만큼 다시 쓴다
seen, guard = {}, threading.Lock()  # 키의 지문 → (시각, 모델). 키 자체는 두지 않는다


@dataclass
class Api:
    on: bool = False
    model: str = ""
    voice: str = "windows"
    key: str = field(default="", repr=False)
    tts: str = ""
    host: object = field(default=None, repr=False)  # 진행자(host.Host). 키처럼 파일에 남기지 않는다

    def env(self):
        """분석 프로그램에 줄 환경변수. 끄면 서버를 --vlm으로 켰어도 부르지 않는다."""
        env = {k: v for k, v in os.environ.items() if k != "VLM"} | {"PYTHONUTF8": "1"}
        if not self.on:
            return {k: v for k, v in env.items() if k not in KEYS}
        if self.key:  # 이 PC에 다른 키가 있으면 SDK가 그것을 먼저 쓸 수 있어 함께 바꾼다
            env = {k: v for k, v in env.items() if k not in KEYS} | {"GEMINI_API_KEY": self.key}
        return env | {"VLM": "gemini", "VLM_MODEL": self.model, "VLM_VERSION": VERSION} | ({"TTS_MODEL": self.tts} if self.tts else {})

    def note(self):
        """파일에 남겨도 되는 것."""
        return {"on": self.on, "model": self.model if self.on else "", "voice": self.voice if self.on else "",
                "tts": self.tts if self.on else ""}

    def hide(self, text):
        return text.replace(self.key, "(API 키)") if self.key else text


def usual():
    """화면에서 고르지 않았을 때. 서버를 --vlm으로 켰는지 따른다."""
    return Api(vlm.wanted(), vlm.model(), "windows" if WINDOWS else "none")


def check(ask):
    """화면에서 온 설정. 없으면 usual()."""
    if ask is None:
        return usual()
    if not isinstance(ask, dict) or not isinstance(ask.get("on"), bool):
        raise Refused(400, "API 설정을 읽을 수 없습니다.")
    if not ask["on"]:
        return Api()
    which, voice, key = ask.get("model") or vlm.model(), ask.get("voice") or "windows", ask.get("key") or ""
    if voice not in VOICES:
        raise Refused(400, "모르는 목소리입니다.")
    if voice == "windows" and not WINDOWS:
        voice = "none"
    tts = (ask.get("tts") or default_tts()) if voice == "gemini" else ""
    for name, what in ((which, "LLM"), (tts, "목소리")):
        if not isinstance(name, str) or name and not MODELS.fullmatch(name):
            raise Refused(400, f"{what} 모델 이름을 확인해 주세요. gemini-로 시작하고 소문자, 숫자, 점, -만 씁니다.")
    if not isinstance(key, str) or not re.fullmatch(r"[\x21-\x7e]{0,300}", key.strip(), re.ASCII):
        raise Refused(400, "API 키에 쓸 수 없는 글자가 있습니다.")
    if not key.strip() and not vlm.has_key():
        raise Refused(400, "API 키를 입력해 주세요.")
    return Api(True, which, voice, key.strip(), tts)


def default_tts():
    return os.environ.get("TTS_MODEL") or next(iter(KNOWN["tts"]))


def fetch(key):
    """이 키로 쓸 수 있는 모델 {이름: 할 수 있는 일}. 목록만 받으므로 요금이 들지 않는다."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key or None, http_options=types.HttpOptions(
        api_version=VERSION, timeout=8000, retry_options=types.HttpRetryOptions(attempts=1)))
    return {m.name.removeprefix("models/"): list(m.supported_actions or []) for m in client.models.list(config={"page_size": 1000})}


def models(key):
    """fetch한 것을 잠깐 외워 둔다. 키가 틀리면 Refused, 구글에 닿지 못하면 None."""
    mark = hashlib.sha256((key or next((os.environ[k] for k in KEYS if os.environ.get(k)), "")).encode()).digest()
    with guard:
        old = seen.get(mark)
    if old and time.monotonic() - old[0] < KEEP:
        return old[1]
    try:
        got = fetch(key)
    except Exception as why:  # SDK 오류 종류가 여럿이라 상태 번호로 가른다. 응답 내용은 담지 않는다
        if getattr(why, "code", None) in (400, 401, 403):
            raise Refused(400, "API 키가 맞지 않거나 권한이 없습니다.") from None
        return None
    with guard:
        seen.clear()
        seen[mark] = time.monotonic(), got
    return got


def wrong(kind, name, got):
    """이 모델을 부르면 안 되는 까닭. 불러도 되면 빈 글. got은 models()가 준 것."""
    if not MODELS.fullmatch(name):
        return "이름은 gemini-로 시작하고 소문자, 숫자, 점, -만 씁니다."
    speaks = "tts" in name
    if kind == "model" and (speaks or OTHER.search(name)):
        return "글로 답하는 모델이 아닙니다." + (" 해설 목소리에서 고르세요." if speaks else "")
    if kind == "tts" and not speaks:
        return "목소리(TTS) 모델이 아닙니다."
    if kind == "tts" and name.startswith("gemini-2.5-"):
        return "이 프로그램이 쓰는 방식(Interactions API)을 지원하지 않는 모델입니다."
    if got is None:
        return "" if name in KNOWN[kind] else "구글에 닿지 못해 있는 모델인지 확인하지 못했습니다. 목록에 있는 모델을 고르거나 잠시 뒤에 다시 해 주세요."
    if name not in got:
        return "없는 모델이거나 이 키로는 쓸 수 없습니다."
    if kind == "model" and got[name] and "generateContent" not in got[name]:
        return "글로 답하는 모델이 아닙니다."
    return ""


def ready(which):
    """시작하기 전에 키와 모델을 구글에 확인한다. 잘못됐으면 Refused."""
    if which.on:
        got = models(which.key)
        for kind, name, what in (("model", which.model, "LLM 모델"), ("tts", which.tts, "목소리 모델")):
            if name and (why := wrong(kind, name, got)):
                raise Refused(400, f"{what} {name}: {why}")
    return which


def look(ask):
    """화면에서 고르는 동안 알려 줄 것. 목록과 직접 적은 모델마다 못 쓰는 까닭을 준다."""
    key, names = (ask.get("key") or "", {k: ask.get(k) or "" for k in KNOWN}) if isinstance(ask, dict) else (None, {})
    if not isinstance(key, str) or not re.fullmatch(r"[\x21-\x7e]{0,300}", key.strip(), re.ASCII) or not all(isinstance(n, str) for n in names.values()):
        raise Refused(400, "API 키나 모델 이름에 쓸 수 없는 글자가 있습니다.")
    if not key.strip() and not vlm.has_key():
        raise Refused(400, "API 키를 입력해 주세요.")
    got = models(key.strip())
    return {"sure": got is not None, **{kind: {n: wrong(kind, n, got) for n in {*KNOWN[kind], names[kind]} if n} for kind in KNOWN}}
