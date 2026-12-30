"""작업 하나를 맡는 프로세스. 모델을 켜 두고 영상이 재생 속도로 들어온다고 치고 처리한다.

run.py가 부른다. 표준 입력으로 {"start": 시작 시각, "total": 길이}를 받고, 한 일을 한 줄에 하나씩 JSON으로 적는다.
"""

import json
import queue
import sys
import threading
import time

from models import AUDIO, EXPERIMENTS, WEIGHTS, audio_timeline, korean_listener, peek_folder

SR = 16000


def say(**what):
    print(json.dumps(what, ensure_ascii=False), flush=True)


def read_input():
    for line in sys.stdin:
        yield json.loads(line)


def load_clip(video, offset, seconds):
    timeline = audio_timeline()
    return timeline, timeline.load_audio(video)[int(offset * SR):int((offset + seconds) * SR)]


def speech(video, clip, offset, seconds):
    """말을 받아쓰고, 버퍼를 자를 곳을 정하고, 자른 버퍼의 소리를 구분한다."""
    timeline, wav = load_clip(video, offset, seconds)
    import onnxruntime as ort

    from pieces import Listener
    from rules import Cutter

    listen = korean_listener()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    yamnet = ort.InferenceSession(str(timeline.MODELS / "yamnet_wave15600.onnx"), options,
                                  providers=["CPUExecutionProvider"])
    names = timeline.sounds.load_names(timeline.MODELS / "yamnet_class_map.csv")
    listen(wav[:SR])
    timeline.sounds.yamnet_scores(wav[:SR * 2], yamnet)
    say(ready=True)
    go = next(read_input())
    start, total = go["start"], go["total"]
    listener, cutter, before = Listener(wav, listen), Cutter(), 0.0
    while before < total:
        have = min(time.time() - start, total)
        for a, b, text in listener.step(have, have >= total, lambda a, b: say(cut=[a, b])):
            say(text=text, a=round(a, 2), b=round(b, 2), at=time.time() - start)
        say(heard=listener.talking if listener.talking is not None else have - 0.7)
        border = cutter.look(have, listener.talking, listener.last) or (total if have >= total else None)
        if border is None:
            time.sleep(0.2)
            continue
        say(border=border, talking=listener.talking is not None and listener.talking < border - 0.2)
        part = wav[int(before * SR):int(border * SR)]
        found = timeline.sounds.find_sounds(timeline.sounds.yamnet_scores(part, yamnet), names, len(part) / SR)
        say(sounds=[s["label"] for s in found], at=time.time() - start)
        before = border


def voice(video, clip, offset, seconds):
    """말 토막이 끝날 때마다 목소리 특징을 뽑아 화자를 묶는다."""
    timeline, wav = load_clip(video, offset, seconds)
    sys.path.insert(0, str(AUDIO / ".cache" / "deps"))
    import numpy as np
    import sherpa_onnx

    model = str(timeline.MODELS / "speaker_embedding.onnx")
    extractor = sherpa_onnx.SpeakerEmbeddingExtractor(
        sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=model, num_threads=2))

    def embed(clip):
        stream = extractor.create_stream()
        stream.accept_waveform(SR, clip)
        stream.input_finished()
        found = np.array(extractor.compute(stream))
        return found / (np.linalg.norm(found) + 1e-9)

    embed(wav[:SR])
    say(ready=True)
    lines = read_input()
    start = next(lines)["start"]
    plain, phone, lengths = [], [], []
    for line in lines:
        if "end" in line:
            return
        a, b = line["cut"]
        plain.append(embed(wav[a:b]))
        phone.append(embed(timeline.voices.phone_band(wav[a:b])))
        lengths.append((b - a) / SR)
        one, two = np.array(plain), np.array(phone)
        alike = (one @ one.T + two @ two.T) / 2
        say(similarity=float(alike[-1, -2]) if len(alike) > 1 else None, a=round(a / SR, 2), b=round(b / SR, 2),
            speakers=[int(k) for k in timeline.voices.group(alike, lengths)], at=time.time() - start)


