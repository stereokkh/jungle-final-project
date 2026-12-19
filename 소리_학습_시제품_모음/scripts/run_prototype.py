#!/usr/bin/env python3
"""
대사(dialogue) · 효과음(sfx) · 음악(bgm) 구분 시제품 실행 + 채점 스크립트.
- 지원 백엔드:
  * yamnet           : TensorFlow Hub YAMNet (521 AudioSet 클래스, CPU 가능)
  * panns            : panns_inference SoundEventDetection (527 AudioSet 클래스)
  * ina              : inaSpeechSegmenter (speech / music / noise 구간 분할)
  * clap             : LAION-CLAP 제로샷 오디오 분류 (텍스트 후보 기반)
  * sensevoice       : FunAudioLLM SenseVoiceSmall (한국어 STT + 감정 + 이벤트)
  * energy-baseline  : 외부 ML 패키지 없이 JSON 출력·채점 파이프라인 점검용 단순 에너지 기준선

사용 예:
  python scripts/run_prototype.py --audio sample_output/test_audio.wav --backend yamnet --gt sample_output/ground_truth.json --out sample_output/prediction.json
"""

import argparse
import array
import csv
import json
import math
import sys
import time
import wave
from pathlib import Path

SPEECH_KEYWORDS = (
    "speech",
    "conversation",
    "narration",
    "monologue",
    "whispering",
    "shout",
    "screaming",
    "yell",
    "babbling",
)

MUSIC_KEYWORDS = (
    "music",
    "singing",
    "song",
    "musical instrument",
    "piano",
    "guitar",
    "violin",
    "drum",
    "orchestra",
    "choir",
    "rapping",
    "soundtrack",
)


def map_audioset_to_cue_type(label: str) -> str:
    low = label.lower()
    if any(k in low for k in SPEECH_KEYWORDS):
        return "dialogue"
    if any(k in low for k in MUSIC_KEYWORDS):
        return "bgm"
    return "sfx"


def merge_frames_to_segments(
    frames: list[dict], min_dur_ms: int = 300
) -> list[dict]:
    """연속된 같은 cueType 프레임을 구간으로 합친다."""
    if not frames:
        return []
    merged: list[dict] = []
    cur = dict(frames[0])
    scores = [cur.get("confidence", 1.0)]
    for fr in frames[1:]:
        if fr["cueType"] == cur["cueType"] and fr["startMs"] <= cur["endMs"] + 250:
            cur["endMs"] = max(cur["endMs"], fr["endMs"])
            scores.append(fr.get("confidence", 1.0))
            if fr.get("confidence", 0) > cur.get("confidence", 0):
                cur["detail"] = fr["detail"]
                cur["confidence"] = fr["confidence"]
        else:
            if cur["endMs"] - cur["startMs"] >= min_dur_ms:
                cur["confidence"] = round(sum(scores) / len(scores), 4)
                merged.append(cur)
            cur = dict(fr)
            scores = [cur.get("confidence", 1.0)]
    if cur["endMs"] - cur["startMs"] >= min_dur_ms:
        cur["confidence"] = round(sum(scores) / len(scores), 4)
        merged.append(cur)
    for i, seg in enumerate(merged, start=1):
        seg["id"] = i
    return merged


