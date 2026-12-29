"""흘러 들어오는 소리에서 끝난 말 토막을 찾아 받아쓴다."""

from unittest.mock import patch

import numpy as np
from faster_whisper import vad

SR = 16000
STEP = 512  # Silero VAD가 한 번에 듣는 표본 수
TAIL = 64  # 다음 번에 함께 넣는 앞 소리
LOOK_BACK = 20 * SR
OPTIONS = vad.VadOptions(min_silence_duration_ms=500, speech_pad_ms=200, max_speech_duration_s=28)


class Ear:
    """새로 들어온 소리만 듣고 Silero의 상태를 이어 간다.

    말이 끝날 때마다 새로 시작하면 잡음을 말로 착각해 "네", "음"을 지어낸다(7분에 14곳 → 이으면 0곳).
    """

    def __init__(self):
        self.net = vad.get_vad_model().session
        self.h = self.c = np.zeros((1, 1, 128), np.float32)
        self.tail = np.zeros(TAIL, np.float32)
        self.probs = np.zeros(0, np.float32)

    def hear(self, wav, upto):
        start, end = len(self.probs) * STEP, min(upto, len(wav)) // STEP * STEP
        if end > start:
            sound = np.concatenate([self.tail, wav[start:end]])
            windows = np.stack([sound[i:i + STEP + TAIL] for i in range(0, end - start, STEP)])
            probs, self.h, self.c = self.net.run(None, {"input": windows, "h": self.h, "c": self.c})
            self.probs = np.append(self.probs, probs.reshape(-1))
            self.tail = wav[end - TAIL:end]
        return len(self.probs) * STEP

    def parts(self, wav, start, upto):
        """start부터 upto까지에서 말이 있는 구간 (시작, 끝) 표본."""
        start, end = start // STEP * STEP, self.hear(wav, upto)
        known = np.append(self.probs[start // STEP:end // STEP], 0.0)
        # 구간을 나누는 규칙은 faster-whisper의 것을 그대로 쓰고, 확률만 이미 구한 것을 준다
        with patch.object(vad, "get_vad_model", lambda: lambda _: known):
            found = vad.get_speech_timestamps(wav[start:end], OPTIONS)
        return [(start + p["start"], start + p["end"]) for p in found]


class Listener:
    def __init__(self, wav, listen):
        self.wav, self.listen, self.ear = wav, listen, Ear()
        self.done = 0  # 여기까지 받아썼다
        self.talking = None  # 지금 하는 말의 시작(초)
        self.last = None

    def step(self, have, final=False, on_cut=lambda start, end: None):
        """have초까지 들어왔을 때 새로 끝난 말 (시작, 끝, 글)을 하나씩 준다."""
        self.talking = None
        for start, end in self.ear.parts(self.wav, max(0, self.done - LOOK_BACK), int(have * SR)):
            start = max(self.done, start)
            if end <= self.done + SR // 10:
                continue
            if not final and end > (have - 0.3) * SR:
                self.talking = start / SR
                return
            self.done = end
            on_cut(start, end)
            self.last = (start / SR, end / SR, self.listen(self.wav[start:end]))
            yield self.last
