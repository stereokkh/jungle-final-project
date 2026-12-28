#!/usr/bin/env python3
"""
2단계 연출 AI 에이전트(폰트·움직임 프리셋 선택) + 3단계 규칙 검증·JSON/WebVTT/빈 구간 변환기.
- 1단계 구간 JSON(prediction.json 또는 ground_truth.json)과 선택적 STT 대사 JSON을 입력받아
  자막웹_기술정리.md(schemaVersion=1, usedFonts 포함) 호환 최종 자막 JSON과 WebVTT(.vtt)를 만든다.
- 허용된 폰트(15종)와 광과민성 안전 상한(3 Hz 미만, 1초 이상 읽기 유지)을 코드로 강제한다.

사용 예:
  python agent_style_mapper.py --in output/prediction.json --out output/subtitles.json --vtt-out output/subtitles.vtt
  python agent_style_mapper.py --in output/prediction.json --stt stt.json --gaps-out output/dialogue_gaps.json --out output/subtitles.json
  python agent_style_mapper.py --in output/prediction.json --mode export-prompt --out output/agent_prompt.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from subtitle_validator import (
    ALLOWED_FONTS,
    CUE_TYPE_TO_KIND,
    DEFAULT_FONT_KEY,
    KIND_TO_CUE_TYPE,
    export_i3_segments,
    export_webvtt,
    extract_dialogue_gaps,
    extract_used_fonts,
    normalize_font_key,
    validate_subtitle_track,
)

# 모든 프리셋은 광과민성 안전 기준(깜빡임 3 Hz 미만, 흔들림 0.5초·2 Hz 이하, 사라지기 전 1초 정지)을 따른다.
MOTION_PRESETS: dict[str, dict[str, Any]] = {
    "calm-bottom": {
        "anchor": [0.5, 0.5],
        "keyframes": [
            {"t": 0.0, "x": 0.5, "y": 0.88, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": 0}
        ],
    },
    "shout-pop": {
        "anchor": [0.5, 1.0],
        "keyframes": [
            {"t": 0.0, "x": 0.5, "y": 0.86, "scaleX": 0.9, "scaleY": 1.2, "opacity": 1.0, "rotate": 0, "easing": "ease-in"},
            {"t": 0.12, "x": 0.5, "y": 0.88, "scaleX": 1.25, "scaleY": 0.72, "opacity": 1.0, "rotate": 0, "easing": "ease-out"},
            {"t": 0.25, "x": 0.5, "y": 0.88, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": 0},
        ],
    },
    "slam-edge": {
        "anchor": [0.5, 0.5],
        "keyframes": [
            {"t": 0.0, "x": 0.22, "y": 0.46, "scaleX": 0.78, "scaleY": 1.18, "opacity": 1.0, "rotate": -10},
            {"t": 0.14, "x": 0.92, "y": 0.36, "scaleX": 0.55, "scaleY": 1.42, "opacity": 1.0, "rotate": 0},
            {"t": 0.34, "x": 0.78, "y": 0.72, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": 0},
            {"t": 0.82, "x": 0.78, "y": 0.72, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": 0},
            {"t": 1.0, "x": 0.78, "y": 0.80, "scaleX": 0.65, "scaleY": 0.65, "opacity": 0.0, "rotate": 6},
        ],
    },
    "phone-ring": {
        "anchor": [0.5, 0.5],
        "keyframes": [
            {"t": 0.0, "x": 0.5, "y": 0.36, "scaleX": 0.45, "scaleY": 0.45, "opacity": 0.0, "rotate": 0},
            {"t": 0.12, "x": 0.5, "y": 0.30, "scaleX": 1.08, "scaleY": 1.08, "opacity": 1.0, "rotate": -4},
            {"t": 0.28, "x": 0.5, "y": 0.30, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": 4},
            {"t": 0.42, "x": 0.5, "y": 0.30, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": 0},
            {"t": 0.84, "x": 0.5, "y": 0.30, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": 0},
            {"t": 1.0, "x": 0.5, "y": 0.26, "scaleX": 0.7, "scaleY": 0.7, "opacity": 0.0, "rotate": 0},
        ],
    },
    "shake-short": {
        "anchor": [0.5, 0.5],
        "keyframes": [
            {"t": 0.0, "x": 0.5, "y": 0.84, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": 0},
            {"t": 0.08, "x": 0.49, "y": 0.84, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": -2},
            {"t": 0.16, "x": 0.51, "y": 0.84, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": 2},
            {"t": 0.24, "x": 0.5, "y": 0.84, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": 0},
        ],
    },
    "fade-gone": {
        "anchor": [0.5, 0.5],
        "keyframes": [
            {"t": 0.0, "x": 0.5, "y": 0.84, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": 0},
            {"t": 0.72, "x": 0.5, "y": 0.84, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "rotate": 0},
            {"t": 1.0, "x": 0.5, "y": 0.84, "scaleX": 0.4, "scaleY": 0.4, "opacity": 0.0, "rotate": 0},
        ],
    },
}

# YAMNet AudioSet 실제 출력 라벨(세트 A·B 검증 포함)과 주요 드라마·영화 효과음 키워드 매핑
SFX_KO_RULES: list[tuple[str, str, str, str]] = [
    ("knock", "[똑똑 노크 소리]", "gmarket-sans", "shout-pop"),
    ("door", "[문이 쾅 닫힘]", "gmarket-sans", "slam-edge"),
    ("slam", "[문이 세게 닫힘]", "paperlogy-extrabold", "slam-edge"),
    ("shatter", "[유리가 와장창 깨짐]", "hs-winter-snow", "slam-edge"),
    ("glass", "[유리가 와장창 깨짐]", "hs-winter-snow", "slam-edge"),
    ("alarm", "[알람이 따르릉 울림]", "d2coding", "phone-ring"),
    ("telephone", "[전화벨이 따르릉 울림]", "d2coding", "phone-ring"),
    ("ringtone", "[벨소리가 울림]", "d2coding", "phone-ring"),
    ("bell", "[종·초인종 소리]", "d2coding", "phone-ring"),
    ("beep", "[삐- 전자 알림음]", "galmuri14", "calm-bottom"),
    ("siren", "[사이렌이 크게 울림]", "paperlogy-extrabold", "shake-short"),
    ("horn", "[자동차 경적 빵!]", "gmarket-sans", "shout-pop"),
    ("explosion", "[폭발음 쾅!]", "paperlogy-extrabold", "slam-edge"),
    ("gunshot", "[총성 탕!]", "paperlogy-extrabold", "slam-edge"),
    ("thunder", "[천둥이 쿵 울림]", "paperlogy-extrabold", "shout-pop"),
    ("rain", "[빗소리가 내림]", "hakgyo-mulgyeol", "calm-bottom"),
    ("water", "[물 흐르는 소리]", "hakgyo-mulgyeol", "calm-bottom"),
    ("wind", "[바람이 휙 부는 소리]", "hakgyo-mulgyeol", "calm-bottom"),
    ("fire", "[불길이 화르르 타오름]", "hakgyo-mulgyeol", "shake-short"),
    ("scream", "[날카로운 비명]", "hakgyo-butpen", "shake-short"),
    ("groan", "[낮은 신음 소리]", "nanum-barunpen", "calm-bottom"),
    ("sigh", "[깊은 한숨]", "nanum-barunpen", "fade-gone"),
    ("whisper", "[속삭이는 소리]", "nanum-barunpen", "calm-bottom"),
    ("crying", "[울음소리]", "nanum-barunpen", "shake-short"),
    ("sob", "[흐느끼는 소리]", "nanum-barunpen", "calm-bottom"),
    ("laugh", "[웃음소리]", "bm-kkubulim", "shout-pop"),
    ("giggle", "[키득거리는 웃음]", "hakgyo-dunggeunmiso", "shout-pop"),
    ("clap", "[박수 소리]", "nanum-square-round", "shout-pop"),
    ("applause", "[박수갈채 소리]", "nanum-square-round", "shout-pop"),
    ("dog", "[개 짖는 소리]", "hakgyo-dunggeunmiso", "shout-pop"),
    ("animal", "[동물 울음·움직임 소리]", "hakgyo-dunggeunmiso", "shout-pop"),
    ("cat", "[고양이 울음소리]", "hakgyo-dunggeunmiso", "calm-bottom"),
    ("footstep", "[발소리]", "maruburi", "calm-bottom"),
    ("walk", "[걸음 소리]", "maruburi", "calm-bottom"),
    ("sewing", "[기계가 빠르게 돌아가는 소리]", "d2coding", "shake-short"),
    ("jackhammer", "[공사 진동·드릴 소음]", "paperlogy-extrabold", "shake-short"),
    ("engine", "[엔진 작동 소음]", "gmarket-sans", "calm-bottom"),
    ("vehicle", "[차량·기계 소음]", "gmarket-sans", "calm-bottom"),
    ("car", "[차량 주행음]", "gmarket-sans", "calm-bottom"),
    ("rumble", "[낮게 울리는 진동음]", "maruburi", "calm-bottom"),
    ("stomach", "[낮게 울리는 소리]", "nanum-barunpen", "calm-bottom"),
    ("keyboard", "[키보드 타건음]", "d2coding", "calm-bottom"),
]

BGM_KO_RULES: list[tuple[str, str]] = [
    ("opera", "[♬ 성악·노래가 흐르는 음악]"),
    ("singing", "[♬ 노래가 흐르는 음악]"),
    ("choir", "[♬ 합창 배경음악]"),
    ("piano", "[♬ 피아노 배경음악]"),
    ("guitar", "[♬ 기타 배경음악]"),
    ("violin", "[♬ 현악기 배경음악]"),
    ("drum", "[♬ 리듬이 강한 배경음악]"),
    ("jazz", "[♬ 재즈 배경음악]"),
    ("rock", "[♬ 록 배경음악]"),
    ("hiphop", "[♬ 힙합 배경음악]"),
    ("classical", "[♬ 클래식 배경음악]"),
    ("music", "[♬ 배경음악]"),
]


def _normalize_input_segment(seg: dict[str, Any], fallback_id: int) -> dict[str, Any]:
    """카멜(startMs/cueType)과 스네이크(start_ms/kind) 입력 구간을 모두 표준 내부 모양으로 읽는다."""
    sid = int(seg.get("id", fallback_id))
    start_ms = int(seg["startMs"] if "startMs" in seg else seg["start_ms"])
    end_ms = int(seg["endMs"] if "endMs" in seg else seg["end_ms"])
    raw_type = str(seg.get("cueType") or seg.get("kind") or "sfx").strip().lower()
    cue_type = KIND_TO_CUE_TYPE.get(raw_type, raw_type if raw_type in ("dialogue", "sfx", "bgm") else "sfx")
    return {
        "id": sid,
        "startMs": start_ms,
        "endMs": end_ms,
        "cueType": cue_type,
        "detail": seg.get("detail", ""),
        "confidence": seg.get("confidence"),
        "text": seg.get("text"),
        "speaker": seg.get("speaker"),
        "words": seg.get("words"),
    }


def merge_stt_transcripts(segments: list[dict[str, Any]], stt_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    음성인식(STT) 결과([{startMs/start_ms, endMs/end_ms, text, speaker?}])를
    시간이 가장 많이 겹치는 대사(dialogue) 구간에 채워 넣는다.
    """
    norm_stt = []
    for idx, item in enumerate(stt_items, start=1):
        s = int(item["startMs"] if "startMs" in item else item["start_ms"])
        e = int(item["endMs"] if "endMs" in item else item["end_ms"])
        norm_stt.append({
            "id": idx,
            "startMs": s,
            "endMs": e,
            "text": str(item.get("text", "")).strip(),
            "speaker": item.get("speaker"),
            "words": item.get("words"),
        })

    merged: list[dict[str, Any]] = []
    for idx, raw_seg in enumerate(segments, start=1):
        seg = _normalize_input_segment(raw_seg, idx)
        if seg["cueType"] == "dialogue" and not seg.get("text"):
            matched_texts: list[str] = []
            matched_speaker = seg.get("speaker")
            matched_words = seg.get("words")
            for stt in norm_stt:
                overlap = min(seg["endMs"], stt["endMs"]) - max(seg["startMs"], stt["startMs"])
                if overlap > 0 and stt["text"]:
                    matched_texts.append(stt["text"])
                    if not matched_speaker and stt.get("speaker"):
                        matched_speaker = stt["speaker"]
                    if not matched_words and stt.get("words"):
                        matched_words = stt["words"]
            if matched_texts:
                seg["text"] = " ".join(matched_texts)
                seg["speaker"] = matched_speaker
                seg["words"] = matched_words
        merged.append(seg)
    return merged


