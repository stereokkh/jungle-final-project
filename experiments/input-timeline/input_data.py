"""소리 시간표, 화면 글자, 고른 프레임을 시간 순서로 합쳐 글로 만든다."""

from bisect import bisect_right

SAME_MOMENT = 0.05  # 결과마다 시각을 반올림한 자리가 달라서, 한두 프레임 차이는 같은 순간으로 본다
NO_FRAME_STEP = 5.0  # 프레임이 없는 영상은 이만큼씩 끊는다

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
        lines.append(f"프레임 {clock(section['frame']['time'])}")
    return "\n".join(lines)


def fixed_text(fixed: list[dict]) -> str:
    """오래 떠 있는 글자는 구간마다 되풀이하지 않고 맨 앞에 한 번만 적는다. 없으면 빈 글."""
    if not fixed:
        return ""
    return "\n".join(["오래 떠 있는 글자(로고 등)",
                      *(f"{clock(e['start'])}~{clock(e['end'])}: {e['text']}" for e in fixed)])
