#!/usr/bin/env python3
"""
font_registry.json에 등록된 선별 한국어 오픈 라이선스(OFL) 웹폰트 15종을
내려받고 매직 바이트(wOFF / wOF2)와 파일 크기를 검증하는 표준 라이브러리 스크립트.

사용법:
  python scripts/download_fonts.py --list
  python scripts/download_fonts.py --verify-only
  python scripts/download_fonts.py --out files
"""
import argparse
import json
import sys
import urllib.request
from pathlib import Path

VALID_MAGIC = {
    "woff": b"wOFF",
    "woff2": b"wOF2",
}


def load_registry(root_dir: Path) -> dict:
    reg_path = root_dir / "font_registry.json"
    if not reg_path.exists():
        raise FileNotFoundError(f"레지스트리 파일을 찾을 수 없습니다: {reg_path}")
    return json.loads(reg_path.read_text(encoding="utf-8"))


def list_fonts(registry: dict) -> None:
    print(f"등록 폰트 수: {registry['totalFonts']}종 (합계 {registry['totalSizeMB']} MB)")
    print("-" * 88)
    for f in registry["fonts"]:
        print(
            f"{f['order']:2d}. [Tier {f['tier']}|등급 {f['readabilityGrade']}] "
            f"{f['fontKey']:22s} | {f['nameKo']:12s} | {f['format']:5s} | {f['sizeKB']:7.1f} KB"
        )


def verify_local_files(root_dir: Path, registry: dict) -> int:
    ok_count = 0
    for f in registry["fonts"]:
        fpath = root_dir / f["localFile"]
        expected_magic = VALID_MAGIC[f["format"]]
        if not fpath.exists():
            print(f"[누락] {f['fontKey']}: {fpath}")
            continue
        raw = fpath.read_bytes()
        if len(raw) == 0 or raw[:4] != expected_magic:
            print(f"[손상] {f['fontKey']}: magic={raw[:4]!r}, size={len(raw)}")
            continue
        ok_count += 1
    print(f"무결성 검사 통과: {ok_count}/{len(registry['fonts'])}종")
    return 0 if ok_count == len(registry["fonts"]) else 1


def download_all(root_dir: Path, out_subdir: str, registry: dict) -> int:
    out_dir = root_dir / out_subdir
    out_dir.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "Mozilla/5.0"}
    ok_count = 0

    for f in registry["fonts"]:
        fname = Path(f["localFile"]).name
        dest = out_dir / fname
        expected_magic = VALID_MAGIC[f["format"]]
        try:
            req = urllib.request.Request(f["cdnUrl"], headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
            if raw[:4] != expected_magic:
                print(f"[실패: 매직 바이트 불일치] {f['fontKey']} -> {raw[:4]!r}")
                continue
            dest.write_bytes(raw)
            ok_count += 1
            print(f"[완료] {f['fontKey']:22s} -> {fname} ({len(raw):,d} B)")
        except Exception as exc:
            print(f"[실패: 네트워크 오류] {f['fontKey']} ({f['cdnUrl']}): {exc}")

    print(f"내려받기 결과: {ok_count}/{len(registry['fonts'])}종 성공")
    return 0 if ok_count == len(registry["fonts"]) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="MiMake 선별 자막 웹폰트 15종 관리 도구")
    parser.add_argument("--list", action="store_true", help="등록된 15종 폰트 목록과 용량 출력")
    parser.add_argument("--verify-only", action="store_true", help="로컬 files/ 폴더의 웹폰트 무결성만 검사")
    parser.add_argument("--out", default="files", help="내려받을 폴더 경로 (기본값: files)")
    args = parser.parse_args()

    root_dir = Path(__file__).resolve().parent.parent
    registry = load_registry(root_dir)

    if args.list:
        list_fonts(registry)
        return 0
    if args.verify_only:
        return verify_local_files(root_dir, registry)
    return download_all(root_dir, args.out, registry)


if __name__ == "__main__":
    sys.exit(main())