def decide_by_rule(seg: dict[str, Any], min_confidence: float = 0.25) -> dict[str, Any]:
    """1단계 분류 구간 하나를 한국어 자막 문구, 정식 fontKey, 움직임 프리셋으로 매핑한다."""
    cue_type = seg.get("cueType", "sfx")
    detail_raw = str(seg.get("detail", "")).strip()
    detail = detail_raw.lower()
    conf = seg.get("confidence")

    if cue_type == "dialogue":
        # STT 텍스트가 있으면 그대로 쓰고, 아직 없으면 영어(Speech) 노출 없이 한국어 자리 표시자를 둔다
        explicit_text = str(seg.get("text") or "").strip()
        return {
            "id": seg["id"],
            "text": explicit_text if explicit_text else "[음성 대사 구간]",
            "fontKey": "pretendard",
            "preset": "calm-bottom",
            "color": "#F2F2F2",
        }

    # 자막웹_규제정리.md 기준: 신뢰도가 임계치 미만이면 지어내지 않고 [알 수 없는 소리]로 표시
    if isinstance(conf, (int, float)) and float(conf) < min_confidence:
        return {
            "id": seg["id"],
            "text": "[알 수 없는 소리]",
            "fontKey": "pretendard",
            "preset": "calm-bottom",
            "color": "#CFCFCF",
        }

    if cue_type == "bgm":
        explicit_text = str(seg.get("text") or "").strip()
        if explicit_text:
            bgm_text = explicit_text
        else:
            bgm_text = "[♬ 배경음악]"
            for key, ko_bgm in BGM_KO_RULES:
                if key in detail:
                    bgm_text = ko_bgm
                    break
        return {
            "id": seg["id"],
            "text": bgm_text,
            "fontKey": "maruburi",
            "preset": "calm-bottom",
            "color": "#88CCEE",
        }

    explicit_sfx = str(seg.get("text") or "").strip()
    if explicit_sfx:
        sfx_text = explicit_sfx if explicit_sfx.startswith("[") else f"[{explicit_sfx}]"
        return {
            "id": seg["id"],
            "text": sfx_text,
            "fontKey": "gmarket-sans",
            "preset": "shout-pop",
            "color": "#FFEE32",
        }

    for key, ko_text, font_key, preset in SFX_KO_RULES:
        if key in detail:
            return {
                "id": seg["id"],
                "text": ko_text,
                "fontKey": font_key,
                "preset": preset,
                "color": "#FFEE32",
            }

    # 매핑 표에 없는 영어 라벨은 원문 영어를 노출하지 않고 [효과음]으로 안전 폴백한다
    return {
        "id": seg["id"],
        "text": "[효과음]",
        "fontKey": "gmarket-sans",
        "preset": "shout-pop",
        "color": "#FFEE32",
    }


