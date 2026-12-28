#!/usr/bin/env python3
"""
대사(dialogue) 5 + 효과음(sfx) 5 + 음악(bgm) 5 = 15구간 테스트 WAV와
정답 타임스탬프 JSON(output/ground_truth.json)을 생성한다.
WAV 파일은 .gitignore 규칙(*.wav, .cache/)에 따라 .cache/ 아래에 저장된다.
"""

import argparse
import json
import urllib.request
import wave
from pathlib import Path
import numpy as np

SR = 16000
ROOT = Path(__file__).resolve().parent
CACHE_RAW = ROOT / ".cache" / "raw_samples"

SOURCES = {
    "speech_about.wav": "https://raw.githubusercontent.com/Azure-Samples/cognitive-services-speech-sdk/master/sampledata/audiofiles/aboutSpeechSdk.wav",
    "speech_katiesteve.wav": "https://raw.githubusercontent.com/Azure-Samples/cognitive-services-speech-sdk/master/sampledata/audiofiles/katiesteve.wav",
    "speech_service.wav": "https://raw.githubusercontent.com/Azure-Samples/cognitive-services-speech-sdk/master/sampledata/audiofiles/speechService.wav",
    "speech_silero.wav": "https://raw.githubusercontent.com/snakers4/silero-vad/master/tests/data/test.wav",
    "ina_musanmix.wav": "https://raw.githubusercontent.com/ina-foss/inaSpeechSegmenter/master/media/musanmix.wav",
    "pyaa_beat_small.wav": "https://raw.githubusercontent.com/tyiannak/pyAudioAnalysis/master/pyAudioAnalysis/data/beat/small.wav",
    "pyaa_doremi.wav": "https://raw.githubusercontent.com/tyiannak/pyAudioAnalysis/master/pyAudioAnalysis/data/doremi.wav",
    "1-101336-A-30.wav": "https://raw.githubusercontent.com/karolpiczak/ESC-50/master/audio/1-101336-A-30.wav",
    "1-20133-A-39.wav": "https://raw.githubusercontent.com/karolpiczak/ESC-50/master/audio/1-20133-A-39.wav",
    "1-13613-A-37.wav": "https://raw.githubusercontent.com/karolpiczak/ESC-50/master/audio/1-13613-A-37.wav",
    "1-31482-A-42.wav": "https://raw.githubusercontent.com/karolpiczak/ESC-50/master/audio/1-31482-A-42.wav",
    "1-17367-A-10.wav": "https://raw.githubusercontent.com/karolpiczak/ESC-50/master/audio/1-17367-A-10.wav",
}

# (cueType, detail, filename, offset_sec, dur_sec)
# ina_musanmix.wav 구간 근거: musanmix-smn-gender.TextGrid (0~22.48s music, 63.34~68.26s male speech)
PLAN = [
    ("dialogue", "azure_about_speech", "speech_about.wav", 2.0, 4.0),
    ("sfx", "door_wood_knock", "1-101336-A-30.wav", 0.0, 4.0),
    ("bgm", "musan_music_1", "ina_musanmix.wav", 0.5, 4.0),
    ("dialogue", "azure_katiesteve", "speech_katiesteve.wav", 1.0, 4.0),
    ("sfx", "glass_breaking", "1-20133-A-39.wav", 0.0, 4.0),
    ("bgm", "musan_music_2", "ina_musanmix.wav", 7.0, 4.0),
    ("dialogue", "azure_speech_service", "speech_service.wav", 2.0, 4.0),
    ("sfx", "clock_alarm", "1-13613-A-37.wav", 0.0, 4.0),
    ("bgm", "musan_music_3", "ina_musanmix.wav", 15.0, 4.0),
    ("dialogue", "silero_test_speech", "speech_silero.wav", 2.0, 4.0),
    ("sfx", "siren", "1-31482-A-42.wav", 0.0, 4.0),
    ("bgm", "pyaa_beat_music", "pyaa_beat_small.wav", 1.0, 4.0),
    ("dialogue", "musan_male_speech", "ina_musanmix.wav", 63.5, 4.0),
    ("sfx", "rain", "1-17367-A-10.wav", 0.0, 4.0),
    ("bgm", "pyaa_doremi_music", "pyaa_doremi.wav", 1.0, 4.0),
]


