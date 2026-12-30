import hashlib
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Response

from src.db import connect
from src.errors import ApiError
from src.modules.sound.captions import to_vtt

router = APIRouter(tags=["sound"])

SELECT = """
SELECT t.id, t.version, t.reviewed, t.body
FROM videos v LEFT JOIN caption_tracks t ON t.video_id = v.video_id AND t.is_public
WHERE v.status = 'published' AND v.video_id = %s
"""


@router.get("/videos/{video_id}/captions")
def get_captions(
    video_id: str,
    format: Literal["json", "vtt"] = "json",
    if_none_match: Annotated[str, Header()] = "",
) -> Response:
    """저장된 자막만 보내요. 작업을 만들지 않고 AI도 부르지 않아요(I4)."""
    row = None
    if "\0" not in video_id:
        with connect() as conn:
            row = conn.execute(SELECT, [video_id]).fetchone()
    if row is None:
        raise ApiError(404, "video_not_found", "없거나 아직 공개하지 않은 영상입니다.")
    if row["id"] is None:
        raise ApiError(404, "captions_not_found", "아직 자막이 없습니다.")

    if format == "vtt":
        content, kind = to_vtt(row["body"]["cues"]), "text/vtt; charset=utf-8"
    else:
        track = {
            "schemaVersion": 1,
            "videoId": video_id,
            "trackId": row["id"],
            "version": row["version"],
            "aiGenerated": True,
            "reviewed": row["reviewed"],
        }
        content = json.dumps(track | row["body"], ensure_ascii=False)
        kind = "application/json"
    # 내용으로 만들어서 JSON과 VTT의 값이 다르고, 내용이 바뀌면 이 값도 바뀌어요.
    etag = f'"{hashlib.sha256(content.encode()).hexdigest()[:32]}"'
    # no-cache는 저장하되 쓰기 전에 바뀌었는지 물어보라는 뜻이에요.
    headers = {"ETag": etag, "Cache-Control": "no-cache"}
    # CloudFront가 압축하면서 앞에 W/를 붙일 수 있어요.
    known = [tag.strip().removeprefix("W/") for tag in if_none_match.split(",")]
    if etag in known or "*" in known:
        return Response(status_code=304, headers=headers)
    return Response(content, media_type=kind, headers=headers)
