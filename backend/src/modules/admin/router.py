"""관리자 화면. 형식은 docs/interfaces/admin.md를 따라요."""

from datetime import datetime
from typing import Annotated, Literal

import psycopg
from botocore.exceptions import ClientError
from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, StringConstraints

from src.config import settings
from src.db import connect
from src.errors import ApiError
from src.limits import limit
from src.modules.jobs.queue import JobType, request
from src.modules.upload import convert
from src.modules.upload.router import Category
from src.modules.users.auth import CurrentUser, require_admin

Status = Literal["uploading", "processing", "review", "published", "hidden", "failed"]
TrackStatus = Literal["queued", "processing", "done", "failed"] | None
Work = Literal["failed", "processing", "queued", "done", "waiting"]
Kind = Literal["member", "demo", "admin"]
Reason = Literal[
    "자막이 나오지 않음",
    "해설이 화면과 다름",
    "저작권 침해",
    "번쩍이는 장면",
    "부적절한 내용",
    "기타",
]
# 정지된 사람이 로그인할 때 그대로 봐요. 화면의 목록(admin/Users.jsx)과 같아야 해요.
SuspendReason = Literal[
    "저작권 침해",
    "부적절한 영상",
    "다른 사람을 괴롭히는 글",
    "스팸이나 광고",
    "그 밖의 이용약관 위반",
]
# PostgreSQL은 글자 속의 \0을 받지 않아요.
Text = StringConstraints(strip_whitespace=True, max_length=500, pattern=r"^[^\x00]*$")
Find = Annotated[str, Query(max_length=100, pattern=r"^[^\x00]*$")]
Page = Annotated[int, Query(ge=1, le=1_000_000)]
Size = Annotated[int, Query(ge=1, le=100)]


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin), Depends(no_store)],
)
viewer = APIRouter(tags=["reports"])


class AdminVideo(BaseModel):
    video_id: str
    title: str
    channel: str
    origin: Literal["upload", "collected"]
    license: str | None
    category: str
    status: Status
    description_status: TrackStatus
    captions_status: TrackStatus
    has_audio: bool | None
    duration_ms: int | None
    view_count: int
    created_at: datetime
    fail_reason: str | None


class AdminVideoPage(BaseModel):
    items: list[AdminVideo]
    counts: dict[Work | Literal["all"], int]
    next_page: int | None


class AdminUser(BaseModel):
    id: int
    name: str
    kind: Kind
    channel: str | None
    videos: int
    created_at: datetime | None  # 이 칸이 생기기 전에 만든 계정은 null이에요
    suspended_at: datetime | None
    suspended_reason: str | None  # 사유를 적기 전에 정지한 계정은 null이에요


class AdminUserPage(BaseModel):
    items: list[AdminUser]
    counts: dict[Kind | Literal["all"], int]
    next_page: int | None


class Report(BaseModel):
    id: int
    reason: str
    detail: str
    created_at: datetime
    closed_at: datetime | None
    video: AdminVideo


class ReportPage(BaseModel):
    items: list[Report]
    counts: dict[Literal["all", "new", "closed"], int]
    next_page: int | None


class NewReport(BaseModel):
    reason: Reason
    detail: Annotated[str, Text] = ""


class Suspend(BaseModel):
    reason: SuspendReason


class Retry(BaseModel):
    type: Literal["convert"] | JobType


class Failed(BaseModel):
    videos: int
    convert: int
    description: int
    captions: int
    titles: list[str]


class Overview(BaseModel):
    now: datetime
    month_start: datetime  # 한국 시각으로 이번 달 1일 0시
    failed: Failed
    processing: int
    queued: int
    new_reports: int
    last_report_at: datetime | None
    unpriced_titles: list[str]  # 이번 달 호출의 금액을 모르는 영상
    recent: list[AdminVideo]


VIDEO = """
SELECT v.*, c.name AS channel FROM videos v JOIN channels c ON c.id = v.channel_id
"""
# 영상마다 하나만 골라요. waiting은 아직 만들지 않은 해설이나 자막이 있는 영상이에요.
WORK = """CASE
    WHEN 'failed' IN (v.status, v.description_status, v.captions_status) THEN 'failed'
    WHEN v.status IN ('uploading', 'processing')
         OR 'processing' IN (v.description_status, v.captions_status) THEN 'processing'
    WHEN 'queued' IN (v.description_status, v.captions_status) THEN 'queued'
    WHEN v.description_status = 'done'
         AND (v.captions_status = 'done' OR NOT v.has_audio) THEN 'done'
    ELSE 'waiting' END"""
