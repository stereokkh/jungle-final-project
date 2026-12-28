from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Path, Query, Response
from pydantic import BaseModel, Field

from src.db import connect
from src.errors import ApiError
from src.modules.users.auth import CurrentUser
from src.modules.videos.router import SELECT as PUBLISHED_VIDEOS
from src.modules.videos.router import Video

router = APIRouter(tags=["history"])


class Position(BaseModel):
    # PostgreSQL은 글자 속의 \0을 받지 않아요.
    video_id: Annotated[str, Field(pattern=r"^[^\x00]+$")]
    position_ms: Annotated[int, Field(ge=0, le=2_147_483_647)]


class SavedPosition(Position):
    watched_at: datetime


class HistoryItem(BaseModel):
    video: Video
    position_ms: int
    watched_at: datetime


class HistoryPage(BaseModel):
    items: list[HistoryItem]
    next_page: int | None


@router.post("/history")
def save_history(body: Position, user: CurrentUser) -> SavedPosition:
    with connect() as conn:
        row = conn.execute(
            """INSERT INTO watch_history (user_id, video_id, position_ms)
               SELECT %s, video_id, %s FROM videos
               WHERE video_id = %s AND status = 'published'
               ON CONFLICT (user_id, video_id) DO UPDATE
               SET position_ms = excluded.position_ms, watched_at = now()
               RETURNING video_id, position_ms, watched_at""",
            [user.id, body.position_ms, body.video_id],
        ).fetchone()
    if row is None:
        raise ApiError(404, "video_not_found", "없거나 아직 공개하지 않은 영상입니다.")
    return SavedPosition(**row)


@router.delete("/history", status_code=204)
def delete_all(user: CurrentUser) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM watch_history WHERE user_id = %s", [user.id])


@router.delete("/history/{video_id}", status_code=204)
def delete_one(
    video_id: Annotated[str, Path(pattern=r"^[^\x00]+$")], user: CurrentUser
) -> None:
    """기록이 없어도 204예요. 두 번 눌러도 괜찮아요."""
    with connect() as conn:
        conn.execute(
            "DELETE FROM watch_history WHERE user_id = %s AND video_id = %s",
            [user.id, video_id],
        )


@router.get("/history")
def list_history(
    user: CurrentUser,
    response: Response,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> HistoryPage:
    query = f"""SELECT v.*, h.position_ms, h.watched_at
        FROM watch_history h JOIN ({PUBLISHED_VIDEOS}) v ON v.video_id = h.video_id
        WHERE h.user_id = %s
        ORDER BY h.watched_at DESC, h.video_id
        LIMIT %s OFFSET %s"""
    with connect() as conn:
        rows = conn.execute(query, [user.id, size + 1, (page - 1) * size]).fetchall()
    response.headers["Cache-Control"] = "no-store"
    return HistoryPage(
        items=[HistoryItem(video=Video(**row), **row) for row in rows[:size]],
        next_page=page + 1 if len(rows) > size else None,
    )