def compile_subtitles(
    segments: list[dict[str, Any]],
    choices: dict[int, dict[str, Any]] | None = None,
    min_confidence: float = 0.25,
    track_id: int = 1,
) -> dict[str, Any]:
    """구간 배열을 받아 usedFonts와 안전 상한 검증을 거친 최종 자막 트랙 JSON을 생성한다."""
    choice_map = choices or {}
    cues: list[dict[str, Any]] = []

    for idx, raw_seg in enumerate(segments, start=1):
        seg = _normalize_input_segment(raw_seg, idx)
        sid = seg["id"]
        start_ms = max(0, seg["startMs"])
        end_ms = max(start_ms + 1000, seg["endMs"])  # 최소 1초 읽기 유지 강제
        ch = choice_map.get(sid) or decide_by_rule(seg, min_confidence=min_confidence)

        font_key = normalize_font_key(ch.get("fontKey", DEFAULT_FONT_KEY))
        preset_name = str(ch.get("preset", "calm-bottom"))
        if preset_name not in MOTION_PRESETS:
            preset_name = "calm-bottom"

        cue_type = seg["cueType"]
        override: dict[str, Any] = {"fontKey": font_key}
        if ch.get("color"):
            override["color"] = ch["color"]

        cue_obj: dict[str, Any] = {
            "id": sid,
            "version": 1,
            "startMs": start_ms,
            "endMs": end_ms,
            "layer": 1 if cue_type == "bgm" else 0,
            "cueType": cue_type,
            "kind": CUE_TYPE_TO_KIND.get(cue_type, "effect"),
            "speaker": seg.get("speaker"),
            "text": str(ch.get("text") or "[효과음]"),
            "style": "default",
            "styleOverride": override,
            "motionPreset": preset_name,
            "motion": MOTION_PRESETS[preset_name],
        }
        if isinstance(seg.get("words"), list):
            norm_words = []
            for w in seg["words"]:
                if not isinstance(w, dict):
                    continue
                ws = max(start_ms, int(w.get("startMs", start_ms)))
                we = min(end_ms, max(ws + 50, int(w.get("endMs", end_ms))))
                w_copy = dict(w)
                w_copy["startMs"] = ws
                w_copy["endMs"] = we
                if "fontKey" in w_copy:
                    w_copy["fontKey"] = normalize_font_key(w_copy["fontKey"])
                norm_words.append(w_copy)
            if norm_words:
                cue_obj["words"] = norm_words

        cues.append(cue_obj)

    track: dict[str, Any] = {
        "schemaVersion": 1,
        "trackId": track_id,
        "version": 1,
        "aiGenerated": True,
        "reviewed": False,
        "credit": "시제품 자동 생성 자막 (공개 오디오 데이터 기반, 검수 전)",
        "usedFonts": [DEFAULT_FONT_KEY],
        "styles": {
            "default": {
                "fontKey": DEFAULT_FONT_KEY,
                "fontScale": 0.045,
                "lineHeight": 1.45,
                "color": "#F2F2F2",
                "bgColor": "#121212B3",
                "strokeWidthScale": 0.004,
                "strokeColor": "#000000",
                "align": "center",
            }
        },
        "cues": cues,
    }
    track["usedFonts"] = extract_used_fonts(track)

    validation_errors = validate_subtitle_track(track)
    if validation_errors:
        raise ValueError("생성된 자막 트랙이 안전 검증에 실패했습니다:\n- " + "\n- ".join(validation_errors))
    return track


