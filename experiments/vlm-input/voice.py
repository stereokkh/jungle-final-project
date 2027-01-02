"""해설 글을 목소리로 바꾼다. 결과는 앞뒤 빈 소리를 자르고 크기를 맞춘 48k 모노 float32다.

gemini: 유료. 키는 환경변수 GEMINI_API_KEY(또는 GOOGLE_API_KEY)로만 받는다.
windows: 무료. 윈도우에 든 한국어 목소리로, 시험할 때 쓴다.
"""

import base64
import io
import os
import subprocess
import threading
import time
import wave
from collections import deque
from fractions import Fraction

import av
import numpy as np

import vlm
from mix import resample
from vlm import Failed

RATE = 48000
MODEL = "gemini-3.8-flash-tts"  # 환경변수 TTS_MODEL로 바꾼다. 1분에 10번까지만 부를 수 있다(Tier 1)
LIMIT = 10  # 환경변수 TTS_PER_MINUTE로 바꾼다. 넘겨 부르면 거절되고 시간만 버린다
STYLE, NAME = "차분하고 또렷한 화면해설, 조금 빠르게", "Kore"
TIMEOUT = 10.0  # 글을 보내고 마지막 소리까지. 이보다 늦으면 해설할 자리가 지나간다
HEDGE = 6.0  # 급할 때 이 안에 오지 않으면 하나를 더 부른다
SPARE = 4  # 더 부르느라 다음 해설의 몫까지 쓰지 않게 남겨 두는 수
LOUD, PEAK = 0.12, 0.89  # 말소리의 크기(RMS)와 넘지 않을 꼭대기
FASTEST = 1.2  # 이보다 빠르면 알아듣기 어렵다
SCRIPT = """$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$text = [IO.StreamReader]::new([Console]::OpenStandardInput(), [Text.Encoding]::UTF8).ReadToEnd()
$voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$voice.SelectVoice('Microsoft Heami Desktop')
$wav = [IO.MemoryStream]::new()
$voice.SetOutputToWaveStream($wav)
$voice.Speak($text)
$voice.Dispose()
$out = [Console]::OpenStandardOutput()
$wav.WriteTo($out)
$out.Flush()"""


def model():
    return os.environ.get("TTS_MODEL") or MODEL


