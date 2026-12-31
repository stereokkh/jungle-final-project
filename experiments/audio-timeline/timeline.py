"""영상이나 소리 파일 하나에서 받아쓰기, 화자, 소리를 뽑아 시간표 하나로 합친다."""

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

import sounds
import speakers as voices

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / ".cache" / "models"
QWEN = MODELS / "qwen3-asr-0.6b-int8"
KOREAN = Path(os.environ.get("KOREAN_MODEL", MODELS / "whisper-small-komixv2"))  # 한국어 영상에 쓴다. 다른 언어는 원래 small을 쓴다
# 그래픽카드 계산에 쓰는 cublas64_12.dll이 있는 곳. 따로 받지 않고 frame-select의 PyTorch 것을 빌린다
CUDA = Path(os.environ.get("CUDA_DLLS", ROOT.parent / "frame-select" / ".venv" / "Lib" / "site-packages" / "torch" / "lib"))
SR = 16000
NEAR = 0.5  # 화자 구간 밖의 단어는 이 초 안에 있는 가장 가까운 화자에게 준다
PAUSE = 1.0  # 같은 화자라도 이만큼 쉬면 줄을 나눈다


def load_audio(path):
    import av

    parts = []
    with av.open(str(path)) as box:
        if not box.streams.audio:
            raise ValueError("소리가 없는 파일입니다.")
        resampler = av.AudioResampler(format="flt", layout="mono", rate=SR)
        for frame in box.decode(audio=0):
            parts += [f.to_ndarray().reshape(-1) for f in resampler.resample(frame)]
        parts += [f.to_ndarray().reshape(-1) for f in resampler.resample(None)]
    return np.concatenate(parts).astype(np.float32) if parts else np.zeros(0, np.float32)


def korean_words(wav):
    """그래픽카드로 받아쓴다. 이 PC(MX450)에서 CPU보다 약 2.8배 빠르다. 쓸 수 없으면 CPU로 한다."""
    import ctranslate2

    if os.environ.get("DEVICE") != "cpu" and (os.name != "nt" or (CUDA / "cublas64_12.dll").is_file()) and ctranslate2.get_cuda_device_count():
        os.environ["PATH"] = f"{CUDA}{os.pathsep}{os.environ['PATH']}"
        try:
            return komix_words(wav, "cuda", "int8_float16")
        except RuntimeError as e:  # 그래픽 메모리가 모자랄 때도 여기로 온다
            print(f"그래픽카드로 받아쓰지 못해 CPU로 다시 합니다: {e}", file=sys.stderr)
    return komix_words(wav, "cpu", "int8")


def komix_words(wav, device, compute_type):
    """komixv2는 짧은 말 한 토막씩 배운 모델이라, 이어 붙여 주면 앞 대사를 통째로 빠뜨린다.

    그래서 말 구간마다 따로 받아쓴다. 구간 끝의 조용한 꼬리는 없는 말을 지어내므로 다시 받아쓰지 않는다.
    """
    from faster_whisper import WhisperModel
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    whisper = WhisperModel(str(KOREAN), device=device, compute_type=compute_type, cpu_threads=4)
    options = VadOptions(min_silence_duration_ms=500, speech_pad_ms=200, max_speech_duration_s=28)
    words = []
    for n, part in enumerate(get_speech_timestamps(wav, options)):
        found, _ = whisper.transcribe(wav[part["start"]:part["end"]], language="ko", beam_size=5,
                                      word_timestamps=True, without_timestamps=True, vad_filter=False,
                                      condition_on_previous_text=False)
        first = None
        for s in found:
            first = s.seek if first is None else first
            if s.seek != first:
                break
            words += [(w, part["start"] / SR, n) for w in s.words if w.word.strip()]
    return [{"start": round(float(w.start) + at, 2), "end": round(float(w.end) + at, 2), "text": w.word, "sentence": n}
            for w, at, n in words]


# 아래 세 함수는 각각 다른 프로세스에서 돈다. sherpa-onnx와 onnxruntime이 같은 이름의 DLL을 써서
# 한 프로세스에 함께 올리면 부딪힐 수 있다.
def transcribe(wav, model, language):
    """단어들, 언어, 쓴 모델. 모델을 정하지 않으면 한국어는 komixv2, 나머지는 small로 받아쓴다."""
    if model == "komixv2" or (not model and language == "ko"):
        return korean_words(wav), "ko", KOREAN.name
    from faster_whisper import WhisperModel

    whisper = WhisperModel(model or "small", device="cpu", compute_type="int8", cpu_threads=4)
    segments, info = whisper.transcribe(wav, language=language, word_timestamps=True, vad_filter=True,
                                        condition_on_previous_text=False, beam_size=10)
    if not model and info.language == "ko":  # 언어만 정해진 때라 아직 받아쓰지 않았다
        del whisper, segments
        return korean_words(wav), "ko", KOREAN.name
    words = [{"start": round(float(w.start), 2), "end": round(float(w.end), 2), "text": w.word, "sentence": n}
             for n, s in enumerate(segments) for w in s.words]
    return words, info.language, Path(model or "small").name


