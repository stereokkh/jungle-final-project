#!/usr/bin/env python3
"""
2단계 연출 AI 에이전트(폰트·움직임 프리셋 선택) + 3단계 규칙 검증·JSON 변환기.
- 1단계 구간 JSON(prediction.json 또는 ground_truth.json)을 입력받아
  자막웹_기술정리.md(schemaVersion=1) 호환 최종 자막 JSON을 만든다.
- 허용된 폰트(15종)와 광과민성 안전 상한(3 Hz 미만, 1초 이상 읽기 유지)을 코드로 강제한다.

사용 예:
  python scripts/agent_style_mapper.py --in sample_output/prediction.json --mode rule --out sample_output/subtitles.json
  python scripts/agent_style_mapper.py --in sample_output/prediction.json --mode export-prompt --out sample_output/agent_prompt.json
"""

import argparse
import json
import sys
from pathlib import Path

ALLOWED_FONTS = {
    "pretendard-regular": "기본 본문 대사",
    "gmarket-bold": "큰 소리·충격·강한 효과음",
    "paperlogy-extrabold": "극대 강조·경고",
    "maruburi-regular": "내레이션·다큐·긴장·불안",
    "nanumbarunpen-regular": "속마음·멀어지는 소리·감성",
    "nanumsquareround-regular": "부드러운 예능·친근한 대사",
    "kkubulim-regular": "코믹·과장된 예능 효과음",
    "schoolsafety-roundsmile": "어린이·귀여운 말투",
    "sonpyeonji-regular": "편지 낭독·일기",
    "schoolsafety-picturediary": "어린이 일기·동화",
    "d2coding-regular": "기계음·전화 안내·시스템",
    "galmuri11-regular": "게임·레트로·별풍선 효과음",
    "schoolsafety-wave": "물결·물소리·몽환",
    "schoolsafety-brushpen": "사극·무협·거친 외침",
    "bm-euljiro": "레트로 간판·복고",
}

# 모든 프리셋은 광과민성 안전 기준(깜빡임 3 Hz 미만, 흔들림 0.5초·2 Hz 이하, 사라지기 전 1초 정지)을 따른다.
MOTION_PRESETS = {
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

SFX_KO_RULES = [
    ("door", "[문이 쾅 닫힘]", "gmarket-bold", "slam-edge"),
    ("glass", "[유리가 와장창 깨짐]", "gmarket-bold", "slam-edge"),
    ("alarm", "[알람이 따르릉 울림]", "d2coding-regular", "phone-ring"),
    ("telephone", "[전화벨이 따르릉 울림]", "d2coding-regular", "phone-ring"),
    ("siren", "[사이렌이 크게 울림]", "paperlogy-extrabold", "shake-short"),
    ("horn", "[자동차 경적 빵!]", "gmarket-bold", "shout-pop"),
    ("thunder", "[천둥이 쿵 울림]", "paperlogy-extrabold", "shout-pop"),
    ("rain", "[빗소리가 내림]", "schoolsafety-wave", "calm-bottom"),
    ("clap", "[박수 소리]", "nanumsquareround-regular", "shout-pop"),
    ("laugh", "[웃음소리]", "kkubulim-regular", "shout-pop"),
    ("crying", "[아기 울음소리]", "nanumbarunpen-regular", "shake-short"),
    ("footstep", "[발소리]", "maruburi-regular", "calm-bottom"),
]


def decide_by_rule(seg: dict) -> dict:
    cue_type = seg.get("cueType", "sfx")
    detail = str(seg.get("detail", "")).lower()
    if cue_type == "dialogue":
        return {
            "id": seg["id"],
            "text": seg.get("text") or f"대사 ({seg.get('detail', '')})",
            "fontKey": "pretendard-regular",
            "preset": "calm-bottom",
            "color": "#F2F2F2",
        }
    if cue_type == "bgm":
        return {
            "id": seg["id"],
            "text": f"[♬ 배경음악: {seg.get('detail', '음악')}]",
            "fontKey": "maruburi-regular",
            "preset": "calm-bottom",
            "color": "#88CCEE",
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
    return {
        "id": seg["id"],
        "text": f"[효과음: {seg.get('detail', '소리')}]",
        "fontKey": "gmarket-bold",
        "preset": "shout-pop",
        "color": "#FFEE32",
    }


def compile_subtitles(segments: list[dict], choices: dict[int, dict]) -> dict:
    cues = []
    for seg in segments:
        sid = int(seg["id"])
        start_ms = int(seg["startMs"])
        end_ms = max(start_ms + 1000, int(seg["endMs"]))  # 최소 1초 읽기 유지 강제
        ch = choices.get(sid) or decide_by_rule(seg)

        font_key = ch.get("fontKey", "pretendard-regular")
        if font_key not in ALLOWED_FONTS:
            font_key = "pretendard-regular"
        preset_name = ch.get("preset", "calm-bottom")
        if preset_name not in MOTION_PRESETS:
            preset_name = "calm-bottom"

        cue_type = seg.get("cueType", "sfx")
        if cue_type not in ("dialogue", "sfx", "bgm"):
            cue_type = "sfx"

        override = {"fontKey": font_key}
        if ch.get("color"):
            override["color"] = ch["color"]

        cues.append(
            {
                "id": sid,
                "version": 1,
                "startMs": start_ms,
                "endMs": end_ms,
                "layer": 1 if cue_type == "bgm" else 0,
                "cueType": cue_type,
                "speaker": seg.get("speaker"),
                "text": str(ch.get("text") or f"[{seg.get('detail', '소리')}]"),
                "style": "default",
                "styleOverride": override,
                "motionPreset": preset_name,
                "motion": MOTION_PRESETS[preset_name],
            }
        )

    return {
        "schemaVersion": 1,
        "trackId": 1,
        "version": 1,
        "aiGenerated": True,
        "reviewed": False,
        "credit": "개인 학습 시제품 출력본 (ESC-50 등 공개 데이터 기반)",
        "styles": {
            "default": {
                "fontKey": "pretendard-regular",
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


def export_agent_prompt(segments: list[dict]) -> dict:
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
    parser = argparse.ArgumentParser(description="연출 AI 에이전트 프롬프트 생성 + 자막 JSON 안전 변환기")
    parser.add_argument("--in", dest="in_path", required=True, help="1단계 구간 JSON 경로")
    parser.add_argument("--mode", default="rule", choices=["rule", "export-prompt", "compile-agent"])
    parser.add_argument("--agent-out", default="", help="compile-agent 모드 시 에이전트 응답 JSON 경로")
    parser.add_argument("--out", default="sample_output/subtitles.json", help="출력 JSON 경로")
    args = parser.parse_args()

    segments = json.loads(Path(args.in_path).read_text(encoding="utf-8"))
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if args.mode == "export-prompt":
        payload = export_agent_prompt(segments)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"에이전트 프롬프트·스키마 저장 완료: {out_path} ({len(segments)}구간)")
        return 0

    choices: dict[int, dict] = {}
    if args.mode == "compile-agent":
        if not args.agent_out:
            print("--agent-out 경로가 필요합니다.", file=sys.stderr)
            return 1
        raw_choices = json.loads(Path(args.agent_out).read_text(encoding="utf-8"))
        for item in raw_choices:
            choices[int(item["id"])] = item

    result = compile_subtitles(segments, choices)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"자막 JSON 생성 완료: {out_path} ({len(result['cues'])}개 자막, schemaVersion=1)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