def export_agent_prompt(segments: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "systemPrompt": (
            "너는 청각장애인용 자막 연출가다. "
            "입력된 오디오 구간 목록을 보고 각 구간의 id에 대해 "
            "허용된 fontKey와 preset 중에서만 골라 JSON 배열로 답하라. "
            "임의의 좌표나 허용 목록 밖의 폰트 이름은 절대 만들지 말라."
        ),
        "allowedFonts": ALLOWED_FONTS,
        "allowedPresets": list(MOTION_PRESETS.keys()),
        "responseSchema": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "text", "fontKey", "preset"],
                "properties": {
                    "id": {"type": "integer"},
                    "text": {"type": "string"},
                    "fontKey": {"type": "string", "enum": list(ALLOWED_FONTS.keys())},
                    "preset": {"type": "string", "enum": list(MOTION_PRESETS.keys())},
                },
            },
        },
        "inputSegments": segments,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="연출 AI 에이전트 프롬프트 생성 + 자막 JSON/WebVTT 안전 변환기")
    parser.add_argument("--in", dest="in_path", required=True, help="1단계 구간 JSON 경로")
    parser.add_argument("--stt", dest="stt_path", default="", help="선택적 STT 대사 타임스탬프 JSON 경로")
    parser.add_argument("--mode", default="rule", choices=["rule", "export-prompt", "compile-agent"])
    parser.add_argument("--agent-out", default="", help="compile-agent 모드 시 에이전트 응답 JSON 경로")
    parser.add_argument("--min-conf", type=float, default=0.25, help="효과음 최소 신뢰도 임계값 (기본 0.25)")
    parser.add_argument("--out", default="output/subtitles.json", help="출력 자막 JSON 경로")
    parser.add_argument("--vtt-out", default="", help="선택적 WebVTT(.vtt) 파일 저장 경로")
    parser.add_argument("--i3-out", default="", help="선택적 I3 공유용 경량 구간 JSON 저장 경로")
    parser.add_argument("--i3-naming", default="camel", choices=["camel", "snake"], help="I3 출력 키 표기 방식")
    parser.add_argument("--gaps-out", default="", help="선택적 화면해설용 대사 빈 구간 JSON 저장 경로")
    args = parser.parse_args()

    segments = json.loads(Path(args.in_path).read_text(encoding="utf-8"))
    if args.stt_path:
        stt_items = json.loads(Path(args.stt_path).read_text(encoding="utf-8"))
        segments = merge_stt_transcripts(segments, stt_items)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if args.mode == "export-prompt":
        payload = export_agent_prompt(segments)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"에이전트 프롬프트·스키마 저장 완료: {out_path} ({len(segments)}구간)")
        return 0

    choices: dict[int, dict[str, Any]] = {}
    if args.mode == "compile-agent":
        if not args.agent_out:
            print("--agent-out 경로가 필요합니다.", file=sys.stderr)
            return 1
        raw_choices = json.loads(Path(args.agent_out).read_text(encoding="utf-8"))
        for item in raw_choices:
            choices[int(item["id"])] = item

    result = compile_subtitles(segments, choices, min_confidence=args.min_conf)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"자막 JSON 생성 완료: {out_path} "
        f"({len(result['cues'])}개 자막, usedFonts={result['usedFonts']})"
    )

    if args.vtt_out:
        vtt_path = Path(args.vtt_out)
        vtt_path.parent.mkdir(parents=True, exist_ok=True)
        vtt_path.write_text(export_webvtt(result), encoding="utf-8")
        print(f"WebVTT 생성 완료: {vtt_path}")

    if args.i3_out:
        i3_path = Path(args.i3_out)
        i3_path.parent.mkdir(parents=True, exist_ok=True)
        i3_data = export_i3_segments(result, naming=args.i3_naming)
        i3_path.write_text(json.dumps(i3_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"I3 경량 구간 저장 완료: {i3_path} ({len(i3_data)}구간, naming={args.i3_naming})")

    if args.gaps_out:
        gaps_path = Path(args.gaps_out)
        gaps_path.parent.mkdir(parents=True, exist_ok=True)
        gaps = extract_dialogue_gaps(result)
        gaps_path.write_text(json.dumps(gaps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"화면해설용 대사 빈 구간 저장 완료: {gaps_path} ({len(gaps)}구간)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
