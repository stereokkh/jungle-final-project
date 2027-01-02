import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from botocore.exceptions import ClientError
from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field, StringConstraints

from src.config import settings
from src.db import connect
from src.errors import ApiError
from src.modules.upload.convert import (
    aws,
    clear_cdn,
    delete_files,
    run_in_background,
)
from src.modules.users.auth import CurrentUser
from src.modules.videos.router import ALL_VIDEOS, Video

router = APIRouter(prefix="/studio/videos", tags=["studio"])
if settings.convert_role and settings.database_url:
    run_in_background()

MAX_BYTES = 2 * 1024**3
MAX_PER_DAY = 5
MINE = f"{ALL_VIDEOS} WHERE c.user_id = %(user_id)s"

# I1의 분류. PostgreSQL은 글자 속의 \0을 받지 않아요.
Category = Literal[
    "드라마", "다큐", "뉴스", "교육", "예능", "스포츠", "연예", "기타",
    "요리", "게임", "음악", "여행", "연예·일상", "나레이션", "버튜버",
]  # fmt: skip
Title = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00]*$"
    ),
]
Description = Annotated[str, Field(max_length=5000, pattern=r"^[^\x00]*$")]
Tag = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=30, pattern=r"^[^\x00]*$"
    ),
]
Tags = Annotated[list[Tag], Field(max_length=20)]


class NewVideo(BaseModel):
    title: Title
    category: Category
    description: Description = ""
    tags: Tags = []
    size_bytes: Annotated[int, Field(ge=1, le=MAX_BYTES)]


class Changes(BaseModel):
    """보낸 것만 바꿔요."""

    title: Title = None
    category: Category = None
    description: Description = None
    tags: Tags = None


class StudioVideo(Video):
    fail_reason: str | None  # status가 failed일 때만 있어요


class StudioPage(BaseModel):
    items: list[StudioVideo]
    next_page: int | None


class Upload(BaseModel):
    """url로 multipart/form-data POST를 보내요. file은 fields 뒤에 넣어요."""

    video_id: str
    url: str
    fields: dict[str, str]
    expires_at: datetime


def read(conn, user_id: int, video_id: str) -> StudioVideo:
    """내 영상만 보여요. 남의 영상은 있는지도 알려 주지 않아요."""
    row = None
    if "\0" not in video_id:
        row = conn.execute(
            f"{MINE} AND v.video_id = %(video_id)s",
            {"user_id": user_id, "video_id": video_id},
        ).fetchone()
    if row is None:
        raise ApiError(404, "video_not_found", "내 영상 가운데 없는 영상입니다.")
    return StudioVideo(**row)


@router.post("", status_code=201)
def create(body: NewVideo, user: CurrentUser, response: Response) -> Upload:
    if user.account.startswith("demo"):
        # 체험 계정은 비밀번호가 없어서, 막지 않으면 아무나 영상을 공개할 수 있어요.
        message = "체험 계정으로는 영상을 올릴 수 없습니다."
        raise ApiError(403, "forbidden", message)
    if not settings.media_bucket:
        raise ApiError(503, "service_unavailable", "지금은 영상을 올릴 수 없습니다.")
    video_id = f"v_{secrets.token_hex(8)}"
    raw_key = f"raw/upload/{video_id}"
    with connect() as conn:
        # 채널 줄을 잠가서, 동시에 여러 번 눌러도 하루 개수를 넘지 못해요.
        channel_id = conn.execute(
            """INSERT INTO channels (name, user_id) VALUES (%s, %s)
               ON CONFLICT (user_id) DO UPDATE SET user_id = excluded.user_id
               RETURNING id""",
            [user.name, user.id],
        ).fetchone()["id"]
        count = conn.execute(
            """SELECT count(*) AS n FROM (
                   SELECT channel_id, created_at FROM videos
                   UNION ALL SELECT channel_id, created_at FROM deleted_videos
               ) all_videos
               WHERE channel_id = %s AND created_at > now() - interval '1 day'""",
            [channel_id],
        ).fetchone()["n"]
        if count >= MAX_PER_DAY:
            message = f"영상은 하루에 {MAX_PER_DAY}개까지 올릴 수 있습니다."
            raise ApiError(429, "too_many_requests", message)
        conn.execute(
            """INSERT INTO videos (video_id, origin, title, description, channel_id,
                                   category, tags, status, raw_key)
               VALUES (%s, 'upload', %s, %s, %s, %s, %s, 'uploading', %s)""",
            [video_id, body.title, body.description, channel_id, body.category,
             body.tags, raw_key],
        )  # fmt: skip
    form = aws("s3").generate_presigned_post(
        settings.media_bucket,
        raw_key,
        # 적은 크기와 다른 파일은 S3가 받지 않아요.
        Conditions=[["content-length-range", body.size_bytes, body.size_bytes]],
        ExpiresIn=3600,
    )
    response.headers["Cache-Control"] = "no-store"
    expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
    return Upload(video_id=video_id, expires_at=expires_at, **form)


