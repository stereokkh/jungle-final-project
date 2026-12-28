#!/usr/bin/env python3
"""
자막 트랙·구간·단어·움직임 안전 상한 검증기와 표준 형식(WebVTT, I3, 대사 빈 구간) 변환 유틸.
- 자막웹_기술정리.md(3장 데이터, 6장 보안 검증)와 자막웹_규제정리.md(광과민성 3 Hz 미만, 흔들림 2 Hz·0.5초 이하)를
  백엔드·시제품 양쪽에서 재사용할 수 있도록 표준 라이브러리만으로 구현했다.
"""

from __future__ import annotations

from typing import Any

DEFAULT_FONT_KEY = "pretendard"

ALLOWED_FONTS: dict[str, str] = {
    "pretendard": "기본 본문 대사",
    "gmarket-sans": "큰 소리·충격·강한 효과음",
    "paperlogy-extrabold": "극대 강조·경고",
    "maruburi": "내레이션·다큐·긴장·불안",
    "nanum-barunpen": "속마음·멀어지는 소리·감성",
    "nanum-square-round": "부드러운 예능·친근한 대사",
    "bm-kkubulim": "코믹·예능 의성어 효과음",
    "hakgyo-dunggeunmiso": "어린이·귀여운 말투·카툰 본문",
    "naver-handletter": "편지 낭독·회상",
    "hakgyo-geurimilgi": "어린이 그림일기·편지",
    "d2coding": "기계음·전화 수화기·시스템",
    "galmuri14": "게임·레트로·후원 알림 효과음",
    "hakgyo-mulgyeol": "물결·물소리·바람·불",
    "hakgyo-butpen": "사극·무협·거친 비명",
    "hs-winter-snow": "추위·얼음·유리 파열음",
}

FONT_ALIASES: dict[str, str] = {
    "pretendard-regular": "pretendard",
    "pretendard-bold": "pretendard",
    "고딕": "pretendard",
    "maru-buri": "maruburi",
    "maruburi-regular": "maruburi",
    "maruburi-bold": "maruburi",
    "marub": "maruburi",
    "명조": "maruburi",
    "nanum-round": "nanum-square-round",
    "nanumsquareround": "nanum-square-round",
    "nanumsquareround-regular": "nanum-square-round",
    "roundb": "nanum-square-round",
    "둥근 글꼴": "nanum-square-round",
    "d2-coding": "d2coding",
    "d2coding-regular": "d2coding",
    "nanum-gothic-coding": "d2coding",
    "coder": "d2coding",
    "고정폭": "d2coding",
    "gmarket-bold": "gmarket-sans",
    "gmarket-medium": "gmarket-sans",
    "gmarketb": "gmarket-sans",
    "gmarketsans": "gmarket-sans",
    "paperlogy": "paperlogy-extrabold",
    "paperlogy-800": "paperlogy-extrabold",
    "nanum-pen": "nanum-barunpen",
    "barunpen": "nanum-barunpen",
    "nanumbarunpen": "nanum-barunpen",
    "nanumbarunpen-regular": "nanum-barunpen",
    "penb": "nanum-barunpen",
    "mulgyeol": "hakgyo-mulgyeol",
    "schoolsafety-wave": "hakgyo-mulgyeol",
    "tthakgyoansimmulgyeolb": "hakgyo-mulgyeol",
    "dunggeunmiso": "hakgyo-dunggeunmiso",
    "schoolsafety-roundsmile": "hakgyo-dunggeunmiso",
    "hakgyoansimdunggeunmiso": "hakgyo-dunggeunmiso",
    "cartoonb": "hakgyo-dunggeunmiso",
    "카툰·예능": "hakgyo-dunggeunmiso",
    "handletter": "naver-handletter",
    "sonpyeonji": "naver-handletter",
    "sonpyeonji-regular": "naver-handletter",
    "nanumsonpyeonjice": "naver-handletter",
    "butpen": "hakgyo-butpen",
    "schoolsafety-brushpen": "hakgyo-butpen",
    "hakgyoansimbutpenb": "hakgyo-butpen",
    "kkubulim": "bm-kkubulim",
    "kkubulim-regular": "bm-kkubulim",
    "bmkkubulim": "bm-kkubulim",
    "comicb": "bm-kkubulim",
    "galmuri": "galmuri14",
    "galmuri11-regular": "galmuri14",
    "winter-snow": "hs-winter-snow",
    "hsgyeoulnoonkott20": "hs-winter-snow",
    "geurimilgi": "hakgyo-geurimilgi",
    "schoolsafety-picturediary": "hakgyo-geurimilgi",
    "hakgyoansimgeurimilgi": "hakgyo-geurimilgi",
}