def tidy(pcm, rate):
    """int16 소리를 48k로 바꾸고, 앞뒤 빈 소리를 자르고, 말소리 크기를 맞춘다."""
    clip = resample(pcm.astype(np.float32) / 32768, rate, RATE) if len(pcm) else np.zeros(0, np.float32)
    step = RATE // 100
    loud = np.sqrt((clip[:len(clip) // step * step].reshape(-1, step) ** 2).mean(1))
    said = np.flatnonzero(loud > max(0.003, loud.max(initial=0) * 0.03))
    if not len(said):
        raise Failed("목소리가 비어 있습니다.")
    clip = clip[max(0, said[0] - 2) * step:(said[-1] + 4) * step].copy()  # 첫소리와 끝소리가 잘리지 않게 조금 남긴다
    clip *= min(LOUD / np.sqrt((loud[said] ** 2).mean()), PEAK / np.abs(clip).max())
    return fade(clip)


def fade(clip):
    edge = np.linspace(0, 1, 240, dtype=np.float32)  # 5ms
    clip[:240] *= edge
    clip[-240:] *= edge[::-1]
    return clip


def windows(text):
    try:
        got = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
                             input=text.encode("utf-8"), capture_output=True, timeout=30, check=True)
        with wave.open(io.BytesIO(got.stdout)) as w:
            return tidy(np.frombuffer(w.readframes(w.getnframes()), np.int16), w.getframerate())
    except (OSError, subprocess.SubprocessError, wave.Error, EOFError) as why:
        raise Failed(f"윈도우 목소리를 쓰지 못했습니다: {type(why).__name__}") from why


def explain(why):
    if (getattr(why, "status_code", None) or getattr(why, "code", None)) == 404:
        return Failed(f"모델을 찾을 수 없습니다: {model()}", True)
    if "Timeout" in type(why).__name__:
        return Failed(f"{TIMEOUT:.0f}초 안에 목소리가 오지 않았습니다.")
    return vlm.explain(why)


def stream(client, text, until):
    """소리 조각을 모은다. (int16, 초당 표본 수)"""
    got, rate = b"", 24000
    with client.interactions.create(
            model=model(), stream=True, store=False,
            input=[{"type": "user_input", "content": [
                {"type": "text", "text": text, **({"annotations": [{"type": "speech_metadata", "style": STYLE}]} if "3.1" not in model() else {})}]}],  # 말투는 3.8부터 따로 받는다
            response_format={"type": "audio"}, generation_config={"speech_config": [{"voice": NAME}]},
            timeout=TIMEOUT) as events:
        for e in events:
            if time.monotonic() > until:
                raise TimeoutError
            if e.event_type == "error":
                raise Failed("Gemini가 목소리를 만들다가 멈췄습니다.", busy=True)
            if e.event_type == "step.delta" and e.delta.type == "audio" and e.delta.data:
                got += base64.b64decode(e.delta.data)
                rate = e.delta.sample_rate or rate
    return np.frombuffer(got[:len(got) // 2 * 2], np.int16), rate


class Gemini:
    def __init__(self, client=None, hurry=False):
        self.hurry = hurry  # 라이브면 늦을 때 하나를 더 부른다
        self.client = client or vlm.connect("v1beta")  # 목소리 모델은 v1beta에만 있다
        self.lock, self.calls, self.limit = threading.Lock(), deque(), int(os.environ.get("TTS_PER_MINUTE") or LIMIT)

    def __call__(self, text):
        """SDK의 시간 제한은 조각 하나를 기다리는 시간이라, 전체 시간은 따로 잰다."""
        running = []

        def call(left):
            running.append(1)
            try:
                return self.once(text, left, len(running) > 1)
            finally:
                running.pop()

        return tidy(*vlm.race(call, HEDGE if self.hurry else TIMEOUT, TIMEOUT,
                              lambda why, spent: self.hurry and getattr(why, "busy", False) and spent <= HEDGE, f"{TIMEOUT:.0f}초 안에 목소리가 오지 않았습니다."))

    def once(self, text, left, more):
        with self.lock:
            now = time.monotonic()
            while self.calls and self.calls[0] <= now - 60:
                self.calls.popleft()
            if len(self.calls) >= self.limit - (SPARE if more else 0):
                raise Failed(f"1분에 만들 수 있는 목소리 {self.limit}개를 다 썼습니다.")
            self.calls.append(now)
        try:
            return stream(self.client, text, now + left)
        except Failed:
            raise
        except Exception as why:  # SDK 오류 종류가 공개돼 있지 않다
            raise explain(why) from why


def speaker(name, hurry=False):
    """글을 받아 목소리를 돌려주는 함수. 만들지 못하면 Failed."""
    if name == "windows":
        return windows
    if name == "gemini":
        if not vlm.has_key():
            raise Failed("GEMINI_API_KEY가 없습니다.", True)
        return Gemini(hurry=hurry)
    raise ValueError(f"모르는 목소리: {name}")


def careful(name, hurry=False):
    """speaker와 같다. 지금 만들 수 없으면 부를 때마다 그 까닭을 준다."""
    try:
        return speaker(name, hurry)
    except Failed as why:
        text = str(why)

        def refuse(_):
            raise Failed(text, True)
        return refuse


def fit(clip, seconds):
    """높낮이는 그대로 두고 seconds 안에 들어가게 빠르게 한다. 1.2배로도 안 되면 None."""
    room = int(seconds * RATE)
    if len(clip) <= room:
        return clip
    if len(clip) > room * FASTEST:
        return None
    graph = av.filter.Graph()
    source = graph.add_abuffer(sample_rate=RATE, format="flt", layout="mono", time_base=Fraction(1, RATE))
    graph.link_nodes(source, graph.add("atempo", f"{len(clip) / room:.5f}"), graph.add("abuffersink")).configure()
    one = av.AudioFrame.from_ndarray(np.ascontiguousarray(clip, np.float32)[None], "flt", "mono")
    one.sample_rate, one.pts, one.time_base = RATE, 0, Fraction(1, RATE)
    graph.push(one)
    graph.push(None)
    out = []
    while True:
        try:
            out.append(graph.pull().to_ndarray()[0])
        except (av.error.EOFError, av.error.BlockingIOError):
            break
    return fade(np.concatenate(out)[:room].copy())
