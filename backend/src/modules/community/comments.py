"""댓글과 답글."""

from datetime import datetime
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, StringConstraints

from src.db import connect
from src.errors import ApiError
from src.limits import limit
from src.modules.community.reactions import (
    MaybeUser,
    MyVote,
    Vote,
    find_video,
    no_store,
    save_vote,
)
from src.modules.users.auth import CurrentUser, User

MAX_PER_MINUTE = 10
router = APIRouter(tags=["community"], dependencies=[Depends(no_store)])

# PostgreSQL은 글자 속의 \0을 받지 않아요.
Text = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=1000, pattern=r"^[^\x00]+$"
    ),
]


class EditComment(BaseModel):
    text: Text


class NewComment(EditComment):
    parent_id: int | None = None  # 답글이면 원래 댓글의 id


class Reply(BaseModel):
    id: int
    name: str
    text: str
    like_count: int
    my_vote: Vote | None
    mine: bool
    created_at: datetime
    edited_at: datetime | None


class Comment(Reply):
    replies: list[Reply]


class CommentPage(BaseModel):
    items: list[Comment]
    next_page: int | None
    total: int  # 답글까지 더한 수


SELECT = """
SELECT c.id, c.parent_id, c.text, c.created_at, c.edited_at, u.name,
       coalesce(c.user_id = %(me)s, false) AS mine,
       (SELECT count(*) FROM comment_votes
        WHERE comment_id = c.id AND vote = 'like') AS like_count,
       (SELECT vote FROM comment_votes
        WHERE comment_id = c.id AND user_id = %(me)s) AS my_vote
FROM comments c JOIN users u ON u.id = c.user_id
"""
ORDER = {"popular": "like_count DESC, c.id DESC", "recent": "c.id DESC"}


def not_found() -> ApiError:
    return ApiError(404, "not_found", "없거나 지워진 댓글입니다.")


def check_mine(conn: psycopg.Connection, comment_id: int, user: User) -> None:
    row = conn.execute(
        "SELECT user_id FROM comments WHERE id = %s FOR UPDATE", [comment_id]
    ).fetchone()
    if row is None:
        raise not_found()
    if row["user_id"] != user.id:
        raise ApiError(403, "forbidden", "내가 쓴 댓글만 고치거나 지울 수 있습니다.")


def read_one(conn: psycopg.Connection, comment_id: int, user: User) -> Reply:
    values = {"me": user.id, "id": comment_id}
    return Reply(**conn.execute(f"{SELECT} WHERE c.id = %(id)s", values).fetchone())


@router.get("/videos/{video_id}/comments")
def list_comments(
    video_id: str,
    user: MaybeUser,
    sort: Literal["popular", "recent"] = "popular",
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> CommentPage:
    values = {"me": user and user.id, "video": video_id}
    values |= {"limit": size + 1, "offset": (page - 1) * size}
    with connect() as conn:
        find_video(conn, video_id)
        total = conn.execute(
            "SELECT count(*) AS n FROM comments WHERE video_id = %s", [video_id]
        ).fetchone()["n"]
        rows = conn.execute(
            f"""{SELECT} WHERE c.video_id = %(video)s AND c.parent_id IS NULL
                ORDER BY {ORDER[sort]} LIMIT %(limit)s OFFSET %(offset)s""",
            values,
        ).fetchall()
        items = {row["id"]: Comment(**row, replies=[]) for row in rows[:size]}
        # shortcut: 답글은 모두 보내요. 답글이 수백 개인 댓글이 생기면 나눠요.
        replies = conn.execute(
            f"{SELECT} WHERE c.parent_id = ANY(%(parents)s) ORDER BY c.id",
            values | {"parents": list(items)},
        )
        for row in replies:
            items[row["parent_id"]].replies.append(Reply(**row))
    return CommentPage(
        items=list(items.values()),
        next_page=page + 1 if len(rows) > size else None,
        total=total,
    )


@router.post("/videos/{video_id}/comments")
def add_comment(video_id: str, body: NewComment, user: CurrentUser) -> Reply:
    message = "댓글을 너무 자주 달았습니다. 잠시 뒤에 다시 해 주세요."
    limit(("comment", user.id), MAX_PER_MINUTE, 60, message)
    with connect() as conn:
        find_video(conn, video_id)
        if body.parent_id is not None:
            # 답글에는 답글을 달 수 없어요. 화면도 한 단계만 보여 줘요.
            parent = conn.execute(
                """SELECT 1 FROM comments
                   WHERE id = %s AND video_id = %s AND parent_id IS NULL
                   FOR KEY SHARE""",
                [body.parent_id, video_id],
            ).fetchone()
            if parent is None:
                raise not_found()
        row = conn.execute(
            """INSERT INTO comments (video_id, user_id, parent_id, text)
               VALUES (%s, %s, %s, %s) RETURNING id""",
            [video_id, user.id, body.parent_id, body.text],
        ).fetchone()
        return read_one(conn, row["id"], user)


@router.patch("/comments/{comment_id}")
def edit_comment(comment_id: int, body: EditComment, user: CurrentUser) -> Reply:
    with connect() as conn:
        check_mine(conn, comment_id, user)
        conn.execute(
            "UPDATE comments SET text = %s, edited_at = now() WHERE id = %s",
            [body.text, comment_id],
        )
        return read_one(conn, comment_id, user)


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: int, user: CurrentUser) -> None:
    with connect() as conn:
        check_mine(conn, comment_id, user)
        conn.execute("DELETE FROM comments WHERE id = %s", [comment_id])


@router.put("/comments/{comment_id}/vote")
def vote_comment(comment_id: int, body: MyVote, user: CurrentUser) -> Reply:
    with connect() as conn:
        found = conn.execute(
            """SELECT 1 FROM comments c JOIN videos v USING (video_id)
               WHERE c.id = %s AND v.status = 'published' FOR KEY SHARE OF c""",
            [comment_id],
        ).fetchone()
        if found is None:
            raise not_found()
        save_vote(conn, "comment", comment_id, user, body.vote)
        return read_one(conn, comment_id, user)
