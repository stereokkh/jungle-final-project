import hashlib
import json
import math
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Header, Response
from pydantic import BaseModel

from src.db import connect
from src.errors import ApiError
from src.limits import ViewerIp, limit
from src.modules.jobs import queue
from src.modules.sound.captions import to_vtt
from src.modules.sound.sources import ALLOWED

router = APIRouter(tags=["sound"])

# 사용자 테스트 동안에는 로그인하지 않아도 자막을 만들어 달라고 할 수 있어요.
# 한 곳에 모여 테스트하면 모두 같은 주소로 보여서, 주소마다의 한도는 넉넉하게 둬요.
MOST_PER_HOUR = 20  # 한 주소에서 한 시간에 새로 만들 수 있는 영상 수
MOST_WAITING = 30  # 기다리는 영상이 이만큼이면 더 받지 않아요
WAITING = f"""
SELECT count(*) AS n FROM ai_jobs JOIN videos v USING (video_id)
WHERE type = 'captions' AND ai_jobs.status = 'queued' AND {ALLOWED}
"""

# 영상 1분의 자막을 만드는 데 걸리는 시간(분). 2026-12-30에 배포 서버에서 8편(37분)을
# 50분 안에 만들었어요. 자막 프로그램이나 서버를 바꾸면 다시 재요.
PACE = 1.5
# 다듬기 전의 자막은 차례가 오면 1분 안에 나와서, 앞에 있는 영상만 세요.
# 맡는 순서는 jobs/queue.py의 CLAIM과 같아요. 신호가 끊긴 작업은 만드는 중으로 안 봐요.
LINE = f"""
WITH line AS (
    SELECT j.video_id, j.status,
           row_number() OVER w - 1 AS ahead,
           sum(v.duration_ms) OVER w - v.duration_ms AS before_ms,
           extract(epoch FROM now() - j.updated_at) * 1000 AS spent_ms,
           j.heartbeat_at > now() - interval '2 minutes' AS alive
    FROM ai_jobs j JOIN videos v USING (video_id)
    WHERE j.type = 'captions' AND {ALLOWED}
      AND j.status IN ('queued', 'processing')
    WINDOW w AS (ORDER BY j.status = 'queued', j.updated_at, j.job_key
                 ROWS UNBOUNDED PRECEDING))
SELECT status, ahead, before_ms::float8,
       (SELECT max(spent_ms) FROM line WHERE alive)::float8 AS spent_ms
FROM line WHERE video_id = %s
"""

SELECT = """
SELECT t.id, t.version, t.reviewed, t.body,
       EXISTS (SELECT 1 FROM ai_jobs j WHERE j.video_id = v.video_id
               AND j.type = 'captions' AND j.status IN ('queued', 'processing')
       ) AS polishing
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
            "polishing": row["polishing"],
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


class CaptionJob(BaseModel):
    status: str | None  # 아직 만들어 달라고 한 사람이 없으면 None
    ahead: int | None = None  # 먼저 만들 영상 수. 기다리거나 만드는 중일 때만 있어요
    # 자막이 나올 때까지 남은 시간(분)의 어림. 지금 만드는 영상이 없으면 None이에요.
    # 하루 한도를 다 써서 쉬거나 자막 프로그램이 꺼져 있으면 언제 될지 몰라요.
    minutes: int | None = None


VIDEO = f"""
SELECT {ALLOWED} AS allowed, has_audio, captions_status AS status FROM videos v
WHERE status = 'published' AND video_id = %s
"""


def find_video(conn: psycopg.Connection, video_id: str) -> dict:
    row = None
    if "\0" not in video_id:
        row = conn.execute(VIDEO, [video_id]).fetchone()
    if row is None:
        raise ApiError(404, "video_not_found", "없거나 아직 공개하지 않은 영상입니다.")
    return row


def job_of(conn: psycopg.Connection, video_id: str) -> CaptionJob:
    status = find_video(conn, video_id)["status"]
    row = conn.execute(LINE, [video_id]).fetchone()
    if row is None or status == "done":  # 다듬는 중이어도 이미 볼 수 있으면 done이에요
        return CaptionJob(status=status)
    minutes = None
    if row["spent_ms"] is not None and row["before_ms"] is not None:
        left = row["before_ms"] * PACE - row["spent_ms"]
        minutes = max(1, math.ceil(left / 60_000))
    return CaptionJob(status=row["status"], ahead=row["ahead"], minutes=minutes)


@router.get("/videos/{video_id}/caption-jobs")
def get_caption_job(video_id: str, response: Response) -> CaptionJob:
    """자막이 어디까지 됐는지 알려 줘요. 작업을 만들지 않아요(I4)."""
    response.headers["Cache-Control"] = "no-store"
    with connect() as conn:
        return job_of(conn, video_id)


@router.post("/videos/{video_id}/caption-jobs")
def make_captions(video_id: str, ip: ViewerIp, response: Response) -> CaptionJob:
    """자막을 만들어 달라고 해요. 이미 있거나 만드는 중이면 그 상태만 알려 줘요(I4)."""
    response.headers["Cache-Control"] = "no-store"
    with connect() as conn:
        video = find_video(conn, video_id)
        if video["status"] in ("queued", "processing", "done"):
            return job_of(conn, video_id)
        # 자막 프로그램(worker.py)이 맡지 않는 영상을 줄 세우면 끝없이 기다려요.
        if not video["allowed"] or video["has_audio"] is not True:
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
        return job_of(conn, video_id)
