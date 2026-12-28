#!/usr/bin/env python3
"""
HuggingFace datasets-server에서 예비 음원(한국어 대사 · 음악 · 도시 효과음 · AudioSet 효과음)을
내려받아 16 kHz 모노 16-bit PCM WAV로 변환해 .cache/backup/ 아래에 저장한다.
서명된 URL은 만료되므로 manifest.json에 기록하지 않는다.
"""

import io
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 16000
ROOT = Path(__file__).resolve().parent
BACKUP_DIR = ROOT / ".cache" / "backup"
HEADERS = {"User-Agent": "Mozilla/5.0"}

AUDIOSET_TARGETS = {
    "Door",
    "Slam",
    "Knock",
    "Telephone bell ringing",
    "Ringtone",
    "Doorbell",
    "Applause",
    "Laughter",
    "Explosion",
    "Glass",
    "Shatter",
    "Footsteps",
    "Thunder",
    "Gunshot, gunfire",
    "Siren",
}


def fetch_bytes(url: str, timeout: int = 30, retries: int = 5) -> bytes:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code == 429 and attempt + 1 < retries:
                ra = exc.headers.get("Retry-After") if exc.headers else None
                wait = min(60, int(ra)) if ra and ra.isdigit() else min(45, 5 * (2 ** attempt))
                print(f"  [429 대기 {wait}s] {url[:80]}...", flush=True)
                time.sleep(wait)
                continue
            if attempt + 1 < retries:
                time.sleep(2 * (attempt + 1))
        except Exception as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"다운로드 실패 ({url}): {last_err}")


def fetch_rows(ds: str, config: str, split: str, offset: int, length: int) -> list[dict]:
    time.sleep(1.2)
    url = (
        f"https://datasets-server.huggingface.co/rows"
        f"?dataset={ds}&config={config}&split={split}&offset={offset}&length={length}"
    )
    data = json.loads(fetch_bytes(url).decode("utf-8"))
    return data.get("rows", [])


def save_wav16k(raw_bytes: bytes, dest: Path) -> float:
    audio, sr = sf.read(io.BytesIO(raw_bytes), dtype="float32", always_2d=True)
    mono = audio.mean(axis=1)
    if sr != SR and len(mono) > 1:
        new_len = int(round(len(mono) * SR / sr))
        x_old = np.linspace(0, len(mono) - 1, num=len(mono))
        x_new = np.linspace(0, len(mono) - 1, num=new_len)
        mono = np.interp(x_new, x_old, mono).astype(np.float32)
    mono = np.clip(mono, -1.0, 1.0)
    dest.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(dest), mono, SR, subtype="PCM_16")
    return round(len(mono) / SR, 3)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_") or "item"


def fetch_korean_speech(manifest: list[dict]) -> int:
    ds, config, split = "Bingsu/zeroth-korean", "default", "test"
    lic = "CC BY 4.0"
    src_page = f"https://huggingface.co/datasets/{ds}"
    cat_dir = BACKUP_DIR / "korean_speech"
    existing = sorted(cat_dir.glob("*.wav")) if cat_dir.exists() else []
    if len(existing) >= 20:
        texts: dict[int, str] = {}
        for offset in (0, 100):
            for item in fetch_rows(ds, config, split, offset, 100):
                texts[int(item["row_idx"])] = item["row"].get("text", "")
        for p in existing[:20]:
            m = re.search(r"_r(\d+)\.wav$", p.name)
            row_idx = int(m.group(1)) if m else -1
            dur = round(sf.info(str(p)).duration, 3)
            manifest.append({
                "file": f"korean_speech/{p.name}",
                "category": "korean_speech",
                "cueType": "dialogue",
                "dataset": ds,
                "config": config,
                "split": split,
                "rowIndex": row_idx,
                "label": "korean_speech",
                "text": texts.get(row_idx, ""),
                "durationSec": dur,
                "license": lic,
                "sourcePage": src_page,
            })
        return min(20, len(existing))
    saved = 0
    for offset in (0, 100):
        if saved >= 20:
            break
        for item in fetch_rows(ds, config, split, offset, 100):
            if saved >= 20:
                break
            row_idx = item["row_idx"]
            row = item["row"]
            audio_list = row.get("audio") or []
            if not audio_list:
                continue
            raw = fetch_bytes(audio_list[0]["src"])
            audio_tmp, sr_tmp = sf.read(io.BytesIO(raw), dtype="float32", always_2d=True)
            if len(audio_tmp) / sr_tmp < 5.0:
                continue
            fname = f"ko_{saved + 1:02d}_r{row_idx}.wav"
            dest = cat_dir / fname
            dur = save_wav16k(raw, dest)
            manifest.append({
                "file": f"korean_speech/{fname}",
                "category": "korean_speech",
                "cueType": "dialogue",
                "dataset": ds,
                "config": config,
                "split": split,
                "rowIndex": row_idx,
                "label": "korean_speech",
                "text": row.get("text", ""),
                "durationSec": dur,
                "license": lic,
                "sourcePage": src_page,
            })
            saved += 1
    return saved