def run_energy_baseline(audio_path: Path) -> list[dict]:
    """외부 ML 패키지 설치 전 파이프라인·채점 검증용 에너지 기반 구간 분리기(AI 분류 모델 아님)."""
    with wave.open(str(audio_path), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        if sw != 2:
            raise ValueError("16-bit PCM WAV만 지원합니다.")
        raw = wf.readframes(wf.getnframes())
    samples = array.array("h")
    samples.frombytes(raw)
    if sys.byteorder != "little":
        samples.byteswap()
    if nch > 1:
        samples = array.array("h", samples[::nch])

    win = int(sr * 0.2)
    frames = []
    for start in range(0, len(samples), win):
        chunk = samples[start : start + win]
        if not chunk:
            continue
        rms = math.sqrt(sum(s * s for s in chunk) / len(chunk)) / 32768.0
        if rms < 0.008:
            continue
        start_ms = int(round(start * 1000.0 / sr))
        end_ms = int(round((start + len(chunk)) * 1000.0 / sr))
        frames.append(
            {
                "startMs": start_ms,
                "endMs": end_ms,
                "cueType": "sfx",
                "detail": "active_sound_baseline",
                "confidence": round(min(1.0, rms * 5.0), 4),
            }
        )
    return merge_frames_to_segments(frames, min_dur_ms=300)


def run_yamnet(audio_path: Path) -> list[dict]:
    import numpy as np
    import tensorflow_hub as hub

    with wave.open(str(audio_path), "rb") as wf:
        sr = wf.getframerate()
        if sr != 16000 or wf.getnchannels() != 1:
            raise ValueError("YAMNet 백엔드는 16 kHz 모노 WAV가 필요합니다. build_test_audio.py 출력 또는 ffmpeg 변환 파일을 쓰세요.")
        wav_data = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0

    model = hub.load("https://tfhub.dev/google/yamnet/1")
    class_map_path = model.class_map_path().numpy().decode("utf-8")
    with open(class_map_path, "r", encoding="utf-8") as f:
        names = [row["display_name"] for row in csv.DictReader(f)]

    scores, _, _ = model(wav_data)
    scores_np = scores.numpy()
    hop_ms = 480
    frames = []
    for i, row in enumerate(scores_np):
        top_idx = int(np.argmax(row))
        conf = float(row[top_idx])
        label = names[top_idx]
        if label.lower() == "silence" or conf < 0.15:
            continue
        frames.append(
            {
                "startMs": i * hop_ms,
                "endMs": (i + 1) * hop_ms + 480,
                "cueType": map_audioset_to_cue_type(label),
                "detail": label,
                "confidence": round(conf, 4),
            }
        )
    return merge_frames_to_segments(frames, min_dur_ms=400)


def run_panns(audio_path: Path) -> list[dict]:
    import librosa
    import numpy as np
    from panns_inference import SoundEventDetection, labels

    audio, _ = librosa.load(str(audio_path), sr=32000, mono=True)
    sed = SoundEventDetection(checkpoint_path=None, device="cpu")
    framewise = sed.inference(audio[None, :])[0]  # (T, 527), ~100 frames/sec
    step = 20  # 200ms 창 평균
    frames = []
    for i in range(0, len(framewise), step):
        block = framewise[i : i + step].mean(axis=0)
        top_idx = int(np.argmax(block))
        conf = float(block[top_idx])
        label = labels[top_idx]
        if label.lower() == "silence" or conf < 0.15:
            continue
        frames.append(
            {
                "startMs": i * 10,
                "endMs": (i + len(framewise[i : i + step])) * 10,
                "cueType": map_audioset_to_cue_type(label),
                "detail": label,
                "confidence": round(conf, 4),
            }
        )
    return merge_frames_to_segments(frames, min_dur_ms=400)


def run_ina(audio_path: Path) -> list[dict]:
    from inaSpeechSegmenter import Segmenter

    seg = Segmenter(vad_engine="smn", detect_gender=False)
    raw_segs = seg(str(audio_path))
    label_map = {"speech": "dialogue", "music": "bgm", "noise": "sfx"}
    out = []
    for label, start_s, end_s in raw_segs:
        if label == "noEnergy":
            continue
        out.append(
            {
                "id": len(out) + 1,
                "startMs": int(round(start_s * 1000)),
                "endMs": int(round(end_s * 1000)),
                "cueType": label_map.get(label, "sfx"),
                "detail": label,
                "confidence": 1.0,
            }
        )
    return out


def run_clap(audio_path: Path) -> list[dict]:
    import librosa
    from transformers import pipeline

    audio, sr = librosa.load(str(audio_path), sr=48000, mono=True)
    clf = pipeline(task="zero-shot-audio-classification", model="laion/clap-htsat-unfused")
    candidates = [
        "human speech talking",
        "background music playing",
        "door knocking or slamming",
        "telephone ringing or alarm",
        "glass breaking or crash",
        "siren or car horn",
        "rain or thunderstorm",
        "clapping or laughing",
    ]
    win_sec = 2.0
    win = int(sr * win_sec)
    frames = []
    for start in range(0, len(audio), win):
        chunk = audio[start : start + win]
        if len(chunk) < sr // 2:
            continue
        res = clf(chunk, candidate_labels=candidates)[0]
        label = res["label"]
        cue_type = "dialogue" if "speech" in label else "bgm" if "music" in label else "sfx"
        frames.append(
            {
                "startMs": int(round(start * 1000.0 / sr)),
                "endMs": int(round((start + len(chunk)) * 1000.0 / sr)),
                "cueType": cue_type,
                "detail": label,
                "confidence": round(float(res["score"]), 4),
            }
        )
    return merge_frames_to_segments(frames, min_dur_ms=400)


def run_sensevoice(audio_path: Path) -> list[dict]:
    from funasr import AutoModel

    model = AutoModel(model="iic/SenseVoiceSmall", device="cpu")
    res = model.generate(input=str(audio_path), language="auto", use_itn=True)
    text = res[0].get("text", "") if res else ""
    with wave.open(str(audio_path), "rb") as wf:
        dur_ms = int(round(wf.getnframes() * 1000.0 / wf.getframerate()))
    cue_type = "bgm" if "<|BGM|>" in text else "dialogue"
    return [
        {
            "id": 1,
            "startMs": 0,
            "endMs": dur_ms,
            "cueType": cue_type,
            "detail": text,
            "confidence": 1.0,
        }
    ]


def evaluate_segments(gt_segments: list[dict], pred_segments: list[dict]) -> dict:
    """각 정답 구간과 가장 길게 겹치는 예측 구간의 cueType 일치 여부를 채점한다."""
    matched = 0
    rows = []
    for g in gt_segments:
        gs, ge = g["startMs"], g["endMs"]
        overlap_by_type: dict[str, int] = {}
        for p in pred_segments:
            ov = min(ge, p["endMs"]) - max(gs, p["startMs"])
            if ov > 0:
                overlap_by_type[p["cueType"]] = overlap_by_type.get(p["cueType"], 0) + ov
        if overlap_by_type:
            pred_type = max(overlap_by_type.items(), key=lambda kv: kv[1])[0]
        else:
            pred_type = "none"
        ok = pred_type == g["cueType"]
        if ok:
            matched += 1
        rows.append(
            {
                "id": g["id"],
                "startMs": gs,
                "endMs": ge,
                "expected": g["cueType"],
                "expectedDetail": g.get("detail", ""),
                "predicted": pred_type,
                "correct": ok,
            }
        )
    total = len(gt_segments)
    return {
        "matched": matched,
        "total": total,
        "accuracyPct": round((matched * 100.0 / total), 2) if total else 0.0,
        "details": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="대사·효과음·음악 구분 시제품 실행 + 채점기")
    parser.add_argument("--audio", required=True, help="입력 WAV 경로")
    parser.add_argument(
        "--backend",
        default="yamnet",
        choices=["yamnet", "panns", "ina", "clap", "sensevoice", "energy-baseline"],
        help="사용할 분류 백엔드",
    )
    parser.add_argument("--gt", default="", help="선택: 정답 타임스탬프 JSON(ground_truth.json)")
    parser.add_argument("--out", default="sample_output/prediction.json", help="예측 구간 JSON 저장 경로")
    args = parser.parse_args()

    audio_path = Path(args.audio)
    if not audio_path.exists():
        print(f"오디오 파일을 찾지 못했습니다: {audio_path}", file=sys.stderr)
        return 1

    runners = {
        "yamnet": run_yamnet,
        "panns": run_panns,
        "ina": run_ina,
        "clap": run_clap,
        "sensevoice": run_sensevoice,
        "energy-baseline": run_energy_baseline,
    }

    t0 = time.perf_counter()
    try:
        preds = runners[args.backend](audio_path)
    except ImportError as exc:
        print(f"필수 패키지가 설치되어 있지 않습니다 ({args.backend}): {exc}", file=sys.stderr)
        print("requirements.txt의 해당 백엔드 패키지를 먼저 설치해 주세요.", file=sys.stderr)
        return 2
    elapsed = round(time.perf_counter() - t0, 3)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(preds, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[{args.backend}] 구간 수: {len(preds)}개 | 처리 시간: {elapsed:.3f}초 -> {out_path}")

    if args.gt:
        gt_segments = json.loads(Path(args.gt).read_text(encoding="utf-8"))
        report = evaluate_segments(gt_segments, preds)
        report["backend"] = args.backend
        report["elapsedSec"] = elapsed
        report["predictedCount"] = len(preds)
        metrics_path = out_path.with_name("metrics.json")
        metrics_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"채점 결과: {report['matched']}/{report['total']} ({report['accuracyPct']}%) | 저장: {metrics_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
