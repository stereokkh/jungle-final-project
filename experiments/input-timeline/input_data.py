"""소리 시간표, 화면 글자, 고른 프레임을 시간 순서로 합치고 LLM에 보낼 요청을 만든다.

여기서는 LLM을 부르지 않는다. 요청 모양은 Gemini Interactions API(vlm-caption과 같은 API)를 따른다.
"""

import base64
from bisect import bisect_right
from pathlib import Path

MODEL = "gemini-3.8-flash"
RESOLUTION = "low"
IMAGE_TOKENS = 280  # 이미지 한 장을 low로 볼 때의 대략값(Google 문서)
MAX_REQUEST_BYTES = 20_000_000  # 이미지를 요청에 직접 넣을 때의 한도(Google 문서)
SAME_MOMENT = 0.05  # 결과마다 시각을 반올림한 자리가 달라서, 한두 프레임 차이는 같은 순간으로 본다
NO_FRAME_STEP = 5.0  # 프레임이 없는 영상은 이만큼씩 끊는다

# 아직 품질을 재지 않은 초안이다. 보내는 형식을 보려고 둔 것이다.
PROMPT = """영상을 시간 순서로 나눈 자료다. 구간마다 그 사이에 시작한 말, 소리, 화면 글자와 화면 한 장이 있다.
이 자료를 보고 한국어 캡션을 구간별로 써라. 캡션은 시각장애인용 화면해설을 만드는 재료로 쓴다.
- 화면에 보이는 것만 쓴다. 이유나 기분은 짐작하지 않는다.
- 말, 소리, 화면 글자는 프로그램이 뽑은 것이라 틀릴 수 있다. 화면과 다르면 화면을 따른다.
- 화자 A, B는 목소리를 나눈 표시일 뿐이다. 화면의 누구인지 단정하지 않는다.
- 문장은 "~한다"로 끝낸다. 시각은 초로 쓰고 영상 길이를 넘지 않는다."""

SCHEMA = {
    "type": "object",
    "properties": {
        "segments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "start_seconds": {"type": "number"},
                    "end_seconds": {"type": "number"},
                    "caption": {"type": "string"},
                },
                "required": ["start_seconds", "end_seconds", "caption"],
            },
        }
    },
    "required": ["segments"],
}


def clock(t: float) -> str:
    tenths = int(t * 10 + 0.5)
    return f"{tenths // 600}:{tenths // 10 % 60:02d}.{tenths % 10}"


def speaker_name(number: int | None) -> str:
    if not number:
        return "화자 모름"
    return f"화자 {chr(64 + number)}" if number <= 26 else f"화자 {number}"


def read_events(audio: dict | None, ocr: dict | None) -> tuple[list[dict], list[dict]]:
    """두 결과를 같은 모양의 줄로 바꿔 시간 순서로 섞는다. 오래 떠 있는 글자(로고)는 따로 준다."""
    events, fixed = [], []
    for row in (audio or {}).get("timeline", []):
        if row["type"] == "speech":
            event = {"kind": "speech", "label": f"말({speaker_name(row['speaker'])})", "text": row["text"]}
        else:
            event = {"kind": "sound", "label": "소리", "text": ", ".join([row["label"], *row["also"]]),
                     "score": row["score"]}
        events.append({"start": row["start"], "end": row["end"], **event})
    for row in (ocr or {}).get("texts", []):
        event = {"start": row["start"], "end": row["end"], "kind": "text", "label": "화면 글자",
                 "text": row["text"], "score": row["score"]}
        (fixed if row["fixed"] else events).append(event)
    return sorted(events, key=lambda e: e["start"]), fixed


def make_sections(frames: list[dict], events: list[dict], duration: float) -> list[dict]:
    """프레임 시각에서 끊고, 각 줄은 시작한 시각이 든 구간에 한 번만 넣는다."""
    if frames:
        # 첫 프레임보다 먼저 시작한 말도 들어가도록 첫 구간은 0초부터다.
        starts = [0.0, *(f["time"] for f in frames[1:])]
    else:
        count = int(max([duration, *(e["start"] for e in events)]) // NO_FRAME_STEP) + 1
        starts = [i * NO_FRAME_STEP for i in range(count)]
    ends = [*starts[1:], max(duration, starts[-1])]
    sections = [{"start": s, "end": e, "frame": frames[i] if frames else None, "events": []}
                for i, (s, e) in enumerate(zip(starts, ends, strict=True))]
    for event in events:
        sections[bisect_right(starts, event["start"] + SAME_MOMENT) - 1]["events"].append(event)
    return [s for s in sections if s["frame"] or s["events"]]


def section_text(section: dict) -> str:
    lines = [f"[{clock(section['start'])}~{clock(section['end'])}]"]
    lines += [f"{e['label']} {clock(e['start'])}~{clock(e['end'])}: {e['text']}" for e in section["events"]]
    if section["frame"]:
        lines.append(f"화면 {clock(section['frame']['time'])}:")
    return "\n".join(lines)


def intro_text(duration: float, fixed: list[dict]) -> str:
    lines = [PROMPT, "", f"영상 길이: {duration:.1f}초"]
    if fixed:
        lines.append("오래 떠 있는 글자(로고 등):")
        lines += [f"{clock(e['start'])}~{clock(e['end'])}: {e['text']}" for e in fixed]
    return "\n".join(lines)


def build_request(sections: list[dict], duration: float, fixed: list[dict], frame_dir: Path) -> dict:
    """그대로 보낼 수 있는 요청 본문. 구간마다 글 다음에 그 구간의 화면을 둔다."""
    parts = [{"type": "text", "text": intro_text(duration, fixed)}]
    for section in sections:
        parts.append({"type": "text", "text": section_text(section)})
        if section["frame"]:
            data = (frame_dir / f"{section['frame']['name']}.jpg").read_bytes()
            parts.append({"type": "image", "mime_type": "image/jpeg",
                          "data": base64.b64encode(data).decode(), "resolution": RESOLUTION})
    return {
        "model": MODEL,
        "store": False,
        "input": parts,
        "response_format": {"type": "text", "mime_type": "application/json", "schema": SCHEMA},
        "generation_config": {"thinking_level": "low", "max_output_tokens": round(3000 + 100 * duration)},
    }


def shorten(request: dict) -> dict:
    """화면에 보일 때만 쓴다. 이미지 데이터를 크기 표시로 바꾼다."""
    parts = [{**p, "data": f"(base64 {len(p['data']):,}자 생략)"} if p["type"] == "image" else p
             for p in request["input"]]
    return {**request, "input": parts}
