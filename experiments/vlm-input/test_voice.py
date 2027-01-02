import base64
import sys
import time
import unittest
from types import SimpleNamespace as Fake
from unittest.mock import patch

import numpy as np

import voice

RATE = voice.RATE


def tone(seconds, rate, high=440, loud=0.3):
    return loud * np.sin(2 * np.pi * high * np.arange(int(seconds * rate)) / rate)


def spoken(rate=24000):
    """앞에 0.5초, 뒤에 0.7초가 비어 있는 1초 소리"""
    return (np.concatenate([np.zeros(rate // 2), tone(1, rate), np.zeros(int(rate * 0.7))]) * 32767).astype(np.int16)


def pitch(clip):
    return np.abs(np.fft.rfft(clip)).argmax() * RATE / len(clip)


class Client:
    """진짜 Gemini 대신 쓴다. 답을 조각으로 나눠 준다."""

    def __init__(self, pcm=b"", slow=0.0, error=None, events=None):
        self.pcm, self.slow, self.error, self.asked, self.events = pcm, slow, error, [], events
        self.interactions = self

    def create(self, **body):
        self.asked.append(body)
        if self.error:
            raise self.error
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def __iter__(self):
        yield Fake(event_type="interaction.created")
        yield from self.events or []
        for i in range(0, len(self.pcm), 4801):  # 표본 중간에서 잘려 와도 된다
            time.sleep(self.slow)
            data = base64.b64encode(self.pcm[i:i + 4801]).decode()
            yield Fake(event_type="step.delta", delta=Fake(type="audio", data=data, sample_rate=None))
        yield Fake(event_type="interaction.completed")


class Clip(unittest.TestCase):
    def test_silence_is_trimmed_and_loudness_is_even(self):
        for rate in (24000, 22050):
            for loud in (1, 0.1):
                clip = voice.tidy((spoken(rate) * loud).astype(np.int16), rate)
                self.assertEqual(clip.dtype, np.float32)
                self.assertAlmostEqual(len(clip) / RATE, 1.05, delta=0.03)
                self.assertAlmostEqual(float(np.sqrt((clip[4800:43200] ** 2).mean())), voice.LOUD, delta=0.01)
                self.assertAlmostEqual(pitch(clip), 440, delta=2)

    def test_empty_voice_fails(self):
        for pcm in (np.zeros(0, np.int16), np.zeros(24000, np.int16)):
            with self.assertRaises(voice.Failed):
                voice.tidy(pcm, 24000)

    def test_fit_keeps_the_pitch(self):
        clip = tone(3, RATE).astype(np.float32)
        self.assertIs(voice.fit(clip, 3.1), clip)
        self.assertIsNone(voice.fit(clip, 2.4))
        for seconds in (2.95, 2.7, 2.51):
            got = voice.fit(clip, seconds)
            self.assertLessEqual(len(got), seconds * RATE)
            self.assertAlmostEqual(len(got) / RATE, seconds, delta=0.05)
            self.assertAlmostEqual(pitch(got), 440, delta=2)


class Gemini(unittest.TestCase):
    def test_a_slow_voice_is_asked_twice_only_in_a_hurry_with_room_to_spare(self):
        for hurry, limit, want in ((True, 10, 2), (False, 10, 1), (True, 4, 1)):
            client = Client(spoken().tobytes(), slow=0.1)
            with patch.object(voice, "HEDGE", 0.05), patch.dict("os.environ", {"TTS_PER_MINUTE": str(limit)}):
                voice.Gemini(client, hurry)("글")
            self.assertEqual(len(client.asked), want, (hurry, limit))

    def test_no_more_than_the_limit_in_a_minute(self):
        with patch.dict("os.environ", {"TTS_PER_MINUTE": "2"}):
            say = voice.Gemini(Client(spoken().tobytes()))
        say("글"), say("글")
        with self.assertRaisesRegex(voice.Failed, "1분"):
            say("글")
        say.calls[0] -= 61
        say("글")

    def test_stream_becomes_one_clip(self):
        client = Client(spoken().tobytes())
        self.assertAlmostEqual(len(voice.Gemini(client)("차가 멈춘다.")) / RATE, 1.05, delta=0.03)
        body = client.asked[0]
        self.assertEqual((body["model"], body["stream"], body["store"]), (voice.model(), True, False))
        self.assertEqual(body["input"][0]["content"][0]["text"], "차가 멈춘다.")

    def test_voice_uses_v1beta(self):
        with patch("vlm.connect") as connect:  # 버전을 정하지 않으면 모델을 찾을 수 없다고(404) 한다
            voice.Gemini()
        connect.assert_called_once_with("v1beta")

    def test_total_time_is_limited(self):
        with patch.object(voice, "TIMEOUT", 0.3):
            begun = time.monotonic()
            with self.assertRaisesRegex(voice.Failed, "안에"):
                voice.Gemini(Client(spoken().tobytes(), slow=0.2))("글")
            self.assertLess(time.monotonic() - begun, 0.6)

    def test_failures_say_why(self):
        def failed(**kw):
            with self.assertRaises(voice.Failed) as got:
                voice.Gemini(Client(**kw))("글")
            return got.exception

        def error(code):
            why = RuntimeError()
            why.status_code = code
            return why

        self.assertEqual([failed(error=error(c)).final for c in (403, 404, 429, 503)], [True, True, False, False])
        self.assertIn(voice.MODEL, str(failed(error=error(404))))
        self.assertFalse(failed(events=[Fake(event_type="error")]).final)
        self.assertFalse(failed().final)  # 소리가 하나도 없는 답

    def test_no_key(self):
        with patch.dict("os.environ", clear=True), self.assertRaises(voice.Failed) as got:
            voice.speaker("gemini")
        self.assertTrue(got.exception.final)


@unittest.skipUnless(sys.platform == "win32", "윈도우에서만")
class Windows(unittest.TestCase):
    def test_korean_text_is_spoken(self):
        say = voice.speaker("windows")
        short, long = say("차가 멈춘다."), say("차가 멈춘다. \"문\"이 열리고 $사람이 내려 건물 안으로 천천히 들어간다.")
        self.assertGreater(len(short) / RATE, 0.5)
        self.assertGreater(len(long), len(short) * 2)
        self.assertLessEqual(np.abs(long).max(), voice.PEAK + 0.001)


if __name__ == "__main__":
    unittest.main()
