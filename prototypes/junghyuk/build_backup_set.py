#!/usr/bin/env python3
"""
.cache/backup/manifest.json의 예비 음원으로 테스트셋 B(15구간, 한국어 대사 · 음악 · 효과음 · 대사+음악 겹침)를
구성해 .cache/test_setB.wav와 output/setB/ground_truth.json을 생성한다.
"""

import json
import wave
from pathlib import Path

import numpy as np

from build_sample_audio import SR, load_slice_16k

ROOT = Path(__file__).resolve().parent
BACKUP_DIR = ROOT / ".cache" / "backup"
MANIFEST_PATH = BACKUP_DIR / "manifest.json"
WAV_OUT = ROOT / ".cache" / "test_setB.wav"
GT_OUT = ROOT / "output" / "setB" / "ground_truth.json"

DUR_SEC = 4.0
GAP_SEC = 0.5


def pick_by_label(entries: list[dict], category: str, preferred: list[str], used: set[str]) -> list[dict]:
    chosen: list[dict] = []
    pool = [e for e in entries if e["category"] == category and e["file"] not in used]
    for lbl in preferred:
        hit = next((e for e in pool if e["label"].lower() == lbl.lower() and e["file"] not in used), None)
        if hit:
            chosen.append(hit)
            used.add(hit["file"])
    return chosen


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(x * x))) if len(x) else 0.0