def speech_parts(wav):
    """말이 있는 구간 (시작, 끝) 초."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    options = VadOptions(min_silence_duration_ms=500, speech_pad_ms=200, max_speech_duration_s=20)
    return [(p["start"] / SR, p["end"] / SR) for p in get_speech_timestamps(wav, options)]


def split_by_speaker(parts, turns, shortest=0.3):
    """말 구간을 화자가 바뀌는 곳에서 한 번 더 나눈다."""
    changes = [(a["end"] + b["start"]) / 2 for a, b in zip(turns, turns[1:]) if a["speaker"] != b["speaker"]]
    out = []
    for start, end in parts:
        for t in sorted(changes):
            if start + shortest <= t <= end - shortest:
                out.append((start, t))
                start = t
        out.append((start, end))
    return out


def is_foreign(text, language):
    """한국어로 정했는데 한자·가나만 나온 줄. 아주 짧은 소리에서 이런 말을 지어낸다."""
    return language == "ko" and bool(re.search("[぀-ヿ一-鿿]", text)) and not re.search("[가-힣]", text)


def copies_hint(text, hint, enough=10):
    """장면 설명을 대사처럼 베껴 적었는지. 설명과 글자가 길게 이어서 같으면 그렇다고 본다."""
    a, b = (re.sub(r"\W", "", x) for x in (text, hint))
    if len(b) < enough and " " not in hint.strip():  # 이름 하나만 적었다면 대사에 나오는 것이 정상이다
        return False
    same = SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b)).size
    return 0 < min(enough, len(b)) <= same


def qwen_words(wav, parts, language, hint):
    """Qwen3-ASR은 단어 시각을 주지 않으므로 구간 하나를 통째로 한 단어처럼 다룬다."""
    sys.path.insert(0, str(ROOT / ".cache" / "deps"))
    import sherpa_onnx as so

    model = so.OfflineRecognizer.from_qwen3_asr(
        conv_frontend=str(QWEN / "conv_frontend.onnx"), encoder=str(QWEN / "encoder.int8.onnx"),
        decoder=str(QWEN / "decoder.int8.onnx"), tokenizer=str(QWEN / "tokenizer"), num_threads=4,
        max_total_len=1024, max_new_tokens=200)

    def listen(start, end, hint):
        stream = model.create_stream()
        if language:
            stream.set_option("language", {"ko": "Korean", "en": "English"}[language])
        if hint:
            stream.set_option("hotwords", hint)  # 이름과 달리 모델의 배경 설명 자리에 글 그대로 들어간다
        stream.accept_waveform(SR, wav[int(start * SR):int(end * SR)])
        model.decode_stream(stream)
        return stream.result.text.strip()

    words = []
    for n, (start, end) in enumerate(parts):
        text = listen(start, end, hint)
        if hint and copies_hint(text, hint):
            text = listen(start, end, "")
        if text and not is_foreign(text, language):
            words.append({"start": round(start, 2), "end": round(end, 2), "text": " " + text, "sentence": n})
    return words


def find_speakers(wav, count, same):
    sys.path.insert(0, str(ROOT / ".cache" / "deps"))
    import sherpa_onnx as so

    voice = so.SpeakerEmbeddingExtractorConfig(model=str(MODELS / "speaker_embedding.onnx"), num_threads=2)
    config = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(
                model=str(MODELS / "speaker_segmentation.onnx")), num_threads=2),
        embedding=voice, clustering=so.FastClusteringConfig(num_clusters=-1, threshold=0.7),
        min_duration_on=0.3, min_duration_off=0.5)
    result = so.OfflineSpeakerDiarization(config).process(wav).sort_by_start_time()
    # 누가 말했는지는 다시 묶는다. sherpa의 묶기는 전화 목소리를 다른 사람으로 나눈다.
    turns = [{"start": round(r.start, 2), "end": round(r.end, 2)} for r in result]
    if not turns:
        return []
    extractor = so.SpeakerEmbeddingExtractor(voice)

    def embed(clip):
        stream = extractor.create_stream()
        stream.accept_waveform(SR, clip)
        stream.input_finished()
        return np.array(extractor.compute(stream))

    sim = voices.similarity([wav[int(t["start"] * SR):int(t["end"] * SR)] for t in turns], embed)
    labels = voices.group(sim, [t["end"] - t["start"] for t in turns], count, same)
    return [{**t, "speaker": k} for t, k in zip(turns, labels)]


def detect_sounds(wav):
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(MODELS / "yamnet_wave15600.onnx"), options,
                                   providers=["CPUExecutionProvider"])
    names = sounds.load_names(MODELS / "yamnet_class_map.csv")
    return sounds.find_sounds(sounds.yamnet_scores(wav, session), names, len(wav) / SR)


def overlapping(word, turns):
    """단어와 가장 길게 겹친 화자. 없으면 None."""
    shared = {}
    for t in turns:
        overlap = min(word["end"], t["end"]) - max(word["start"], t["start"])
        if overlap > 0:
            shared[t["speaker"]] = shared.get(t["speaker"], 0) + overlap
    return max(shared, key=shared.get) if shared else None


def speaker_of(word, turns, sentence=()):
    """겹친 화자. 없으면 같은 문장에서 가장 많이 말한 화자, 그다음 가까운 화자, 그것도 없으면 None."""
    who = overlapping(word, turns)
    if who is not None:
        return who
    others = [x for x in (overlapping(w, turns) for w in sentence) if x is not None]
    if others:
        return max(others, key=others.count)
    gaps = [(max(t["start"] - word["end"], word["start"] - t["end"]), t["speaker"]) for t in turns]
    return min(gaps)[1] if gaps and min(gaps)[0] <= NEAR else None


def make_lines(words, turns):
    """단어를 화자가 바뀌거나 문장이 끝나거나 오래 쉰 곳에서 끊어 줄로 만든다."""
    lines = []
    for w in words:
        who = speaker_of(w, turns, [x for x in words if x.get("sentence") == w.get("sentence")])
        last = lines[-1] if lines else None
        if (last and last["speaker"] == who and w["start"] - last["end"] < PAUSE
                and not last["text"].rstrip().endswith((".", "?", "!"))):
            last["end"], last["text"] = w["end"], last["text"] + w["text"]
        else:
            lines.append({"start": w["start"], "end": w["end"], "speaker": who, "text": w["text"]})
    # 화자 번호는 말한 순서대로 1부터 다시 붙인다.
    order = {}
    for line in lines:
        if line["speaker"] is not None:
            line["speaker"] = order.setdefault(line["speaker"], len(order) + 1)
        line["text"] = line["text"].strip()
    return lines


def merge(lines, found):
    rows = [{"type": "speech", **x} for x in lines]
    for s in found:
        during = any(min(s["end"], x["end"]) > max(s["start"], x["start"]) for x in lines)
        rows.append({"type": "sound", **s, "during_speech": during})
    return sorted(rows, key=lambda r: (r["start"], r["type"] == "sound", r["end"]))


def to_text(rows):
    out = []
    for r in rows:
        if r["type"] == "speech":
            who = f"화자 {r['speaker']}" if r["speaker"] else "화자 모름"
            body = f"{who}: {r['text']}"
        else:
            also = f", {', '.join(r['also'])}" if r["also"] else ""
            body = f"[{r['label']}{also}] {r['score']:.2f}" + (" (말과 겹침)" if r["during_speech"] else "")
        out.append(f"{r['start']:7.2f}~{r['end']:7.2f}  {body}")
    return "\n".join(out)


def run(path, model=None, language=None, speakers=None, same=voices.SAME, hint=""):
    wav = load_audio(path)
    t0 = time.perf_counter()
    with ProcessPoolExecutor(3) as pool:
        qwen = model == "qwen3"
        said = pool.submit(speech_parts, wav) if qwen else pool.submit(transcribe, wav, model, language)
        who = pool.submit(find_speakers, wav, speakers, same)
        heard = pool.submit(detect_sounds, wav)
        turns, found = who.result(), heard.result()
        if qwen:  # 화자가 바뀌는 곳을 알아야 나눌 수 있어서 화자 구분이 끝난 뒤에 받아쓴다
            parts = split_by_speaker(said.result(), turns)
            words = pool.submit(qwen_words, wav, parts, language, hint).result()
            lang, used = language or "자동", QWEN.name
        else:
            words, lang, used = said.result()
    lines = make_lines(words, turns)
    return {
        "file": Path(path).name, "duration": round(len(wav) / SR, 2), "language": lang, "model": used,
        "hint": hint if qwen else "",
        "seconds_taken": round(time.perf_counter() - t0, 1),
        "speaker_count": len({x["speaker"] for x in lines if x["speaker"]}),
        "timeline": merge(lines, found), "speaker_turns": turns, "words": words,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file")
    p.add_argument("-o", "--out", help="결과 JSON 경로 (기본: out/파일이름.json)")
    p.add_argument("--language", help="ko, en 등. 비우면 자동으로 알아낸다")
    p.add_argument("--speakers", type=int, help="말하는 사람 수를 알면 적는다")
    p.add_argument("--same", type=float, default=voices.SAME, help="클수록 화자를 많이 나눈다")
    p.add_argument("--model", help="qwen3, komixv2, small. 비우면 한국어는 komixv2, 나머지는 small")
    p.add_argument("--hint", default="", help="나올 단어나 이름. qwen3에만 쓴다")
    a = p.parse_args()
    if a.model == "qwen3" and a.language not in (None, "ko", "en"):
        p.error("qwen3의 언어는 ko, en만 됩니다.")
    if not Path(a.file).is_file():
        p.error(f"파일이 없습니다: {a.file}")
    result = run(a.file, a.model, a.language, a.speakers, a.same, a.hint)
    out = Path(a.out) if a.out else ROOT / "out" / (Path(a.file).stem + ".json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    text = to_text(result["timeline"])
    out.with_suffix(".txt").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\n{result['duration']}초 소리, 처리 {result['seconds_taken']}초, 언어 {result['language']}, "
          f"화자 {result['speaker_count']}명 → {out}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