FOUND = """(%(q)s = '' OR position(lower(%(q)s) IN lower({0})) > 0
            OR position(lower(%(q)s) IN lower({1})) > 0)"""
# 수집한 유튜브 채널마다 만든 계정은 아무도 쓰지 않아서 빼요.
PEOPLE = """
SELECT u.id, u.name, u.created_at, u.suspended_at, u.suspended_reason,
       CASE WHEN u.is_admin THEN 'admin' WHEN u.account LIKE 'demo%%' THEN 'demo'
            ELSE 'member' END AS kind,
       coalesce('@' || c.handle, c.name) AS channel,
       (SELECT count(*) FROM videos WHERE channel_id = c.id) AS videos
FROM users u LEFT JOIN channels c ON c.user_id = u.id
WHERE c.source_id IS NULL
"""


def not_found() -> ApiError:
    return ApiError(404, "video_not_found", "없는 영상입니다.")


def cut(rows: list[dict], page: int, size: int) -> dict:
    """한 줄 더 읽어서 다음 쪽이 있는지 알아요."""
    return {"items": rows[:size], "next_page": page + 1 if len(rows) > size else None}


def count(conn: psycopg.Connection, query: str, names: tuple) -> dict[str, int]:
    """종류마다 몇 개인지. query는 name과 n을 줘요. 없는 종류는 0이에요."""
    found = {row["name"]: row["n"] for row in conn.execute(query)}
    return {"all": sum(found.values())} | {name: found.get(name, 0) for name in names}


def read_video(conn: psycopg.Connection, video_id: str) -> AdminVideo:
    row = None
    if "\0" not in video_id:
        row = conn.execute(f"{VIDEO} WHERE v.video_id = %s", [video_id]).fetchone()
    if row is None:
        raise not_found()
    return AdminVideo(**row)


@router.get("/overview")
def overview() -> Overview:
    with connect() as conn:
        start = conn.execute(
            """SELECT now(), date_trunc('month', now(), 'Asia/Seoul') AS month_start"""
        ).fetchone()
        states = conn.execute(
            f"""SELECT count(*) FILTER (WHERE work = 'failed') AS videos,
                       count(*) FILTER (WHERE work = 'processing') AS processing,
                       count(*) FILTER (WHERE work = 'queued') AS queued,
                       count(*) FILTER (WHERE status = 'failed') AS convert,
                       count(*) FILTER (WHERE description_status = 'failed')
                           AS description,
                       count(*) FILTER (WHERE captions_status = 'failed') AS captions
                FROM (SELECT v.*, {WORK} AS work FROM videos v) v"""
        ).fetchone()
        titles = conn.execute(
            f"""SELECT v.title FROM videos v WHERE {WORK} = 'failed'
                ORDER BY v.created_at DESC, v.video_id LIMIT 2"""
        ).fetchall()
        reports = conn.execute(
            """SELECT count(*) AS new_reports, max(created_at) AS last_report_at
               FROM reports WHERE closed_at IS NULL"""
        ).fetchone()
        unpriced = conn.execute(
            """SELECT v.title FROM ai_calls a JOIN videos v USING (video_id)
               WHERE a.ok AND a.cost_usd IS NULL AND a.created_at >= %s
               GROUP BY v.video_id ORDER BY max(a.created_at) DESC LIMIT 2""",
            [start["month_start"]],
        ).fetchall()
        recent = conn.execute(
            f"{VIDEO} ORDER BY v.created_at DESC, v.video_id LIMIT 3"
        ).fetchall()
    return Overview(
        **start,
        **reports,
        processing=states["processing"],
        queued=states["queued"],
        failed=Failed(**states, titles=[row["title"] for row in titles]),
        unpriced_titles=[row["title"] for row in unpriced],
        recent=recent,
    )