ALLOWED_CUE_TYPES = ("dialogue", "sfx", "bgm", "description")
KIND_TO_CUE_TYPE = {"dialogue": "dialogue", "effect": "sfx", "music": "bgm", "description": "description"}
CUE_TYPE_TO_KIND = {"dialogue": "dialogue", "sfx": "effect", "bgm": "music", "description": "description"}

MAX_KEYFRAMES = 20
MIN_FONT_SCALE = 0.015
MAX_FONT_SCALE = 0.20
MAX_SHAKE_HZ = 2.0
MAX_SHAKE_SEC = 0.5
MAX_FLASH_HZ = 3.0


def normalize_font_key(raw_key: Any) -> str:
    """입력된 글꼴 이름이나 별칭을 15종 정식 fontKey로 정규화하고, 미등록 값은 pretendard로 되돌린다."""
    if not isinstance(raw_key, str) or not raw_key.strip():
        return DEFAULT_FONT_KEY
    trimmed = raw_key.strip()
    lowered = trimmed.lower()
    if lowered in ALLOWED_FONTS:
        return lowered
    if trimmed in FONT_ALIASES:
        return FONT_ALIASES[trimmed]
    if lowered in FONT_ALIASES:
        return FONT_ALIASES[lowered]
    return DEFAULT_FONT_KEY


def extract_used_fonts(track: dict[str, Any]) -> list[str]:
    """트랙의 styles, cues, words에서 실제로 쓰인 정식 fontKey를 중복 없이 순서대로 뽑는다."""
    seen: set[str] = set()
    ordered: list[str] = []

    def add(raw: Any) -> None:
        key = normalize_font_key(raw)
        if key not in seen:
            seen.add(key)
            ordered.append(key)

    add(DEFAULT_FONT_KEY)
    styles = track.get("styles")
    if isinstance(styles, dict):
        for st in styles.values():
            if isinstance(st, dict) and "fontKey" in st:
                add(st.get("fontKey"))

    cues = track.get("cues")
    if isinstance(cues, list):
        for cue in cues:
            if not isinstance(cue, dict):
                continue
            if "fontKey" in cue:
                add(cue.get("fontKey"))
            override = cue.get("styleOverride")
            if isinstance(override, dict) and "fontKey" in override:
                add(override.get("fontKey"))
            words = cue.get("words")
            if isinstance(words, list):
                for w in words:
                    if isinstance(w, dict) and "fontKey" in w:
                        add(w.get("fontKey"))
    return ordered


def _estimate_opacity_flashes_per_sec(keyframes: list[dict[str, Any]], duration_ms: int) -> float:
    """키프레임의 불투명도(opacity) 급변 횟수로 초당 점멸 빈도(Hz)를 계산한다."""
    if len(keyframes) < 3 or duration_ms <= 0:
        return 0.0
    ops = [float(kf.get("opacity", 1.0)) for kf in keyframes]
    transitions = 0
    for i in range(1, len(ops)):
        if abs(ops[i] - ops[i - 1]) >= 0.4:
            transitions += 1
    # 밝아졌다 어두워지는 왕복 2회 전이 = 1회 점멸
    flashes = transitions / 2.0
    return flashes / (duration_ms / 1000.0)


