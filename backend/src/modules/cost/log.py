import logging
from decimal import Decimal
from typing import Literal

from src.db import connect
from src.modules.cost.prices import cost_of

logger = logging.getLogger("uvicorn.error")

INSERT = """
INSERT INTO ai_calls (part, provider, model, video_id, job_key, unit, input_amount,
                      cached_input_amount, output_amount, cost_usd, ok)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


def log_ai_call(
    *,
    part: Literal["description", "sound", "voice", "search"],
    provider: str,
    model: str,
    unit: Literal["token", "char", "audio_ms"],
    input_amount: int | None = None,
    cached_input_amount: int | None = 0,
    output_amount: int | None = None,
    video_id: str | None = None,
    job_key: str | None = None,
    ok: bool = True,
    cost_usd: Decimal | float | None = None,
) -> None:
    """AI를 한 번 부를 때마다 한 줄을 남겨요. 규칙은 docs/interfaces/ai-cost-log.md.

    기록에 실패해도 오류를 내지 않고 서버 로그에만 남겨요.
    async 함수에서는 await asyncio.to_thread(log_ai_call, ...)로 불러요.
    """
    try:
        # 캐시를 안 쓰면 None을 주는 AI 도구가 많고, 초 × 1000은 소수가 돼요.
        cached_input_amount = round(cached_input_amount or 0)
        if input_amount is not None:
            input_amount = round(input_amount)
        if output_amount is not None:
            output_amount = round(output_amount)
        if cost_usd is None:
            cost_usd = cost_of(
                provider, model, unit, input_amount, cached_input_amount, output_amount
            )
        with connect() as conn:
            conn.execute(
                INSERT,
                (
                    part,
                    provider,
                    model,
                    video_id,
                    job_key,
                    unit,
                    input_amount,
                    cached_input_amount,
                    output_amount,
                    cost_usd,
                    ok,
                ),
            )
    except Exception:
        logger.exception("AI 비용을 기록하지 못했어요: %s %s/%s", part, provider, model)
