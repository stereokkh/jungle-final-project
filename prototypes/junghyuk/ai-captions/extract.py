"""자막을 화면이 읽는 형식(I3)으로 바꾸고 저장한다."""

import re
from pathlib import Path


def to_json(video_id: str, lines: list[tuple[int, int, str]], version: int) -> dict:
    """I3 형식. "(이름) 문구"로 시작하는 줄은 말한 사람을 speaker로 뺀다."""
    cues = []
    for i, (start, end, text) in enumerate(lines, 1):
        who = re.match(r"\(([^)]+)\)\s*(.+)", text)
        cues.append({
            "id": i, "version": 1, "startMs": start, "endMs": end, "layer": 0, "cueType": "dialogue",
            "speaker": who[1] if who else None, "text": who[2] if who else text, "style": "default",
        })  # fmt: skip
    return {
        "schemaVersion": 1, "videoId": video_id, "trackId": 1, "version": version,
        "aiGenerated": True, "reviewed": False, "credit": "AI가 만든 자막 (검수 전)",
        "usedFonts": ["pretendard"], "styles": {"default": {"fontKey": "pretendard", "fontScale": 0.045}},
        "cues": cues,
    }  # fmt: skip


def save(path: Path, data: str) -> None:
    """다 쓴 뒤에 이름을 바꾼다. 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다."""
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(data, encoding="utf-8")
    temp.replace(path)
