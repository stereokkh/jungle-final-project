"""조회수, 좋아요, 구독."""

from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel

from src.db import connect
from src.errors import ApiError
from src.modules.users.auth import CurrentUser, User, bearer, current_user
from src.modules.videos.router import Channel


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


def maybe_user(sent: Annotated[object, Depends(bearer)]) -> User | None:
    return current_user(sent) if sent else None


# 로그인하지 않아도 볼 수 있지만, 토큰을 보내면 내가 누른 것도 알려 줘요.
MaybeUser = Annotated[User | None, Depends(maybe_user)]
Vote = Literal["like", "dislike"]

router = APIRouter(tags=["community"], dependencies=[Depends(no_store)])


class Viewer(BaseModel):
    viewer_id: UUID


class ViewCount(BaseModel):
    view_count: int


class MyVote(BaseModel):
    vote: Vote | None  # null이면 취소해요


class Subscription(BaseModel):
    subscribed: bool
    subscriber_count: int


class Reactions(Subscription):
    like_count: int
    my_vote: Vote | None


class ChannelPage(BaseModel):
    items: list[Channel]
    next_page: int | None


def find_video(conn: psycopg.Connection, video_id: str) -> dict:
    row = None
    if "\0" not in video_id:
        row = conn.execute(
            """SELECT channel_id, view_count FROM videos
               WHERE video_id = %s AND status = 'published'""",
            [video_id],
        ).fetchone()
    if row is None:
        raise ApiError(404, "video_not_found", "없거나 아직 공개하지 않은 영상입니다.")
    return row


def save_vote(
    conn: psycopg.Connection,
    target: Literal["video", "comment"],
    target_id: str | int,
    user: User,
    vote: Vote | None,
) -> None:
    table, column = f"{target}_votes", f"{target}_id"
    if vote is None:
        conn.execute(
            f"DELETE FROM {table} WHERE {column} = %s AND user_id = %s",
            [target_id, user.id],
        )
    else:
        conn.execute(
            f"""INSERT INTO {table} ({column}, user_id, vote) VALUES (%s, %s, %s)
                ON CONFLICT ({column}, user_id) DO UPDATE SET vote = excluded.vote""",
            [target_id, user.id, vote],
        )


def read_subscription(
    conn: psycopg.Connection, channel_id: int, user: User | None
) -> dict:
    return conn.execute(
        """SELECT count(*) AS subscriber_count,
                  coalesce(bool_or(user_id = %s), false) AS subscribed
           FROM subscriptions WHERE channel_id = %s""",
        [user and user.id, channel_id],
    ).fetchone()


def read_reactions(
    conn: psycopg.Connection, video_id: str, channel_id: int, user: User | None
) -> Reactions:
    votes = conn.execute(
        """SELECT count(*) FILTER (WHERE vote = 'like') AS like_count,
                  max(vote) FILTER (WHERE user_id = %s) AS my_vote
           FROM video_votes WHERE video_id = %s""",
        [user and user.id, video_id],
    ).fetchone()
    return Reactions(**votes, **read_subscription(conn, channel_id, user))


@router.post("/videos/{video_id}/views")
def add_view(video_id: str, body: Viewer) -> ViewCount:
    """조회수를 올려요. 같은 브라우저는 영상마다 하루에 한 번만 세요."""
    # shortcut: viewer_id를 바꿔 가며 부르면 조회수가 부풀어요.
    # 조회수로 순위나 정산을 하기 전에 막아요.
    with connect() as conn:
        video = find_video(conn, video_id)
        counted = conn.execute(
            """WITH new AS (
                   INSERT INTO video_views (video_id, viewer_id) VALUES (%s, %s)
                   ON CONFLICT (video_id, viewer_id) DO UPDATE SET counted_at = now()
                   WHERE video_views.counted_at <= now() - interval '1 day'
                   RETURNING video_id)
               UPDATE videos v SET view_count = view_count + 1
               FROM new WHERE v.video_id = new.video_id RETURNING v.view_count""",
            [video_id, body.viewer_id],
        ).fetchone()
    return ViewCount(**(counted or video))


@router.get("/videos/{video_id}/reactions")
def get_reactions(video_id: str, user: MaybeUser) -> Reactions:
    with connect() as conn:
        video = find_video(conn, video_id)
        return read_reactions(conn, video_id, video["channel_id"], user)


@router.put("/videos/{video_id}/vote")
def vote_video(video_id: str, body: MyVote, user: CurrentUser) -> Reactions:
    with connect() as conn:
        video = find_video(conn, video_id)
        save_vote(conn, "video", video_id, user, body.vote)
        return read_reactions(conn, video_id, video["channel_id"], user)


@router.get("/channels/{channel_id}/subscription")
def get_subscription(channel_id: int, user: MaybeUser) -> Subscription:
    with connect() as conn:
        return Subscription(**read_subscription(conn, channel_id, user))


@router.put("/channels/{channel_id}/subscription")
def subscribe(channel_id: int, user: CurrentUser) -> Subscription:
    with connect() as conn:
        found = conn.execute(
            "SELECT 1 FROM channels WHERE id = %s FOR KEY SHARE", [channel_id]
        ).fetchone()
        if found is None:
            raise ApiError(404, "not_found", "없는 채널입니다.")
        conn.execute(
            """INSERT INTO subscriptions (channel_id, user_id) VALUES (%s, %s)
               ON CONFLICT DO NOTHING""",
            [channel_id, user.id],
        )
        return Subscription(**read_subscription(conn, channel_id, user))


@router.delete("/channels/{channel_id}/subscription")
def unsubscribe(channel_id: int, user: CurrentUser) -> Subscription:
    with connect() as conn:
        conn.execute(
            "DELETE FROM subscriptions WHERE channel_id = %s AND user_id = %s",
            [channel_id, user.id],
        )
        return Subscription(**read_subscription(conn, channel_id, user))


@router.get("/subscriptions")
def list_subscriptions(
    user: CurrentUser,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ChannelPage:
    with connect() as conn:
        rows = conn.execute(
            """SELECT c.*
               FROM subscriptions s JOIN channels c ON c.id = s.channel_id
               WHERE s.user_id = %s ORDER BY s.subscribed_at DESC, c.id
               LIMIT %s OFFSET %s""",
            [user.id, size + 1, (page - 1) * size],
        ).fetchall()
    return ChannelPage(
        items=rows[:size], next_page=page + 1 if len(rows) > size else None
    )