def main() -> None:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"manifest.json을 찾지 못했습니다: {MANIFEST_PATH} (먼저 fetch_backup_audio.py를 실행하세요)")
    entries = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    used: set[str] = set()

    ko_all = [e for e in entries if e["category"] == "korean_speech"]
    if len(ko_all) < 7:
        raise RuntimeError(f"한국어 대사 예비 음원이 부족합니다: {len(ko_all)}개 (최소 7개 필요)")
    ko_clean = ko_all[:5]
    ko_overlap = ko_all[5:7]
    for e in ko_clean + ko_overlap:
        used.add(e["file"])

    bgm_pref = ["classical", "jazz", "rock", "hiphop"]
    bgm_sel = pick_by_label(entries, "music", bgm_pref, used)
    if len(bgm_sel) < 4:
        for e in entries:
            if e["category"] == "music" and e["file"] not in used:
                bgm_sel.append(e)
                used.add(e["file"])
            if len(bgm_sel) >= 4:
                break

    ov_bgm_sel = pick_by_label(entries, "music", ["blues", "pop"], used)
    if len(ov_bgm_sel) < 2:
        for e in entries:
            if e["category"] == "music" and e["file"] not in used:
                ov_bgm_sel.append(e)
                used.add(e["file"])
            if len(ov_bgm_sel) >= 2:
                break

    sfx_pref = ["siren", "car_horn", "dog_bark", "jackhammer"]
    sfx_sel = pick_by_label(entries, "sfx_urban", sfx_pref, used)
    if len(sfx_sel) < 4:
        for e in entries:
            if e["category"] in ("sfx_urban", "sfx_audioset") and e["file"] not in used:
                sfx_sel.append(e)
                used.add(e["file"])
            if len(sfx_sel) >= 4:
                break

    if len(bgm_sel) < 4 or len(ov_bgm_sel) < 2 or len(sfx_sel) < 4:
        raise RuntimeError(
            f"구간 구성 음원 부족: bgm={len(bgm_sel)}, ov_bgm={len(ov_bgm_sel)}, sfx={len(sfx_sel)}"
        )

    # 유형을 번갈아 배치해 총 15구간 생성 (대사 5 + 음악 4 + 효과음 4 + 대사·음악 겹침 2)
    def make_clean_seg(e: dict, offset_sec: float) -> np.ndarray:
        return load_slice_16k(BACKUP_DIR / e["file"], offset_sec, DUR_SEC)

    def make_overlap_seg(sp_e: dict, mu_e: dict) -> tuple[np.ndarray, str]:
        sp = load_slice_16k(BACKUP_DIR / sp_e["file"], 0.5, DUR_SEC)
        mu = load_slice_16k(BACKUP_DIR / mu_e["file"], 5.0, DUR_SEC)
        sp_rms = rms(sp)
        mu_rms = rms(mu)
        if mu_rms > 0:
            mu = mu * (0.25 * sp_rms / mu_rms)  # 약 -12 dB
        mixed = sp + mu
        peak = float(np.max(np.abs(mixed))) if len(mixed) else 0.0
        if peak > 0.98:
            mixed = mixed * (0.98 / peak)
        return mixed.astype(np.float32), f"{Path(sp_e['file']).name}+{Path(mu_e['file']).name}"

    ov1_wav, ov1_src = make_overlap_seg(ko_overlap[0], ov_bgm_sel[0])
    ov2_wav, ov2_src = make_overlap_seg(ko_overlap[1], ov_bgm_sel[1])

    plan: list[tuple[str, str, str, np.ndarray]] = [
        ("dialogue", f"ko_{ko_clean[0]['rowIndex']}", Path(ko_clean[0]["file"]).name, make_clean_seg(ko_clean[0], 0.5)),
        ("sfx", sfx_sel[0]["label"], Path(sfx_sel[0]["file"]).name, make_clean_seg(sfx_sel[0], 0.0)),
        ("bgm", f"gtzan_{bgm_sel[0]['label']}", Path(bgm_sel[0]["file"]).name, make_clean_seg(bgm_sel[0], 5.0)),
        ("dialogue", "ko_speech+music_-12dB", ov1_src, ov1_wav),
        ("sfx", sfx_sel[1]["label"], Path(sfx_sel[1]["file"]).name, make_clean_seg(sfx_sel[1], 0.0)),
        ("bgm", f"gtzan_{bgm_sel[1]['label']}", Path(bgm_sel[1]["file"]).name, make_clean_seg(bgm_sel[1], 5.0)),
        ("dialogue", f"ko_{ko_clean[1]['rowIndex']}", Path(ko_clean[1]["file"]).name, make_clean_seg(ko_clean[1], 0.5)),
        ("sfx", sfx_sel[2]["label"], Path(sfx_sel[2]["file"]).name, make_clean_seg(sfx_sel[2], 0.0)),
        ("bgm", f"gtzan_{bgm_sel[2]['label']}", Path(bgm_sel[2]["file"]).name, make_clean_seg(bgm_sel[2], 5.0)),
        ("dialogue", f"ko_{ko_clean[2]['rowIndex']}", Path(ko_clean[2]["file"]).name, make_clean_seg(ko_clean[2], 0.5)),
        ("sfx", sfx_sel[3]["label"], Path(sfx_sel[3]["file"]).name, make_clean_seg(sfx_sel[3], 0.0)),
        ("bgm", f"gtzan_{bgm_sel[3]['label']}", Path(bgm_sel[3]["file"]).name, make_clean_seg(bgm_sel[3], 5.0)),
        ("dialogue", f"ko_{ko_clean[3]['rowIndex']}", Path(ko_clean[3]["file"]).name, make_clean_seg(ko_clean[3], 0.5)),
        ("dialogue", "ko_speech+music_-12dB", ov2_src, ov2_wav),
        ("dialogue", f"ko_{ko_clean[4]['rowIndex']}", Path(ko_clean[4]["file"]).name, make_clean_seg(ko_clean[4], 0.5)),
    ]

    gap = np.zeros(int(round(GAP_SEC * SR)), dtype=np.float32)
    chunks: list[np.ndarray] = []
    gt: list[dict] = []
    cursor = 0

    for idx, (cue_type, detail, src_file, seg) in enumerate(plan, start=1):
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
            "sourceFile": src_file,
        })
        if idx < len(plan) and len(gap) > 0:
            chunks.append(gap)
            cursor += len(gap)

    full = np.clip(np.concatenate(chunks) * 32767.0, -32768, 32767).astype("<i2")
    WAV_OUT.parent.mkdir(parents=True, exist_ok=True)
    GT_OUT.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(WAV_OUT), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(full.tobytes())
    GT_OUT.write_text(json.dumps(gt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"생성 완료: {WAV_OUT} ({cursor / SR:.2f}초, {len(gt)}구간) / {GT_OUT}")


if __name__ == "__main__":
    main()