@router.post("/{video_id}/uploaded")
def uploaded(video_id: str, user: CurrentUser) -> StudioVideo:
    """파일을 다 올린 뒤 불러요. 두 번 불러도 변환은 한 번만 해요."""
    with connect() as conn:
        if read(conn, user.id, video_id).status == "uploading":
            try:
                aws("s3").head_object(
                    Bucket=settings.media_bucket, Key=f"raw/upload/{video_id}"
                )
            except ClientError as error:
                status = error.response["ResponseMetadata"]["HTTPStatusCode"]
                if status not in (403, 404):  # 목록 권한이 없으면 없는 파일도 403이에요
                    raise
                message = "아직 파일이 올라오지 않았습니다."
                raise ApiError(409, "file_missing", message) from None
            conn.execute(
                """UPDATE videos SET status = 'processing'
                   WHERE video_id = %s AND status = 'uploading'""",
                [video_id],
            )
        return read(conn, user.id, video_id)


@router.get("")
def list_mine(
    user: CurrentUser,
    response: Response,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> StudioPage:
    query = f"""{MINE} ORDER BY v.created_at DESC, v.video_id
        LIMIT %(limit)s OFFSET %(offset)s"""
    values = {"user_id": user.id, "limit": size + 1, "offset": (page - 1) * size}
    with connect() as conn:
        rows = conn.execute(query, values).fetchall()
    response.headers["Cache-Control"] = "no-store"
    return StudioPage(
        items=rows[:size], next_page=page + 1 if len(rows) > size else None
    )


@router.get("/{video_id}")
def get_mine(video_id: str, user: CurrentUser, response: Response) -> StudioVideo:
    response.headers["Cache-Control"] = "no-store"
    with connect() as conn:
        return read(conn, user.id, video_id)


@router.patch("/{video_id}")
def change(video_id: str, body: Changes, user: CurrentUser) -> StudioVideo:
    changes = body.model_dump(exclude_unset=True)
    with connect() as conn:
        read(conn, user.id, video_id)
        if changes:
            # 이름은 Changes에 적은 네 가지뿐이라 SQL에 그대로 넣어도 돼요.
            columns = ", ".join(f"{name} = %({name})s" for name in changes)
            conn.execute(
                f"UPDATE videos SET {columns} WHERE video_id = %(video_id)s",
                changes | {"video_id": video_id},
            )
        return read(conn, user.id, video_id)


@router.post("/{video_id}/publish")
def publish(video_id: str, user: CurrentUser) -> StudioVideo:
    """편집 창에서 [공개]를 누르면 불러요. 해설과 자막이 없어도 공개할 수 있어요."""
    with connect() as conn:
        read(conn, user.id, video_id)
        conn.execute(
            """UPDATE videos
               SET status = 'published', published_at = now(), reviewed_at = now()
               WHERE video_id = %s AND status = 'review'""",
            [video_id],
        )
        video = read(conn, user.id, video_id)
    if video.status != "published":
        raise ApiError(409, "not_ready", "변환이 끝난 영상만 공개할 수 있습니다.")
    return video


@router.delete("/{video_id}", status_code=204)
def delete(video_id: str, user: CurrentUser) -> None:
    """올린 영상이나 다시보기를 지워요. 해설, 자막, 댓글도 지워지고 되돌릴 수 없어요."""
    with connect() as conn:
        read(conn, user.id, video_id)
        # 줄을 잠가서, 지우는 동안 변환이 시작되지 못하게 해요.
        row = conn.execute(
            "SELECT raw_key, playback_url FROM videos WHERE video_id = %s FOR UPDATE",
            [video_id],
        ).fetchone()
        if read(conn, user.id, video_id).status == "processing":
            # 지금 지우면 변환이 끝나면서 파일이 다시 생겨요.
            message = "변환 중인 영상입니다. 변환이 끝난 뒤 지울 수 있습니다."
            raise ApiError(409, "still_converting", message)
        replay = row["raw_key"] is None  # 다시보기는 올린 원본이 없어요
        # 파일을 먼저 지워요. 실패하면 영상이 남아 있어서 다시 할 수 있어요.
        delete_files([video_id], live=replay)
        if row["playback_url"]:
            try:
                clear_cdn(video_id, live=replay)
            except ClientError as error:
                if error.response["Error"]["Code"] != "TooManyInvalidationsInProgress":
                    raise
                message = "지우는 영상이 많습니다. 몇 분 뒤에 다시 지워 주세요."
                raise ApiError(503, "service_unavailable", message) from None
        conn.execute(
            """INSERT INTO deleted_videos (channel_id, created_at, converted_at,
                                          duration_ms)
               SELECT channel_id, created_at,
                      CASE WHEN convert_job IS NOT NULL
                           THEN coalesce(retried_at, created_at) END, duration_ms
               FROM videos WHERE video_id = %s""",
            [video_id],
        )
        conn.execute("DELETE FROM videos WHERE video_id = %s", [video_id])
