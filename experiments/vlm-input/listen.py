"""화면 공유 중에 말·소리(hear), 화자(voice), 화면 글자(read)를 맡는 세 프로세스. live.py가 켠다.

표준 입력으로 (종류 1바이트, 시각 double, 길이 uint32, 내용)을 받고, 알아낸 것을 한 줄에 하나씩 JSON으로 적는다.
서로 다른 프로세스인 까닭: 받아쓰기와 화자 모델이 같은 이름의 DLL을 써서 한곳에 올리면 부딪힌다.
"""

import json
import os
import struct
import sys
import threading
import time
from collections import deque
from pathlib import Path

EXPERIMENTS = Path(__file__).resolve().parent.parent
HEAD = struct.Struct("<cdI")
SR = 16000


def say(**what):
    try:
        print(json.dumps(what, ensure_ascii=False), flush=True)
    except OSError:  # 듣는 쪽이 먼저 꺼졌다. 하던 일은 마저 한다
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


def messages():
    source = sys.stdin.buffer
    while len(head := source.read(HEAD.size)) == HEAD.size:
        kind, t, size = HEAD.unpack(head)
        body = source.read(size)
        if len(body) < size:
            return
        yield kind, t, body


class Tape:
    """길게 이어지는 소리에서 최근 것만 들고 있는다. 자리 번호는 처음부터 센다."""

    def __init__(self, keep=60 * SR):
        import numpy as np

        self.np, self.keep, self.parts, self.first, self.end = np, keep, deque(), 0, 0
        self.lock = threading.Lock()

    def add(self, wav):
        with self.lock:
            self.parts.append(wav)
            self.end += len(wav)
            while self.parts and self.end - self.first - len(self.parts[0]) >= self.keep:
                self.first += len(self.parts.popleft())

    def __len__(self):
        return self.end

    def __getitem__(self, place):
        """[a:b]. 이미 버린 앞부분과 아직 오지 않은 뒷부분은 조용한 것으로 채운다."""
        with self.lock:
            a = place.start or 0
            b = max(a, self.end if place.stop is None else place.stop)
            out, at = self.np.zeros(b - a, self.np.float32), self.first
            for part in self.parts:
                x, y = max(a, at), min(b, at + len(part))
                if y > x:
                    out[x - a:y - a] = part[x - at:y - at]
                at += len(part)
            return out


