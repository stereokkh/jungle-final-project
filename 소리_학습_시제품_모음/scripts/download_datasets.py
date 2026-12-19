#!/usr/bin/env python3
"""
비상업 개인 학습용 공개 오디오 데이터셋 선택 다운로드 스크립트.
- 표준 라이브러리만 사용하므로 추가 패키지 없이 바로 실행된다.
- Zenodo 호스팅 데이터셋은 Zenodo REST API로 실제 파일 목록을 조회해 내려받는다.

사용 예:
  python scripts/download_datasets.py --list
  python scripts/download_datasets.py --name ravdess --out datasets
  python scripts/download_datasets.py --name urbansound8k --out datasets
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

DATASETS = {
    "esc50": {
        "kind": "direct",
        "url": "https://github.com/karolpiczak/ESC-50/archive/refs/heads/master.zip",
        "filename": "ESC-50-master.zip",
        "size": "약 600 MB (이 압축 묶음에 이미 포함됨)",
        "license": "CC BY-NC 3.0",
        "desc": "50종 환경·생활 효과음 2,000클립(각 5초 WAV)",
    },
    "urbansound8k": {
        "kind": "zenodo",
        "record_id": "1203745",
        "size": "약 6 GB",
        "license": "CC-BY-NC",
        "desc": "도시·거리 소음 10종 8,732클립(4초 이하)",
    },
    "ravdess": {
        "kind": "zenodo",
        "record_id": "1188976",
        "size": "오디오만 선택 시 수백 MB ~ 전체 수 GB",
        "license": "CC BY 4.0",
        "desc": "배우 감정 음성·노래 WAV",
        "only_contains": "Audio_Speech_Actors",
    },
    "fsd50k": {
        "kind": "zenodo",
        "record_id": "4060432",
        "size": "약 30 GB 이상 (분할 zip)",
        "license": "CC-BY 묶음(개별 CC 혼합)",
        "desc": "AudioSet 기반 200종 효과음 51,197클립(108.3시간 WAV)",
    },
    "clotho": {
        "kind": "zenodo",
        "record_id": "4783391",
        "size": "수 GB (.7z + .csv)",
        "license": "연구·교육용 공개(개별 Freesound CC)",
        "desc": "오디오 + 사람 작성 문장 캡션(Clotho v2.1)",
    },
    "cremad": {
        "kind": "direct",
        "url": "https://github.com/CheyneyComputerScience/CREMA-D/archive/refs/heads/master.zip",
        "filename": "CREMA-D-master.zip",
        "size": "수 GB",
        "license": "ODbL 1.0 / DbCL 1.0",
        "desc": "감정 발화 음성·영상(GitHub 아카이브)",
    },
    "musan": {
        "kind": "direct",
        "url": "https://www.openslr.org/resources/17/musan.tar.gz",
        "filename": "musan.tar.gz",
        "size": "약 11 GB",
        "license": "CC BY 4.0",
        "desc": "대사(60h)·음악(42h)·소음(6h) 3분류 109시간 WAV",
    },
    "wavcaps": {
        "kind": "manual",
        "url": "https://huggingface.co/datasets/cvssp/WavCaps",
        "size": "대용량(403,050클립, HuggingFace 분할 zip)",
        "license": "원본 소스별 혼합(연구·개인 학습)",
        "desc": "FreeSound + BBC + SoundBible + AudioSet Strong 묶음 — pip install huggingface_hub 후 hf_hub 다운로드 권장",
    },
    "bbc": {
        "kind": "manual",
        "url": "https://sound-effects.bbci.co.uk/",
        "size": "33,000개 이상 개별 선택",
        "license": "RemArc(개인·교육·연구용 무료)",
        "desc": "방송·영화용 효과음 웹 검색 후 개별 내려받기",
    },
    "aihub": {
        "kind": "manual",
        "url": "https://www.aihub.or.kr",
        "size": "데이터별 상이",
        "license": "내국인 회원가입·승인 후 무료",
        "desc": "도시 소리 / 생활환경소음 / 감정 분류 대화 음성(승인 후 AI Hub CLI·웹 다운로드)",
    },
}


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"[다운로드] {url}")
    print(f"       -> {dest}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 sound-proto-downloader"})
    with urllib.request.urlopen(req, timeout=60) as resp, dest.open("wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        chunk_size = 1024 * 1024
        while True:
            buf = resp.read(chunk_size)
            if not buf:
                break
            out.write(buf)
            done += len(buf)
            if total > 0:
                pct = done * 100.0 / total
                print(f"\r  진행: {done / (1024*1024):.1f} / {total / (1024*1024):.1f} MB ({pct:.1f}%)", end="", flush=True)
            else:
                print(f"\r  진행: {done / (1024*1024):.1f} MB", end="", flush=True)
    print("\n  완료")


def download_zenodo(record_id: str, out_dir: Path, only_contains: str | None = None, all_files: bool = False) -> None:
    api_url = f"https://zenodo.org/api/records/{record_id}"
    print(f"[Zenodo 조회] {api_url}")
    req = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0 sound-proto-downloader"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    files = data.get("files", [])
    if not files:
        print("  파일 목록을 찾지 못했습니다.")
        return
    selected = []
    for f in files:
        key = f.get("key", "")
        if only_contains and not all_files and only_contains not in key:
            continue
        selected.append(f)
    if not selected:
        selected = files
    for f in selected:
        key = f["key"]
        link = f["links"]["self"]
        size_mb = f.get("size", 0) / (1024 * 1024)
        print(f"  대상 파일: {key} ({size_mb:.1f} MB)")
        download_file(link, out_dir / key)


def print_list() -> None:
    print("지원 데이터셋 목록 (2026-12-19 확인):\n")
    for key, info in DATASETS.items():
        mode = {"direct": "자동 다운로드", "zenodo": "Zenodo 자동", "manual": "웹/도구 안내"}[info["kind"]]
        print(f"- {key:14s} [{mode}] | {info['size']} | {info['license']}")
        print(f"    {info['desc']}")
        if info["kind"] == "zenodo":
            print(f"    https://zenodo.org/records/{info['record_id']}")
        else:
            print(f"    {info['url']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="공개 오디오 데이터셋 선택 다운로드 도구")
    parser.add_argument("--list", action="store_true", help="다운로드 가능한 데이터셋 목록 출력")
    parser.add_argument("--name", action="append", choices=sorted(DATASETS.keys()), help="내려받을 데이터셋 이름(여러 번 지정 가능)")
    parser.add_argument("--out", default="datasets_extra", help="저장 폴더 (기본: datasets_extra)")
    parser.add_argument("--all-files", action="store_true", help="Zenodo 일부 필터(예: RAVDESS 음성만)를 끄고 전체 파일 내려받기")
    args = parser.parse_args()

    if args.list or not args.name:
        print_list()
        return 0

    base_out = Path(args.out)
    for name in args.name:
        info = DATASETS[name]
        target_dir = base_out / name
        if info["kind"] == "manual":
            print(f"\n[{name}] 수동 또는 전용 도구 다운로드가 필요합니다.")
            print(f"  안내: {info['desc']}")
            print(f"  주소: {info['url']}\n")
            continue
        if info["kind"] == "direct":
            download_file(info["url"], target_dir / info["filename"])
        elif info["kind"] == "zenodo":
            download_zenodo(
                info["record_id"],
                target_dir,
                only_contains=info.get("only_contains"),
                all_files=args.all_files,
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