def validate_subtitle_track(track: dict[str, Any]) -> list[str]:
    """
    자막 트랙 JSON의 시간·좌표·글자 크기·키프레임·광과민성 안전 규칙을 검사한다.
    위반 항목 문자열 목록을 반환하며, 빈 리스트([])면 모든 검사를 통과한 것이다.
    """
    errors: list[str] = []
    if not isinstance(track, dict):
        return ["트랙 최상위 구조는 dict여야 합니다."]

    styles = track.get("styles")
    if isinstance(styles, dict):
        for s_name, st in styles.items():
            if not isinstance(st, dict):
                continue
            if "fontScale" in st:
                fs = float(st["fontScale"])
                if not (MIN_FONT_SCALE <= fs <= MAX_FONT_SCALE):
                    errors.append(f"styles.{s_name}.fontScale 범위 초과: {fs}")
            if "fontKey" in st and st["fontKey"] not in ALLOWED_FONTS:
                errors.append(f"styles.{s_name}.fontKey 미등록 키: {st['fontKey']}")

    cues = track.get("cues")
    if not isinstance(cues, list):
        return errors + ["cues 필드는 배열이어야 합니다."]

    for idx, cue in enumerate(cues):
        label = f"cues[{idx}](id={cue.get('id', '?')})"
        start_ms = cue.get("startMs")
        end_ms = cue.get("endMs")
        if not isinstance(start_ms, int) or not isinstance(end_ms, int) or isinstance(start_ms, bool) or isinstance(end_ms, bool):
            errors.append(f"{label}: startMs와 endMs는 밀리초 정수여야 합니다.")
            continue
        if start_ms < 0 or end_ms <= start_ms:
            errors.append(f"{label}: 시간 범위 오류 ({start_ms} ~ {end_ms})")
            continue
        duration_ms = end_ms - start_ms

        cue_type = cue.get("cueType")
        if cue_type not in ALLOWED_CUE_TYPES:
            errors.append(f"{label}: 허용되지 않은 cueType ({cue_type!r})")

        override = cue.get("styleOverride")
        if isinstance(override, dict):
            if "fontKey" in override and override["fontKey"] not in ALLOWED_FONTS:
                errors.append(f"{label}: 미등록 styleOverride.fontKey ({override['fontKey']!r})")
            if "fontScale" in override:
                ofs = float(override["fontScale"])
                if not (MIN_FONT_SCALE <= ofs <= MAX_FONT_SCALE):
                    errors.append(f"{label}: styleOverride.fontScale 범위 초과 ({ofs})")

        # 떨림(shake) 직접 지정 시 2 Hz 이하 · 0.5초 이하 검사
        shake = cue.get("shake")
        if isinstance(shake, dict):
            hz = float(shake.get("hz", 0))
            sec = float(shake.get("sec", 0))
            if hz > MAX_SHAKE_HZ or sec > MAX_SHAKE_SEC:
                errors.append(f"{label}: 떨림 상한 초과 (hz={hz}, sec={sec})")

        # 단어별 시간(words) 검사
        words = cue.get("words")
        if isinstance(words, list):
            for w_idx, w in enumerate(words):
                w_start = w.get("startMs")
                w_end = w.get("endMs")
                if not isinstance(w_start, int) or not isinstance(w_end, int) or w_end <= w_start:
                    errors.append(f"{label}.words[{w_idx}]: 단어 시작·끝 시각 오류")
                elif w_start < start_ms or w_end > end_ms:
                    errors.append(f"{label}.words[{w_idx}]: 단어 시각이 자막 구간({start_ms}~{end_ms})을 벗어남")
                if isinstance(w.get("fontKey"), str) and w["fontKey"] not in ALLOWED_FONTS:
                    errors.append(f"{label}.words[{w_idx}]: 미등록 fontKey ({w['fontKey']!r})")

        # 키프레임 검사
        motion = cue.get("motion")
        if isinstance(motion, dict) and "keyframes" in motion:
            kfs = motion.get("keyframes")
            if not isinstance(kfs, list) or len(kfs) == 0:
                errors.append(f"{label}: keyframes는 최소 1개 이상이어야 합니다.")
                continue
            if len(kfs) > MAX_KEYFRAMES:
                errors.append(f"{label}: keyframes 개수 상한({MAX_KEYFRAMES}개) 초과 ({len(kfs)}개)")
            prev_t = -1.0
            for k_idx, kf in enumerate(kfs):
                t = float(kf.get("t", -1))
                if not (0.0 <= t <= 1.0):
                    errors.append(f"{label}.keyframes[{k_idx}]: t 범위(0~1) 초과 ({t})")
                if t < prev_t:
                    errors.append(f"{label}.keyframes[{k_idx}]: t 오름차순 위반 ({prev_t} -> {t})")
                prev_t = t

                x = float(kf.get("x", 0.5))
                y = float(kf.get("y", 0.88))
                if not (-0.5 <= x <= 1.5) or not (-0.5 <= y <= 1.5):
                    errors.append(f"{label}.keyframes[{k_idx}]: 좌표 허용 범위 초과 (x={x}, y={y})")

                sx = float(kf.get("scaleX", 1.0))
                sy = float(kf.get("scaleY", 1.0))
                if not (0.05 <= sx <= 3.0) or not (0.05 <= sy <= 3.0):
                    errors.append(f"{label}.keyframes[{k_idx}]: 배율 허용 범위 초과 (scaleX={sx}, scaleY={sy})")

                op = float(kf.get("opacity", 1.0))
                if not (0.0 <= op <= 1.0):
                    errors.append(f"{label}.keyframes[{k_idx}]: opacity 범위(0~1) 초과 ({op})")

            flash_hz = _estimate_opacity_flashes_per_sec(kfs, duration_ms)
            if flash_hz >= MAX_FLASH_HZ:
                errors.append(f"{label}: 광과민성 점멸 상한({MAX_FLASH_HZ} Hz) 이상 감지 ({flash_hz:.2f} Hz)")

    return errors