@router.get("/videos")
def list_videos(
    page: Page = 1,
    size: Size = 20,
    work: Work | None = None,
    origin: Literal["upload", "collected"] | None = None,
    category: Category | None = None,
    status: Status | None = None,
    q: Find = "",
    sort: Literal["new", "old"] = "new",
) -> AdminVideoPage:
    values = {
        "work": work, "origin": origin, "category": category, "status": status,
        "q": q.strip(), "limit": size + 1, "offset": (page - 1) * size,
    }  # fmt: skip
    # sort는 위에서 두 가지만 받아서 SQL에 그대로 넣어도 돼요.
    order = "DESC" if sort == "new" else "ASC"
    with connect() as conn:
        rows = conn.execute(
            f"""{VIDEO}
                WHERE (%(work)s::text IS NULL OR {WORK} = %(work)s)
                  AND (%(origin)s::text IS NULL OR v.origin = %(origin)s)
                  AND (%(category)s::text IS NULL OR v.category = %(category)s)
                  AND (%(status)s::text IS NULL OR v.status = %(status)s)
                  AND {FOUND.format("v.title", "c.name")}
                ORDER BY v.created_at {order}, v.video_id
                LIMIT %(limit)s OFFSET %(offset)s""",
            values,
        ).fetchall()
        counts = count(
            conn,
            f"SELECT {WORK} AS name, count(*) AS n FROM videos v GROUP BY 1",
            Work.__args__,
        )
    return AdminVideoPage(**cut(rows, page, size), counts=counts)


@router.post("/videos/{video_id}/retry")
def retry(video_id: str, body: Retry) -> AdminVideo:
    """실패한 것 하나만 다시 시켜요. 이미 잘 된 것을 다시 만들지는 않아요."""
    with connect() as conn:
        video = read_video(conn, video_id)
        done = None
        if body.type == "convert":
            if not settings.media_bucket:
                message = "지금은 영상을 변환할 수 없습니다."
                raise ApiError(503, "service_unavailable", message)
            done = conn.execute(
                """UPDATE videos SET status = 'processing', convert_job = NULL,
                          fail_reason = NULL, retried_at = now()
                   WHERE video_id = %s AND status = 'failed' AND origin = 'upload'
                     AND raw_key IS NOT NULL RETURNING raw_key""",
                [video_id],
            ).fetchone()
            if done:
                try:
                    convert.aws("s3").head_object(
                        Bucket=settings.media_bucket, Key=done["raw_key"]
                    )
                except ClientError as error:
                    status = error.response["ResponseMetadata"]["HTTPStatusCode"]
                    if status not in (403, 404):  # 없는 파일도 403일 수 있어요
                        raise
                    message = "원본 파일이 없어서 올린 사람이 다시 올려야 합니다."
                    raise ApiError(409, "file_missing", message) from None
        elif getattr(video, f"{body.type}_status") == "failed":
            done = request(conn, video_id, body.type)
        if not done:
            message = "실패한 작업만 다시 처리할 수 있습니다."
            raise ApiError(409, "not_failed", message)
        return read_video(conn, video_id)


def move(video_id: str, old: Status, new: Status, message: str) -> AdminVideo:
    with connect() as conn:
        moved = conn.execute(
            "UPDATE videos SET status = %s WHERE video_id = %s AND status = %s",
            [new, video_id, old],
        ).rowcount
        video = read_video(conn, video_id)
    if not moved:
        raise ApiError(409, "wrong_status", message)
    return video


@router.post("/videos/{video_id}/hide")
def hide(video_id: str) -> AdminVideo:
    """공개를 멈춰요. 파일은 지우지 않아요."""
    message = "공개된 영상만 멈출 수 있습니다."
    return move(video_id, "published", "hidden", message)


@router.post("/videos/{video_id}/show")
def show(video_id: str) -> AdminVideo:
    message = "공개를 멈춘 영상만 다시 공개할 수 있습니다."
    return move(video_id, "hidden", "published", message)


@router.get("/users")
def list_users(
    page: Page = 1, size: Size = 20, kind: Kind | None = None, q: Find = ""
) -> AdminUserPage:
    values = {
        "kind": kind, "q": q.strip(), "limit": size + 1, "offset": (page - 1) * size,
    }  # fmt: skip
    with connect() as conn:
        rows = conn.execute(
            f"""SELECT * FROM ({PEOPLE}) p
                WHERE (%(kind)s::text IS NULL OR kind = %(kind)s)
                  AND {FOUND.format("name", "coalesce(channel, '')")}
                ORDER BY array_position('{{admin,member,demo}}', kind),
                         created_at DESC NULLS LAST, id
                LIMIT %(limit)s OFFSET %(offset)s""",
            values,
        ).fetchall()
        people = PEOPLE.replace("%%", "%")  # 값을 넘기지 않으면 %를 그대로 써요
        counts = count(
            conn,
            f"SELECT kind AS name, count(*) AS n FROM ({people}) p GROUP BY 1",
            Kind.__args__,
        )
    return AdminUserPage(**cut(rows, page, size), counts=counts)


