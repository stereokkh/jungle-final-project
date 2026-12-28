#!/usr/bin/env python3
"""
YAMNet ONNX(521 AudioSet 클래스, Apache-2.0)로 오디오를 대사(dialogue)·효과음(sfx)·음악(bgm)
구간 JSON으로 분류하고, 정답 JSON 대비 맞은 개수/전체와 처리 시간을 측정한다.
"""

import argparse
import csv
import hashlib
import json
import time
import urllib.request
import wave
from pathlib import Path
import numpy as np
import onnxruntime as ort

SR = 16000
WIN = 15600  # 0.975초 (YAMNet 표준 입력 길이)
HOP = 7800   # 0.4875초 (50% 겹침)
ROOT = Path(__file__).resolve().parent

MODEL_URL = "https://huggingface.co/bragigmbh/yamnet-onnx/resolve/main/yamnet_wave15600.onnx"
MODEL_SHA256 = "eeb6971b50009526c918a324b8816c83b266856830c375cb3181efbce0f727a3"
MAP_URL = "https://huggingface.co/bragigmbh/yamnet-onnx/resolve/main/yamnet_class_map.csv"

# Google YAMNet(AudioSet 521) 공식 인덱스 블록 기준 분류
DIALOGUE_IDX = np.array(list(range(0, 13)), dtype=np.int64)              # Speech ~ Whispering
BGM_IDX = np.array(list(range(24, 33)) + list(range(132, 277)), dtype=np.int64)  # Singing + Music ~ Scary music
SILENCE_IDX = 494
ENV_META_IDX = set(range(500, 506))  # Inside/Outside room 메타 태그 제외
EXCLUDED = set(DIALOGUE_IDX.tolist()) | set(BGM_IDX.tolist()) | {SILENCE_IDX} | ENV_META_IDX
SFX_IDX = np.array([i for i in range(521) if i not in EXCLUDED], dtype=np.int64)


def ensure_model(model_dir: Path) -> tuple[Path, Path]:
    model_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = model_dir / "yamnet_wave15600.onnx"
    csv_path = model_dir / "yamnet_class_map.csv"
    if not onnx_path.exists():
        req = urllib.request.Request(MODEL_URL, headers={"User-Agent": "Mozilla/5.0"})
        onnx_path.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    digest = hashlib.sha256(onnx_path.read_bytes()).hexdigest()
    if digest != MODEL_SHA256:
        raise ValueError(f"ONNX SHA256 불일치: {digest}")
    if not csv_path.exists():
        req = urllib.request.Request(MAP_URL, headers={"User-Agent": "Mozilla/5.0"})
        csv_path.write_bytes(urllib.request.urlopen(req, timeout=30).read())
    return onnx_path, csv_path


