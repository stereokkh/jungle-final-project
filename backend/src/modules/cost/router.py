from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AwareDatetime, BaseModel

from src.db import connect
from src.modules.users.auth import require_admin

router = APIRouter(tags=["cost"], dependencies=[Depends(require_admin)])


class CostSum(BaseModel):
    """금액은 USD예요. 단가를 모르는 호출은 금액에 없고 unknown_calls로 세요."""

    cost_usd: Decimal | None
    calls: int
    unknown_calls: int


class PartCost(CostSum):
    part: str


class VideoCost(CostSum):
    video_id: str | None  # 검색처럼 영상과 상관없는 호출은 null
    title: str | None
    parts: list[PartCost]


class CostPage(BaseModel):
    total: CostSum
    parts: list[PartCost]
    items: list[VideoCost]
    next_page: int | None


SUMS = """sum(cost_usd) AS cost_usd, count(*) AS calls,
          count(*) FILTER (WHERE cost_usd IS NULL) AS unknown_calls"""
RECENT = "created_at >= coalesce(%s, '-infinity'::timestamptz)"
# ROLLUP은 파트별 합계 뒤에 전체 합계(part가 NULL인 줄)를 하나 더해 줘요.
BY_PART = f"""SELECT part, {SUMS} FROM ai_calls WHERE {RECENT}
GROUP BY ROLLUP (part) ORDER BY part"""
BY_VIDEO = f"""
WITH p AS (SELECT video_id, part, {SUMS} FROM ai_calls WHERE {RECENT}
           GROUP BY video_id, part)
SELECT p.video_id, v.title, sum(p.cost_usd) AS cost_usd, sum(p.calls) AS calls,
       sum(p.unknown_calls) AS unknown_calls,
       json_agg(json_build_object('part', p.part, 'cost_usd', p.cost_usd::text,
                                  'calls', p.calls, 'unknown_calls', p.unknown_calls)
                ORDER BY p.part) AS parts
FROM p LEFT JOIN videos v ON v.video_id = p.video_id
GROUP BY p.video_id, v.title
ORDER BY sum(p.cost_usd) DESC NULLS LAST, p.video_id
LIMIT %s OFFSET %s
"""


@router.get("/admin/costs")
def list_costs(
    response: Response,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
    since: AwareDatetime | None = None,  # 안 넘기면 처음부터 전부
) -> CostPage:
    with connect() as conn:
        *parts, total = conn.execute(BY_PART, [since]).fetchall()
        rows = conn.execute(BY_VIDEO, [since, size + 1, (page - 1) * size]).fetchall()
    response.headers["Cache-Control"] = "no-store"
    return CostPage(
        total=total,
        parts=parts,
        items=rows[:size],
        next_page=page + 1 if len(rows) > size else None,
    )