def format_vtt_timestamp(ms: int) -> str:
    """밀리초 정수를 WebVTT 시각 문자열(HH:MM:SS.mmm)로 변환한다."""
    safe_ms = max(0, int(ms))
    hours = safe_ms // 3_600_000
    rem = safe_ms % 3_600_000
    minutes = rem // 60_000
    rem %= 60_000
    seconds = rem // 1_000
    millis = rem % 1_000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def export_webvtt(track: dict[str, Any]) -> str:
    """자막 트랙 JSON을 표준 WebVTT(.vtt) 문자열로 변환한다."""
    lines = ["WEBVTT", ""]
    cues = sorted(track.get("cues", []), key=lambda c: (int(c["startMs"]), int(c["endMs"])))
    for idx, cue in enumerate(cues, start=1):
        cue_type = cue.get("cueType", "dialogue")
        if cue_type == "description":
            # 화면해설 트랙은 음성 합성용이므로 시각 자막 VTT에서는 건너뛴다
            continue
        start_str = format_vtt_timestamp(int(cue["startMs"]))
        end_str = format_vtt_timestamp(int(cue["endMs"]))
        raw_text = str(cue.get("text", "")).strip()
        speaker = cue.get("speaker")

        if cue_type == "dialogue":
            body = f"({speaker}) {raw_text}" if speaker else raw_text
        elif cue_type == "bgm":
            if raw_text.startswith("[") and raw_text.endswith("]"):
                body = raw_text
            else:
                body = f"[♪ {raw_text}]"
        else:
            if raw_text.startswith("[") and raw_text.endswith("]"):
                body = raw_text
            else:
                body = f"[{raw_text}]"

        lines.append(str(cue.get("id", idx)))
        lines.append(f"{start_str} --> {end_str}")
        lines.append(body)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def export_i3_segments(track: dict[str, Any], naming: str = "camel") -> list[dict[str, Any]]:
    """
    타 파트(화면해설 빈 구간 계산·공통 플레이어) 공유용 경량 구간 배열로 내보낸다.
    - naming='camel': [{startMs, endMs, cueType: dialogue|sfx|bgm, text, speaker}]
    - naming='snake': [{start_ms, end_ms, kind: dialogue|effect|music, text, speaker}]
    """
    out: list[dict[str, Any]] = []
    for cue in sorted(track.get("cues", []), key=lambda c: int(c["startMs"])):
        cue_type = cue.get("cueType", "sfx")
        if cue_type == "description":
            continue
        if naming == "snake":
            item: dict[str, Any] = {
                "start_ms": int(cue["startMs"]),
                "end_ms": int(cue["endMs"]),
                "kind": CUE_TYPE_TO_KIND.get(cue_type, "effect"),
                "text": str(cue.get("text", "")),
            }
            if cue.get("speaker"):
                item["speaker"] = cue["speaker"]
        else:
            item = {
                "startMs": int(cue["startMs"]),
                "endMs": int(cue["endMs"]),
                "cueType": cue_type,
                "text": str(cue.get("text", "")),
            }
            if cue.get("speaker"):
                item["speaker"] = cue["speaker"]
        out.append(item)
    return out


def extract_dialogue_gaps(
    track: dict[str, Any],
    total_duration_ms: int | None = None,
    min_gap_ms: int = 800,
) -> list[dict[str, int]]:
    """
    대사(dialogue) 구간이 겹치지 않는 빈 시간 틈을 계산해 화면해설 배치 모듈에 넘길 목록을 만든다.
    """
    cues = track.get("cues", [])
    if total_duration_ms is None:
        total_duration_ms = max((int(c["endMs"]) for c in cues), default=0)

    intervals = sorted(
        (max(0, int(c["startMs"])), min(total_duration_ms, int(c["endMs"])))
        for c in cues
        if c.get("cueType") == "dialogue" and int(c["endMs"]) > int(c["startMs"])
    )

    merged: list[tuple[int, int]] = []
    for s, e in intervals:
        if not merged or s > merged[-1][1]:
            merged.append((s, e))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))

    gaps: list[dict[str, int]] = []
    cursor = 0
    for s, e in merged:
        if s - cursor >= min_gap_ms:
            gaps.append({"startMs": cursor, "endMs": s, "durationMs": s - cursor})
        cursor = max(cursor, e)
    if total_duration_ms - cursor >= min_gap_ms:
        gaps.append({"startMs": cursor, "endMs": total_duration_ms, "durationMs": total_duration_ms - cursor})
    return gaps