def set_suspended(user_id: int, reason: str | None) -> AdminUser:
    """reason이 있으면 정지하고, 없으면 다시 허용해요."""
    with connect() as conn:
        conn.execute(
            """UPDATE users SET suspended_reason = %(reason)s, suspended_at =
                   CASE WHEN %(reason)s::text IS NOT NULL
                        THEN coalesce(suspended_at, now()) END
               WHERE id = %(id)s AND NOT is_admin""",
            {"reason": reason, "id": user_id},
        )
        row = conn.execute(f"{PEOPLE} AND u.id = %s", [user_id]).fetchone()
        if row is None:
            raise ApiError(404, "user_not_found", "없는 사용자입니다.")
        if row["kind"] == "admin":
            raise ApiError(403, "forbidden", "관리자는 정지할 수 없습니다.")
        if reason:  # 다시 허용해도 예전 기기에 남은 로그인은 살아나지 않아요
            conn.execute("DELETE FROM tokens WHERE user_id = %s", [user_id])
    return AdminUser(**row)


@router.post("/users/{user_id}/suspend")
def suspend(user_id: int, body: Suspend) -> AdminUser:
    """바로 로그아웃되고 다시 로그인하지 못해요. 올린 영상은 그대로 보여요."""
    return set_suspended(user_id, body.reason)


@router.post("/users/{user_id}/restore")
def restore(user_id: int) -> AdminUser:
    return set_suspended(user_id, None)


REPORT = f"""
SELECT r.id, r.reason, r.detail, r.created_at, r.closed_at, to_jsonb(v) AS video
FROM reports r JOIN ({VIDEO}) v USING (video_id)
"""


@router.get("/reports")
def list_reports(
    page: Page = 1,
    size: Size = 20,
    state: Literal["new", "closed"] | None = None,
) -> ReportPage:
    with connect() as conn:
        rows = conn.execute(
            f"""{REPORT}
                WHERE %s::text IS NULL OR (r.closed_at IS NULL) = (%s = 'new')
                ORDER BY r.created_at DESC, r.id DESC LIMIT %s OFFSET %s""",
            [state, state, size + 1, (page - 1) * size],
        ).fetchall()
        counts = count(
            conn,
            """SELECT CASE WHEN closed_at IS NULL THEN 'new' ELSE 'closed' END AS name,
                      count(*) AS n FROM reports GROUP BY 1""",
            ("new", "closed"),
        )
    return ReportPage(**cut(rows, page, size), counts=counts)


@router.post("/reports/{report_id}/close")
def close(report_id: int) -> Report:
    """다 본 신고로 바꿔요. 두 번 불러도 처음 끝낸 때가 남아요."""
    with connect() as conn:
        conn.execute(
            """UPDATE reports SET closed_at = now()
               WHERE id = %s AND closed_at IS NULL""",
            [report_id],
        )
        row = conn.execute(f"{REPORT} WHERE r.id = %s", [report_id]).fetchone()
    if row is None:
        raise ApiError(404, "report_not_found", "없는 신고입니다.")
    return Report(**row)


@viewer.post("/videos/{video_id}/reports", status_code=204)
def report(video_id: str, body: NewReport, user: CurrentUser) -> None:
    """시청자가 신고해요. 누가 신고했는지는 관리자 화면에도 보여 주지 않아요."""
    message = "신고를 너무 많이 보냈습니다. 10분 뒤에 다시 해 주세요."
    limit(("report", user.id), 10, 600, message)
    with connect() as conn:
        if (
            "\0" in video_id
            or not conn.execute(
                """INSERT INTO reports (video_id, user_id, reason, detail)
               SELECT video_id, %s, %s, %s FROM videos
               WHERE video_id = %s AND status = 'published'""",
                [user.id, body.reason, body.detail, video_id],
            ).rowcount
        ):
            raise not_found()
