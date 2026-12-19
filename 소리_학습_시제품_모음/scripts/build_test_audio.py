#!/usr/bin/env python3
"""
동봉된 ESC-50 WAV(및 선택 대사·음악 WAV 폴더)를 이어 붙여
10개 이상 구간의 테스트 WAV(16 kHz 모노)와 정답 타임스탬프 JSON(ground_truth.json)을 만든다.
표준 라이브러리만 사용하므로 ffmpeg나 numpy 없이 바로 실행된다.

사용 예:
  python scripts/build_test_audio.py --esc50 datasets/ESC-50 --out sample_output
  python scripts/build_test_audio.py --esc50 datasets/ESC-50 --speech-dir my_speech --music-dir my_music --out sample_output
"""

import argparse
import array
import csv
import json
import sys
import wave
from pathlib import Path

TARGET_SR = 16000

DEFAULT_SFX_CLASSES = [
    "door_wood_knock",
    "door_wood_creaks",
    "glass_breaking",
    "clock_alarm",
    "clapping",
    "laughing",
    "crying_baby",
    "footsteps",
    "rain",
    "thunderstorm",
    "siren",
    "car_horn",
]


def read_wav_mono_16k(path: Path, max_sec: float) -> array.array:
    with wave.open(str(path), "rb") as wf:
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        nframes = wf.getnframes()
        if sw != 2:
            raise ValueError(f"16-bit PCM WAV만 지원합니다: {path} (sampwidth={sw})")
        read_frames = min(nframes, int(sr * max_sec))
        raw = wf.readframes(read_frames)

    samples = array.array("h")
    samples.frombytes(raw)
    if sys.byteorder != "little":
        samples.byteswap()

    if nch > 1:
        mono = array.array("h", (0,)) * (len(samples) // nch)
        for i in range(len(mono)):
            acc = 0
            base = i * nch
            for c in range(nch):
                acc += samples[base + c]
            mono[i] = int(acc / nch)
        samples = mono

    if sr == TARGET_SR or len(samples) < 2:
        return samples

    out_len = max(1, int(round(len(samples) * TARGET_SR / sr)))
    out = array.array("h", (0,)) * out_len
    ratio = (len(samples) - 1) / max(1, out_len - 1)
    for i in range(out_len):
        pos = i * ratio
        idx = int(pos)
        frac = pos - idx
        s0 = samples[idx]
        s1 = samples[idx + 1] if idx + 1 < len(samples) else s0
        out[i] = int(s0 + (s1 - s0) * frac)
    return out


def load_esc50_index(esc50_dir: Path) -> dict[str, list[Path]]:
    csv_path = esc50_dir / "meta" / "esc50.csv"
    audio_dir = esc50_dir / "audio"
    if not csv_path.exists():
        raise FileNotFoundError(f"esc50.csv를 찾지 못했습니다: {csv_path}")
    by_cat: dict[str, list[Path]] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            wav = audio_dir / row["filename"]
            if wav.exists():
                by_cat.setdefault(row["category"], []).append(wav)
    return by_cat


def collect_extra_wavs(folder: Path | None, limit: int) -> list[Path]:
    if not folder or not folder.exists():
        return []
    return sorted(folder.rglob("*.wav"))[:limit]


def main() -> int:
    parser = argparse.ArgumentParser(description="ESC-50 기반 10구간 이상 테스트 WAV + 정답 JSON 생성기")
    parser.add_argument("--esc50", default="datasets/ESC-50", help="ESC-50 루트 폴더")
    parser.add_argument("--speech-dir", default="", help="선택: 대사 WAV 폴더(16-bit PCM)")
    parser.add_argument("--music-dir", default="", help="선택: 음악 WAV 폴더(16-bit PCM)")
    parser.add_argument("--seg-sec", type=float, default=3.0, help="구간당 길이(초, 기본 3.0)")
    parser.add_argument("--gap-sec", type=float, default=0.4, help="구간 사이 무음 길이(초, 기본 0.4)")
    parser.add_argument("--out", default="sample_output", help="출력 폴더")
    args = parser.parse_args()

    esc50_dir = Path(args.esc50)
    by_cat = load_esc50_index(esc50_dir)

    plan: list[tuple[str, str, Path]] = []
    sfx_items: list[tuple[str, str, Path]] = []
    for cat in DEFAULT_SFX_CLASSES:
        files = by_cat.get(cat, [])
        if files:
            sfx_items.append(("sfx", cat, files[0]))

    speech_files = collect_extra_wavs(Path(args.speech_dir) if args.speech_dir else None, 4)
    music_files = collect_extra_wavs(Path(args.music_dir) if args.music_dir else None, 4)

    # 대사·음악 폴더가 주어지면 효과음 사이에 번갈아 끼워 넣고, 없으면 ESC-50 효과음 12구간으로 구성한다.
    sp_idx = 0
    mu_idx = 0
    for i, item in enumerate(sfx_items):
        if sp_idx < len(speech_files) and i % 3 == 0:
            p = speech_files[sp_idx]
            plan.append(("dialogue", p.stem, p))
            sp_idx += 1
        plan.append(item)
        if mu_idx < len(music_files) and i % 3 == 1:
            p = music_files[mu_idx]
            plan.append(("bgm", p.stem, p))
            mu_idx += 1

    if len(plan) < 10:
        raise RuntimeError(f"구간 수가 10개 미만입니다({len(plan)}개). ESC-50 폴더를 확인해 주세요.")

    combined = array.array("h")
    gap_samples = array.array("h", (0,)) * int(round(TARGET_SR * args.gap_sec))
    gt_segments = []

    cursor_samples = 0
    for idx, (cue_type, detail, wav_path) in enumerate(plan, start=1):
        seg = read_wav_mono_16k(wav_path, args.seg_sec)
        start_ms = int(round(cursor_samples * 1000.0 / TARGET_SR))
        combined.extend(seg)
        cursor_samples += len(seg)
        end_ms = int(round(cursor_samples * 1000.0 / TARGET_SR))
        gt_segments.append(
            {
                "id": idx,
                "startMs": start_ms,
                "endMs": end_ms,
                "cueType": cue_type,
                "detail": detail,
                "sourceFile": wav_path.name,
            }
        )
        if idx < len(plan) and len(gap_samples) > 0:
            combined.extend(gap_samples)
            cursor_samples += len(gap_samples)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_wav = out_dir / "test_audio.wav"
    out_gt = out_dir / "ground_truth.json"

    if sys.byteorder != "little":
        combined.byteswap()
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(TARGET_SR)
        wf.writeframes(combined.tobytes())

    out_gt.write_text(json.dumps(gt_segments, ensure_ascii=False, indent=2), encoding="utf-8")
    total_sec = cursor_samples / TARGET_SR
    print(f"생성 완료: {out_wav} ({total_sec:.2f}초, {len(gt_segments)}구간)")
    print(f"정답 JSON: {out_gt}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