def hear():
    """말이 끝날 때마다 받아쓰고, 소리를 구분한다."""
    sys.path.insert(0, str(EXPERIMENTS / "live-caption"))
    from models import audio_timeline, korean_listener

    timeline = audio_timeline()
    import numpy as np
    import onnxruntime as ort
    from pieces import Listener

    listen, sounds = korean_listener(), timeline.sounds
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    yamnet = ort.InferenceSession(str(timeline.MODELS / "yamnet_wave15600.onnx"), options, providers=["CPUExecutionProvider"])
    names, entry = sounds.load_names(timeline.MODELS / "yamnet_class_map.csv"), yamnet.get_inputs()[0].name
    listen(np.zeros(SR, np.float32))
    tape, ended = Tape(), threading.Event()
    listener = Listener(tape, listen)
    say(ready=True)

    def receive():
        for _, _, body in messages():
            tape.add(np.frombuffer(body, np.int16).astype(np.float32) / 32768)
        ended.set()

    threading.Thread(target=receive, daemon=True).start()
    scores, first, told = [], 0, 0.0  # scores[0]은 first번째 칸(0.244초마다 한 칸)의 점수
    while True:
        final = ended.is_set()
        have = len(tape) / SR
        for a, b, text in listener.step(have, final):
            say(text=text, start=round(a, 2), end=round(b, 2))
        if listener.talking is None:  # 오래 말이 없어도 다시 훑는 길이가 늘지 않게 한다
            listener.done = max(listener.done, int((have - 5) * SR))
        while (middle := (first + len(scores)) * sounds.HOP) + (0 if final else sounds.WIN // 2) <= have * SR:
            begin = middle - sounds.WIN // 2
            chunk = np.concatenate([np.zeros(max(0, -begin), np.float32), tape[max(0, begin):begin + sounds.WIN]])
            quiet = np.sqrt(np.mean(chunk**2)) < sounds.QUIET_RMS
            scores.append(np.zeros(521, np.float32) if quiet else yamnet.run(["scores"], {entry: chunk})[0][0])
        if scores and (final or have - told >= 1):
            told, extra = have, max(0, len(scores) - round(45 * SR / sounds.HOP))
            scores, first = scores[extra:], first + extra
            offset = first * sounds.HOP / SR
            found = sounds.find_sounds(np.array(scores), names, have - offset)
            say(sounds=[{"start": round(s["start"] + offset, 2), "end": round(s["end"] + offset, 2),
                         "text": ", ".join([s["label"], *s["also"]])} for s in found])
        say(heard=round(have, 2), talking=listener.talking)
        if final:
            return
        time.sleep(0.15)


def voice():
    """말 토막이 올 때마다 전에 들은 목소리와 견주어 화자 번호를 붙인다. 한 번 붙인 번호는 바꾸지 않는다."""
    sys.path[:0] = [str(EXPERIMENTS / "audio-timeline" / ".cache" / "deps"), str(EXPERIMENTS / "audio-timeline")]
    import numpy as np
    import sherpa_onnx
    from speakers import SAME, SHORT, phone_band

    model = str(EXPERIMENTS / "audio-timeline" / ".cache" / "models" / "speaker_embedding.onnx")
    extractor = sherpa_onnx.SpeakerEmbeddingExtractor(
        sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=model, num_threads=1))

    def embed(clip):
        stream = extractor.create_stream()
        stream.accept_waveform(SR, clip)
        stream.input_finished()
        found = np.array(extractor.compute(stream))
        return found / (np.linalg.norm(found) + 1e-9)

    embed(np.zeros(SR, np.float32))
    say(ready=True)
    people = []  # 사람마다 최근 목소리 특징들
    for _, t, body in messages():
        clip = np.frombuffer(body, np.int16).astype(np.float32) / 32768
        one = embed(clip), embed(phone_band(clip))
        alike = [np.mean([(one[0] @ a + one[1] @ b) / 2 for a, b in person]) for person in people]
        best = int(np.argmax(alike)) if alike else -1
        short = len(clip) < SHORT * SR  # 짧은 말은 목소리가 불확실해서 새 사람으로 치지 않는다
        if best >= 0 and (short or alike[best] >= SAME):
            if not short:
                people[best].append(one)
        elif short:
            best = -1
        else:
            people.append(deque([one], maxlen=10))
            best = len(people) - 1
        say(voice=t, who=best + 1 if best >= 0 else None)


def read():
    """한 장씩 받아 글자를 읽는다."""
    sys.path.insert(0, str(EXPERIMENTS / "screen-text"))
    import ocr
    import cv2
    import numpy as np
    from concurrent.futures import ThreadPoolExecutor

    class Reader(ocr.Reader):
        """줄을 네 개씩 함께 읽는다. 한 줄을 네 갈래로 읽는 것보다 두 배 빠르고 글은 같다."""

        def __init__(self):
            super().__init__()
            options = ocr.ort.SessionOptions()
            options.log_severity_level, options.intra_op_num_threads = 3, 1
            self.rec = ocr.ort.InferenceSession(str(ocr.MODELS / "rec.onnx"), options, providers=["CPUExecutionProvider"])
            self.pool = ThreadPoolExecutor(4)

        def read(self, image):
            found = list(self.find(image))
            rows = self.pool.map(lambda quad: self.line(image, quad), found)
            return sorted((r for r in rows if r), key=lambda n: (n["box"][1], n["box"][0]))

        def line(self, image, quad):
            """ocr.Reader.read가 한 줄에 하는 일을 그대로 부른다."""
            one = OneLine(self, quad)
            return next(iter(ocr.Reader.read(one, image)), None)

    class OneLine:
        def __init__(self, reader, quad):
            self.rec, self.chars, self.quad = reader.rec, reader.chars, quad

        def find(self, _):
            return [self.quad]

    reader = Reader()
    reader.read(np.zeros((1080, 1920, 3), np.uint8))
    say(ready=True)
    for _, t, body in messages():
        image = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
        say(read=t, lines=reader.read(image) if image is not None else [])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"hear": hear, "voice": voice, "read": read}[sys.argv[1]]()