def ensure_file(name: str, local_dirs: list[Path]) -> Path:
    for d in local_dirs:
        cand = d / name
        if cand.exists():
            return cand
    dest = CACHE_RAW / name
    if dest.exists():
        return dest
    CACHE_RAW.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(SOURCES[name], headers={"User-Agent": "Mozilla/5.0"})
    dest.write_bytes(urllib.request.urlopen(req, timeout=30).read())
    return dest


def load_slice_16k(path: Path, offset_sec: float, dur_sec: float) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        sr, ch, sw = wf.getframerate(), wf.getnchannels(), wf.getsampwidth()
        if sw != 2:
            raise ValueError(f"16-bit PCM WAV만 지원합니다: {path}")
        raw = wf.readframes(wf.getnframes())
    pcm = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        pcm = pcm.reshape(-1, ch).mean(axis=1)
    if sr != SR:
        x_old = np.linspace(0, len(pcm) - 1, num=len(pcm))
        x_new = np.linspace(0, len(pcm) - 1, num=int(round(len(pcm) * SR / sr)))
        pcm = np.interp(x_new, x_old, pcm).astype(np.float32)
    s0 = int(round(offset_sec * SR))
    s1 = s0 + int(round(dur_sec * SR))
    seg = pcm[s0:s1]
    if len(seg) < int(round(dur_sec * SR)):
        seg = np.pad(seg, (0, int(round(dur_sec * SR)) - len(seg)))
    return seg


def main() -> None:
    parser = argparse.ArgumentParser(description="15구간 3분류 테스트 WAV + 정답 JSON 생성")
    parser.add_argument("--local-dir", action="append", default=[], help="이미 내려받은 WAV 검색 폴더")
    parser.add_argument("--gap-sec", type=float, default=0.5, help="구간 사이 무음 길이(초)")
    parser.add_argument("--wav-out", default=str(ROOT / ".cache" / "test_15seg.wav"))
    parser.add_argument("--gt-out", default=str(ROOT / "output" / "ground_truth.json"))
    args = parser.parse_args()

    local_dirs = [Path(p) for p in args.local_dir]
    gap = np.zeros(int(round(args.gap_sec * SR)), dtype=np.float32)
    chunks: list[np.ndarray] = []
    gt: list[dict] = []
    cursor = 0

    for idx, (cue_type, detail, fname, off, dur) in enumerate(PLAN, start=1):
        wav_path = ensure_file(fname, local_dirs)
        seg = load_slice_16k(wav_path, off, dur)
        start_ms = int(round(cursor * 1000.0 / SR))
        chunks.append(seg)
        cursor += len(seg)
        end_ms = int(round(cursor * 1000.0 / SR))
        gt.append({
            "id": idx,
            "startMs": start_ms,
            "endMs": end_ms,
            "cueType": cue_type,
            "detail": detail,
            "sourceFile": fname,
        })
        if idx < len(PLAN) and len(gap) > 0:
            chunks.append(gap)
            cursor += len(gap)

    full = np.clip(np.concatenate(chunks) * 32767.0, -32768, 32767).astype("<i2")
    wav_out, gt_out = Path(args.wav_out), Path(args.gt_out)
    wav_out.parent.mkdir(parents=True, exist_ok=True)
    gt_out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav_out), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(full.tobytes())
    gt_out.write_text(json.dumps(gt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"생성 완료: {wav_out} ({cursor / SR:.2f}초, {len(gt)}구간) / {gt_out}")


if __name__ == "__main__":
    main()
