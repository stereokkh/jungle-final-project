import hashlib
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Response

from src.db import connect
from src.errors import ApiError
from src.limits import ViewerIp, limit
from src.modules.jobs import queue
from src.modules.sound.captions import to_vtt

router = APIRouter(tags=["sound"])

# 사용자 테스트 동안에는 로그인하지 않아도 자막을 만들어 달라고 할 수 있어요.
# 한 곳에 모여 테스트하면 모두 같은 주소로 보여서, 주소마다의 한도는 넉넉하게 둬요.
MOST_PER_HOUR = 20  # 한 주소에서 한 시간에 새로 만들 수 있는 영상 수
MOST_WAITING = 30  # 기다리는 영상이 이만큼이면 더 받지 않아요
WAITING = """
SELECT count(*) AS n FROM ai_jobs JOIN videos USING (video_id)
WHERE type = 'captions' AND ai_jobs.status = 'queued' AND origin = 'collected'
"""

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


@router.post("/videos/{video_id}/caption-jobs")
def make_captions(video_id: str, ip: ViewerIp, response: Response) -> dict[str, str]:
    """자막을 만들어 달라고 해요. 이미 있거나 만드는 중이면 그 상태만 알려 줘요(I4)."""
    response.headers["Cache-Control"] = "no-store"
    query = """SELECT origin, has_audio, captions_status AS status FROM videos
               WHERE status = 'published' AND video_id = %s"""
    with connect() as conn:
        video = None
        if "\0" not in video_id:
            video = conn.execute(query, [video_id]).fetchone()
        if video is None:
            raise ApiError(
                404, "video_not_found", "없거나 아직 공개하지 않은 영상입니다."
            )
        if video["status"] in ("queued", "processing", "done"):
            return {"status": video["status"]}
        # 자막 프로그램(worker.py)이 맡지 않는 영상을 줄 세우면 끝없이 기다려요.
        if video["origin"] != "collected" or video["has_audio"] is not True:
            message = "이 영상은 자막을 만들 수 없습니다."
            raise ApiError(409, "captions_unavailable", message)
        busy = "지금은 요청이 많습니다. 잠시 뒤에 다시 시도해 주세요."
        if conn.execute(WAITING).fetchone()["n"] >= MOST_WAITING:
            raise ApiError(429, "too_many_requests", busy)
        if ip:  # 개발용 서버에서는 주소를 몰라요
            limit(("captions", ip), MOST_PER_HOUR, 3600, busy)
        # 여러 명이 함께 눌러도 작업은 하나예요. 늦은 쪽은 None을 받아요.
        if queue.request(conn, video_id, "captions"):
            response.status_code = 202
            return {"status": "queued"}
        return {"status": conn.execute(query, [video_id]).fetchone()["status"]}
