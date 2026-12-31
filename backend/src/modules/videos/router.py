from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel

from src.db import connect
from src.errors import ApiError
from src.modules.sound.sources import ALLOWED

router = APIRouter(tags=["videos"])

TrackStatus = Literal["queued", "processing", "done", "failed"] | None


class Channel(BaseModel):
    id: int
    handle: str | None
    name: str
    picture_url: str | None
    youtube_subscribers: int | None


class Tracks(BaseModel):
    description: TrackStatus
    captions: TrackStatus


class Video(BaseModel):
    """영상 1개. 필드는 docs/interfaces/video-metadata.md(I1)를 따라요."""

    video_id: str
    origin: Literal["upload", "collected"]
    title: str
    description: str
    channel: Channel
    category: str
    tags: list[str]
    series_title: str | None
    episode: int | None
    status: Literal[
        "uploading", "processing", "review", "published", "hidden", "failed"
    ]
    tracks: Tracks
    view_count: int
    created_at: datetime
    published_at: datetime | None
    duration_ms: int | None
    has_audio: bool | None
    thumbnail_url: str | None
    playback_url: str | None
    reviewed_at: datetime | None
    source_url: str | None
    license: str | None
    license_url: str | None
    credit: str | None
    can_make_captions: bool  # 자막이 없을 때 만들어 달라고 할 수 있는지


class VideoPage(BaseModel):
    items: list[Video]
    next_page: int | None


# raw_key와 flags는 서버 안에서만 써서 Video에 없어요.
ALL_VIDEOS = f"""
SELECT v.*,
       json_build_object('id', c.id, 'handle', c.handle, 'name', c.name,
                         'picture_url', c.picture_url,
                         'youtube_subscribers', c.youtube_subscribers) AS channel,
       json_build_object('description', v.description_status,
                         'captions', v.captions_status) AS tracks,
       {ALLOWED} AND v.has_audio IS TRUE AS can_make_captions
FROM videos v JOIN channels c ON c.id = v.channel_id
"""
# 시청자에게는 공개된 영상만 보내요.
SELECT = f"{ALL_VIDEOS} WHERE v.status = 'published'"


@router.get("/videos")
def list_videos(
    # PostgreSQL은 글자 속의 \0을 받지 않아요. 큰 page도 숫자 범위를 넘지 않게 막아요.
    category: Annotated[str | None, Query(pattern=r"^[^\x00]*$")] = None,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> VideoPage:
    where = "AND v.category = %(category)s" if category else ""
    query = f"""{SELECT} {where}
        ORDER BY v.published_at DESC, v.video_id
        LIMIT %(limit)s OFFSET %(offset)s"""
    # 한 개를 더 받아 보고, 있으면 다음 쪽이 있는 거예요.
    values = {"category": category, "limit": size + 1, "offset": (page - 1) * size}
    with connect() as conn:
        rows = conn.execute(query, values).fetchall()
    return VideoPage(
        items=rows[:size], next_page=page + 1 if len(rows) > size else None
    )


@router.get("/videos/{video_id}")
def get_video(video_id: str) -> Video:
    row = None
    if "\0" not in video_id:
        with connect() as conn:
            row = conn.execute(f"{SELECT} AND v.video_id = %s", [video_id]).fetchone()
    if row is None:
        raise ApiError(404, "video_not_found", "없거나 아직 공개하지 않은 영상입니다.")
    return Video(**row)


@router.get("/channels/{channel_id}")
def get_channel(channel_id: int) -> Channel:
    with connect() as conn:
        # 공개한 영상이 없는 채널은 아직 보여 주지 않아요
        row = conn.execute(
            """SELECT * FROM channels c WHERE id = %s AND EXISTS (
                   SELECT 1 FROM videos WHERE channel_id = c.id
                   AND status = 'published')""",
            [channel_id],
        ).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "없는 채널입니다.")
    return Channel(**row)