def load_wav_16k(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        if wf.getframerate() != SR or wf.getnchannels() != 1 or wf.getsampwidth() != 2:
            raise ValueError("16 kHz 모노 16-bit PCM WAV가 필요합니다.")
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0


def classify_frames(wav: np.ndarray, sess: ort.InferenceSession, names: list[str]) -> list[dict]:
    in_name = sess.get_inputs()[0].name
    raw_frames: list[dict | None] = []
    for start in range(0, max(1, len(wav) - WIN + 1), HOP):
        chunk = wav[start : start + WIN]
        if len(chunk) < WIN:
            chunk = np.pad(chunk, (0, WIN - len(chunk)))
        rms = float(np.sqrt(np.mean(chunk * chunk)))
        if rms < 0.004:
            raw_frames.append(None)
            continue
        scores = sess.run(["scores"], {in_name: chunk})[0][0]
        if float(scores[SILENCE_IDX]) >= 0.5:
            raw_frames.append(None)
            continue

        d_idx = int(DIALOGUE_IDX[int(np.argmax(scores[DIALOGUE_IDX]))])
        b_idx = int(BGM_IDX[int(np.argmax(scores[BGM_IDX]))])
        s_idx = int(SFX_IDX[int(np.argmax(scores[SFX_IDX]))])
        cand = [
            ("dialogue", float(scores[d_idx]), names[d_idx]),
            ("bgm", float(scores[b_idx]), names[b_idx]),
            ("sfx", float(scores[s_idx]), names[s_idx]),
        ]
        cue_type, conf, detail = max(cand, key=lambda x: x[1])
        if conf < 0.12:
            raw_frames.append(None)
            continue
        # 50% 겹침 창(WIN)의 중심 HOP 구간을 배정해 구간이 서로 겹치지 않게 한다.
        margin = (WIN - HOP) // 2
        s_ms = int(round((start + margin) * 1000.0 / SR))
        e_ms = int(round((start + margin + HOP) * 1000.0 / SR))
        raw_frames.append({
            "startMs": s_ms,
            "endMs": e_ms,
            "cueType": cue_type,
            "detail": detail,
            "confidence": round(conf, 4),
        })

    # 3프레임 다수결 평활화: 단일 프레임 튐(예: 노크 사이 1프레임 드럼 오인식)을 완화한다.
    smoothed: list[dict] = []
    n = len(raw_frames)
    for i, fr in enumerate(raw_frames):
        if fr is None:
            continue
        item = dict(fr)
        if 0 < i < n - 1 and raw_frames[i - 1] and raw_frames[i + 1]:
            prev_t = raw_frames[i - 1]["cueType"]
            next_t = raw_frames[i + 1]["cueType"]
            if prev_t == next_t and prev_t != item["cueType"]:
                item["cueType"] = prev_t
                item["detail"] = raw_frames[i - 1]["detail"]
        smoothed.append(item)
    return smoothed


def merge_frames(frames: list[dict], merge_gap_ms: int = 200, min_dur_ms: int = 500) -> list[dict]:
    if not frames:
        return []
    merged: list[dict] = []
    cur = dict(frames[0])
    confs = [cur["confidence"]]
    for fr in frames[1:]:
        if fr["cueType"] == cur["cueType"] and fr["startMs"] <= cur["endMs"] + merge_gap_ms:
            cur["endMs"] = max(cur["endMs"], fr["endMs"])
            confs.append(fr["confidence"])
            if fr["confidence"] > cur["confidence"]:
                cur["detail"] = fr["detail"]
                cur["confidence"] = fr["confidence"]
        else:
            if cur["endMs"] - cur["startMs"] >= min_dur_ms:
                cur["confidence"] = round(sum(confs) / len(confs), 4)
                merged.append(cur)
            cur = dict(fr)
            confs = [cur["confidence"]]
    if cur["endMs"] - cur["startMs"] >= min_dur_ms:
        cur["confidence"] = round(sum(confs) / len(confs), 4)
        merged.append(cur)
    for i, seg in enumerate(merged, start=1):
        seg["id"] = i
    return merged


def evaluate(gt: list[dict], preds: list[dict]) -> dict:
    matched = 0
    by_class: dict[str, dict[str, int]] = {}
    rows = []
    for g in gt:
        gs, ge, exp = g["startMs"], g["endMs"], g["cueType"]
        ov_map: dict[str, int] = {}
        detail_by_type: dict[str, tuple[int, str]] = {}
        for p in preds:
            ov = min(ge, p["endMs"]) - max(gs, p["startMs"])
            if ov > 0:
                t = p["cueType"]
                ov_map[t] = ov_map.get(t, 0) + ov
                if t not in detail_by_type or ov > detail_by_type[t][0]:
                    detail_by_type[t] = (ov, p["detail"])
        pred_type = max(ov_map.items(), key=lambda kv: kv[1])[0] if ov_map else "none"
        top_detail = detail_by_type[pred_type][1] if pred_type in detail_by_type else ""
        ok = pred_type == exp
        matched += int(ok)
        st = by_class.setdefault(exp, {"matched": 0, "total": 0})
        st["total"] += 1
        st["matched"] += int(ok)
        rows.append({
            "id": g["id"],
            "startMs": gs,
            "endMs": ge,
            "expected": exp,
            "expectedDetail": g["detail"],
            "predicted": pred_type,
            "predictedDetail": top_detail,
            "correct": ok,
        })
    return {
        "matched": matched,
        "total": len(gt),
        "accuracyPct": round(matched * 100.0 / len(gt), 2) if gt else 0.0,
        "byClass": by_class,
        "details": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="YAMNet ONNX 대사·효과음·음악 구분 시제품")
    parser.add_argument("--audio", default=str(ROOT / ".cache" / "test_15seg.wav"))
    parser.add_argument("--gt", default=str(ROOT / "output" / "ground_truth.json"))
    parser.add_argument("--model-dir", default=str(ROOT / ".cache" / "yamnet"))
    parser.add_argument("--pred-out", default=str(ROOT / "output" / "prediction.json"))
    parser.add_argument("--metrics-out", default=str(ROOT / "output" / "metrics.json"))
    args = parser.parse_args()

    t_load0 = time.perf_counter()
    onnx_path, csv_path = ensure_model(Path(args.model_dir))
    with csv_path.open("r", encoding="utf-8") as f:
        names = [row["display_name"] for row in csv.DictReader(f)]
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    model_load_sec = round(time.perf_counter() - t_load0, 3)

    wav = load_wav_16k(Path(args.audio))
    audio_dur_sec = round(len(wav) / SR, 2)

    t_inf0 = time.perf_counter()
    frames = classify_frames(wav, sess, names)
    preds = merge_frames(frames)
    inference_sec = round(time.perf_counter() - t_inf0, 3)

    pred_out = Path(args.pred_out)
    pred_out.parent.mkdir(parents=True, exist_ok=True)
    pred_out.write_text(json.dumps(preds, ensure_ascii=False, indent=2), encoding="utf-8")

    gt_path = Path(args.gt)
    if gt_path.exists():
        gt = json.loads(gt_path.read_text(encoding="utf-8"))
        report = evaluate(gt, preds)
        report.update({
            "model": "YAMNet ONNX (bragigmbh/yamnet-onnx, AudioSet 521)",
            "audioDurationSec": audio_dur_sec,
            "predictedSegmentCount": len(preds),
            "modelLoadSec": model_load_sec,
            "inferenceSec": inference_sec,
            "totalSec": round(model_load_sec + inference_sec, 3),
        })
        metrics_out = Path(args.metrics_out)
        metrics_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"오디오 길이: {audio_dur_sec}초 | 예측 구간: {len(preds)}개")
        print(f"맞은 개수/전체: {report['matched']}/{report['total']} ({report['accuracyPct']}%) | 분류별: {report['byClass']}")
        print(f"처리 시간: 추론 {inference_sec:.3f}초 (모델 로드 {model_load_sec:.3f}초, 합계 {report['totalSec']:.3f}초)")
        for r in report["details"]:
            mark = "OK" if r["correct"] else "MISS"
            print(f"  #{r['id']:02d} [{mark:4s}] {r['startMs']:5d}~{r['endMs']:5d}ms | 정답={r['expected']:8s}({r['expectedDetail']}) | 예측={r['predicted']:8s}({r['predictedDetail']})")


if __name__ == "__main__":
    main()