def fetch_music(manifest: list[dict]) -> int:
    ds, config, split = "sanchit-gandhi/gtzan", "default", "train"
    lic = "명시 라이선스 미확인(연구용 공개)"
    src_page = f"https://huggingface.co/datasets/{ds}"
    cat_dir = BACKUP_DIR / "music"
    existing = sorted(cat_dir.glob("*.wav")) if cat_dir.exists() else []
    if len(existing) >= 20:
        for p in existing[:20]:
            m = re.match(r"^(.+)_(\d+)_r(\d+)\.wav$", p.name)
            genre = m.group(1) if m else p.stem
            row_idx = int(m.group(3)) if m else -1
            dur = round(sf.info(str(p)).duration, 3)
            manifest.append({
                "file": f"music/{p.name}",
                "category": "music",
                "cueType": "bgm",
                "dataset": ds,
                "config": config,
                "split": split,
                "rowIndex": row_idx,
                "label": genre,
                "text": "",
                "durationSec": dur,
                "license": lic,
                "sourcePage": src_page,
            })
        return min(20, len(existing))
    saved = 0
    for g in range(10):
        offset = g * 100
        rows = fetch_rows(ds, config, split, offset, 2)
        for item in rows:
            row_idx = item["row_idx"]
            row = item["row"]
            audio_list = row.get("audio") or []
            if not audio_list:
                continue
            base = Path(str(row.get("file", f"genre{g}.wav"))).name
            genre = base.split(".")[0] if "." in base else f"genre{g}"
            sub_idx = row_idx - offset
            fname = f"{slug(genre)}_{sub_idx + 1:02d}_r{row_idx}.wav"
            dest = cat_dir / fname
            raw = fetch_bytes(audio_list[0]["src"])
            dur = save_wav16k(raw, dest)
            manifest.append({
                "file": f"music/{fname}",
                "category": "music",
                "cueType": "bgm",
                "dataset": ds,
                "config": config,
                "split": split,
                "rowIndex": row_idx,
                "label": genre,
                "text": "",
                "durationSec": dur,
                "license": lic,
                "sourcePage": src_page,
            })
            saved += 1
    return saved