def text(video, clip, offset, seconds):
    """화면 글자를 1초에 두 번 읽는다."""
    sys.path.insert(0, str(EXPERIMENTS / "screen-text"))
    import av
    import numpy as np
    from ocr import Reader
    from screen_text import FPS, group

    reader = Reader()
    reader.read(np.zeros((1080, 1920, 3), np.uint8))
    say(ready=True)
    go = next(read_input())
    start, total = go["start"], go["total"]
    want, shots = 0.0, []
    with av.open(clip) as box:
        for frame in box.decode(video=0):
            if frame.time >= total:
                break
            if frame.time < want - 1e-3:
                continue
            time.sleep(max(0, start + frame.time - time.time()))
            shots.append((frame.time, reader.read(frame.to_ndarray(format="bgr24"))))
            say(read=frame.time, at=time.time() - start)
            want = (int(frame.time * FPS + 1e-3) + 1) / FPS
    say(texts=group(shots, 1 / FPS, total))


def frame(video, clip, offset, seconds):
    """PEEK 특징을 들어오는 대로 뽑아 두고, 버퍼가 잘리면 점수만 매겨 2초마다 한 장꼴로 고른다."""
    sys.path.insert(0, str(peek_folder()))
    import av
    import numpy as np
    import torch
    from extract import FPS, WINDOW_SECONDS, Peek, Sample, pick, sample_5fps

    peek = Peek(WEIGHTS)

    @torch.inference_mode()
    def features(samples):
        pixels = torch.from_numpy(np.stack([s.pixels for s in samples])).permute(0, 3, 1, 2)
        return peek.visual(pixels.to(peek.device) / 255).float()

    class Scorer:
        """이미 뽑아 둔 특징으로 점수만 매긴다."""

        def __init__(self, ready):
            self.ready = ready

        @torch.inference_mode()
        def score(self, _):
            mask = torch.ones((1, len(self.ready)), dtype=torch.bool, device=peek.device)
            return peek.scorer(self.ready[None], mask)[0].float().cpu().tolist()

    # 처음 보는 장수를 받으면 2~3초 멈춘다. 미리 한 번씩 돌려 둔다
    blank = [Sample(0, 0.0, np.zeros((256, 256, 3), np.uint8), b"")]
    for count in (*range(1, FPS + 1), *range(1, FPS + 1)):
        features(blank * count)
    say(ready=True)

    lines = read_input()
    go = next(lines)
    start, total = go["start"], go["total"]
    borders = queue.Queue()
    threading.Thread(target=lambda: [borders.put(line["border"]) for line in lines], daemon=True).start()
    picked, waiting, window, ready = [], [], [], torch.zeros((0, 512), device=peek.device)

    def flush():
        nonlocal ready
        if waiting:
            ready = torch.cat([ready, features(waiting)])
            waiting.clear()

    def close(upto):
        """upto초 앞에서 고르고, 뒤의 프레임은 다음 버퍼로 넘긴다."""
        nonlocal window, ready
        flush()
        count = sum(s.time < upto for s in window)
        if count:
            first = window[0].tick
            samples = [s._replace(tick=s.tick - first) for s in window[:count]]
            picked.extend(round(s.time, 2) for s, _ in pick(samples, Scorer(ready[:count]), 2))
        window, ready = window[count:], ready[count:]

    def cut(border):
        close(border)
        say(picked=border, at=time.time() - start)

    with av.open(clip) as box:
        for sample in sample_5fps(box):
            if sample.time >= total:
                break
            while (left := start + sample.time - time.time()) > 0:
                try:
                    cut(borders.get(timeout=left))
                except queue.Empty:
                    break
            while not borders.empty():
                cut(borders.get())
            if window and sample.tick - window[0].tick >= WINDOW_SECONDS * FPS:
                close(sample.time)
            window.append(sample)
            waiting.append(sample)
            if len(waiting) >= FPS:
                flush()
    border = 0
    while border < total:
        border = borders.get()
        cut(border)
    say(frames=picked)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    {"speech": speech, "voice": voice, "text": text, "frame": frame}[sys.argv[1]](
        sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5]))
    say(done=True)
