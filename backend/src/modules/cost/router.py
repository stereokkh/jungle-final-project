from datetime import datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AwareDatetime, BaseModel

from src.db import connect
from src.errors import ApiError
from src.modules.users.auth import require_admin

router = APIRouter(tags=["cost"], dependencies=[Depends(require_admin)])


class CostSum(BaseModel):
    """금액은 USD예요. 금액을 모르는 호출은 금액에 없고 unknown_calls로 세요."""

    cost_usd: Decimal | None
    calls: int
    unknown_calls: int
    unpriced_calls: int  # 그 가운데 성공했는데 단가가 없는 호출


class PartCost(CostSum):
    part: str


class VideoCost(CostSum):
    video_id: str
    title: str | None  # 지운 영상은 null
    duration_ms: int | None
    has_audio: bool | None
    description_status: str | None
    captions_status: str | None
    parts: list[PartCost]


class TenMinutes(BaseModel):
    """해설과 자막을 모두 만든 영상으로 셈한 10분당 금액(지표 M4)"""

    videos: int
    description: Decimal | None
    sound: Decimal | None


class CostPage(BaseModel):
    total: CostSum  # total과 parts는 다시 처리한 것과 영상과 상관없는 호출도 세요
    parts: list[PartCost]
    video_count: int
    video_total: CostSum
    video_parts: list[PartCost]
    ten_minutes: TenMinutes
    items: list[VideoCost]
    next_page: int | None


class Call(BaseModel):
    created_at: datetime
    part: str
    provider: str
    model: str
    unit: str
    input_amount: int | None
    output_amount: int | None
    cost_usd: Decimal | None
    ok: bool


class VideoCalls(VideoCost):
    channel: str
    status: str
    view_count: int
    failed_calls: int
    calls_after_publish: int
    items: list[Call]  # 오래된 것부터 200개까지


SUMS = """sum(cost_usd) AS cost_usd, count(*) AS calls,
          count(*) FILTER (WHERE cost_usd IS NULL) AS unknown_calls,
          count(*) FILTER (WHERE ok AND cost_usd IS NULL) AS unpriced_calls"""
RECENT = "created_at >= coalesce(%s, '-infinity'::timestamptz)"
# ROLLUP은 파트별 합계 뒤에 전체 합계(part가 NULL인 줄)를 하나 더해 줘요.
BY_PART = f"""SELECT part, {SUMS} FROM ai_calls WHERE {RECENT}
GROUP BY ROLLUP (part) ORDER BY part"""
# 영상과 파트마다 가장 최근 버전의 작업만 골라요(I7의 M4). job_key의 끝이 버전이에요.
# latest가 거짓이면 다시 처리한 것까지 모두예요.
VERSION = r"substring(job_key FROM '\d+$')::int"
CHOSEN = f"""
WITH calls AS (
    SELECT *, {VERSION} IS NOT DISTINCT FROM
              max({VERSION}) OVER (PARTITION BY video_id, part) AS newest
    FROM ai_calls WHERE video_id IS NOT NULL AND {RECENT}),
chosen AS (SELECT * FROM calls WHERE newest OR NOT %s)
"""
VIDEO_PARTS = f"""{CHOSEN}
SELECT part, {SUMS}, count(DISTINCT video_id) AS videos
FROM chosen GROUP BY ROLLUP (part) ORDER BY part"""
BY_VIDEO = f"""{CHOSEN},
p AS (SELECT video_id, part, {SUMS} FROM chosen GROUP BY video_id, part)
SELECT p.video_id, v.title, v.duration_ms, v.has_audio, v.description_status,
       v.captions_status, sum(p.cost_usd) AS cost_usd, sum(p.calls) AS calls,
       sum(p.unknown_calls) AS unknown_calls, sum(p.unpriced_calls) AS unpriced_calls,
       json_agg(json_build_object('part', p.part, 'cost_usd', p.cost_usd::text,
                                  'calls', p.calls, 'unknown_calls', p.unknown_calls,
                                  'unpriced_calls', p.unpriced_calls)
                ORDER BY p.part) AS parts
FROM p LEFT JOIN videos v ON v.video_id = p.video_id
GROUP BY p.video_id, v.video_id
ORDER BY sum(p.cost_usd) DESC NULLS LAST, p.video_id
LIMIT %s OFFSET %s
"""
TEN_MINUTES = f"""{CHOSEN},
p AS (SELECT video_id, sum(cost_usd) FILTER (WHERE part = 'description') AS description,
             sum(cost_usd) FILTER (WHERE part = 'sound') AS sound
      FROM chosen GROUP BY video_id)
SELECT count(*) AS videos,
       sum(p.description) * 600000 / sum(v.duration_ms) AS description,
       sum(p.sound) * 600000 / sum(v.duration_ms) AS sound
FROM p JOIN videos v USING (video_id)
WHERE v.description_status = 'done' AND v.duration_ms IS NOT NULL
  AND (v.captions_status = 'done' OR NOT v.has_audio)
"""


@router.get("/admin/costs")
def list_costs(
    response: Response,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
    since: AwareDatetime | None = None,  # 안 넘기면 처음부터 전부
    latest: bool = False,  # 참이면 영상마다 가장 최근 처리만 골라요
) -> CostPage:
    with connect() as conn:
        *parts, total = conn.execute(BY_PART, [since]).fetchall()
        *video_parts, videos = conn.execute(VIDEO_PARTS, [since, latest]).fetchall()
        ten_minutes = conn.execute(TEN_MINUTES, [since, True]).fetchone()
        rows = conn.execute(
            BY_VIDEO, [since, latest, size + 1, (page - 1) * size]
        ).fetchall()
    response.headers["Cache-Control"] = "no-store"
    return CostPage(
        total=total,
        parts=parts,
        video_count=videos["videos"],
        video_total=videos,
        video_parts=video_parts,
        ten_minutes=ten_minutes,
        items=rows[:size],
        next_page=page + 1 if len(rows) > size else None,
    )


@router.get("/admin/costs/{video_id}")
def read_video_costs(video_id: str, response: Response) -> VideoCalls:
    """영상 하나를 처리하며 AI를 부른 기록 전부. 다시 처리한 것도 있어요."""
    response.headers["Cache-Control"] = "no-store"
    if "\0" in video_id:
        raise ApiError(404, "video_not_found", "없는 영상입니다.")
    with connect() as conn:
        video = conn.execute(
            """SELECT v.*, c.name AS channel FROM videos v
               JOIN channels c ON c.id = v.channel_id WHERE v.video_id = %s""",
            [video_id],
        ).fetchone()
        if video is None:
            raise ApiError(404, "video_not_found", "없는 영상입니다.")
        *parts, total = conn.execute(
            f"""SELECT part, {SUMS}, count(*) FILTER (WHERE NOT ok) AS failed_calls,
                       count(*) FILTER (WHERE created_at > %s) AS calls_after_publish
                FROM ai_calls WHERE video_id = %s
                GROUP BY ROLLUP (part) ORDER BY part""",
            [video["published_at"], video_id],
        ).fetchall()
        # shortcut: 200개를 넘으면 앞의 것만 보여요. 넘는 영상이 생기면 쪽을 나눠요.
        calls = conn.execute(
            """SELECT * FROM ai_calls WHERE video_id = %s
               ORDER BY created_at, id LIMIT 200""",
            [video_id],
        ).fetchall()
    return VideoCalls(**video, **total, parts=parts, items=calls)