def fetch_sfx_urban(manifest: list[dict]) -> int:
    ds, config, split = "danavery/urbansound8K", "default", "train"
    lic = "CC BY-NC 3.0"
    src_page = f"https://huggingface.co/datasets/{ds}"
    cat_dir = BACKUP_DIR / "sfx_urban"
    counts: dict[str, int] = {}
    saved = 0
    existing = sorted(cat_dir.glob("*.wav")) if cat_dir.exists() else []
    for p in existing:
        m = re.match(r"^(.+)_(\d+)_r(\d+)\.wav$", p.name)
        if not m:
            continue
        cls = m.group(1)
        row_idx = int(m.group(3))
        dur = round(sf.info(str(p)).duration, 3)
        counts[cls] = counts.get(cls, 0) + 1
        saved += 1
        manifest.append({
            "file": f"sfx_urban/{p.name}",
            "category": "sfx_urban",
            "cueType": "sfx",
            "dataset": ds,
            "config": config,
            "split": split,
            "rowIndex": row_idx,
            "label": cls,
            "text": "",
            "durationSec": dur,
            "license": lic,
            "sourcePage": src_page,
        })
    start_offset = 1600 if existing else 0
    for offset in range(start_offset, 2001, 100):
        if len(counts) >= 10 and all(v >= 2 for v in counts.values()):
            break
        for item in fetch_rows(ds, config, split, offset, 100):
            row_idx = item["row_idx"]
            row = item["row"]
            cls = str(row.get("class", ""))
            if not cls or counts.get(cls, 0) >= 2:
                continue
            if str(row.get("salience")) != "1":
                continue
            try:
                seg_len = float(row["end"]) - float(row["start"])
            except Exception:
                continue
            if seg_len < 3.9:
                continue
            audio_list = row.get("audio") or []
            if not audio_list:
                continue
            idx_in_cls = counts.get(cls, 0) + 1
            fname = f"{slug(cls)}_{idx_in_cls:02d}_r{row_idx}.wav"
            dest = cat_dir / fname
            raw = fetch_bytes(audio_list[0]["src"])
            dur = save_wav16k(raw, dest)
            counts[cls] = idx_in_cls
            manifest.append({
                "file": f"sfx_urban/{fname}",
                "category": "sfx_urban",
                "cueType": "sfx",
                "dataset": ds,
                "config": config,
                "split": split,
                "rowIndex": row_idx,
                "label": cls,
                "text": "",
                "durationSec": dur,
                "license": lic,
                "sourcePage": src_page,
            })
            saved += 1
    return saved


def fetch_sfx_audioset(manifest: list[dict]) -> int:
    ds, config, split = "agkphysics/AudioSet", "balanced", "test"
    lic = "라벨 CC BY 4.0 / 음원 저작권은 YouTube 업로더(개인 학습용)"
    src_page = f"https://huggingface.co/datasets/{ds}"
    cat_dir = BACKUP_DIR / "sfx_audioset"
    counts: dict[str, int] = {}
    saved = 0
    for offset in range(0, 3001, 100):
        if saved >= 16:
            break
        for item in fetch_rows(ds, config, split, offset, 100):
            if saved >= 16:
                break
            row_idx = item["row_idx"]
            row = item["row"]
            hlabels = row.get("human_labels") or []
            if len(hlabels) != 1:
                continue
            lbl = hlabels[0]
            if lbl not in AUDIOSET_TARGETS or counts.get(lbl, 0) >= 2:
                continue
            audio_list = row.get("audio") or []
            if not audio_list:
                continue
            idx_in_lbl = counts.get(lbl, 0) + 1
            fname = f"{slug(lbl)}_{idx_in_lbl:02d}_r{row_idx}.wav"
            dest = cat_dir / fname
            raw = fetch_bytes(audio_list[0]["src"])
            dur = save_wav16k(raw, dest)
            counts[lbl] = idx_in_lbl
            manifest.append({
                "file": f"sfx_audioset/{fname}",
                "category": "sfx_audioset",
                "cueType": "sfx",
                "dataset": ds,
                "config": config,
                "split": split,
                "rowIndex": row_idx,
                "label": lbl,
                "text": "",
                "durationSec": dur,
                "license": lic,
                "sourcePage": src_page,
            })
            saved += 1
    return saved


def main() -> None:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    # 이미 내려받은 파일은 재사용해 HuggingFace 요청 제한(429)을 피한다.
    manifest: list[dict] = []
    c_ko = fetch_korean_speech(manifest)
    print(f"korean_speech: {c_ko}개")
    c_mu = fetch_music(manifest)
    print(f"music: {c_mu}개")
    c_ur = fetch_sfx_urban(manifest)
    print(f"sfx_urban: {c_ur}개")
    c_as = fetch_sfx_audioset(manifest)
    print(f"sfx_audioset: {c_as}개")

    manifest_path = BACKUP_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    total_bytes = sum(p.stat().st_size for p in BACKUP_DIR.rglob("*.wav"))
    print(f"총 {len(manifest)}개 WAV | {total_bytes / (1024 * 1024):.2f} MB | {manifest_path}")


if __name__ == "__main__":
    main()
