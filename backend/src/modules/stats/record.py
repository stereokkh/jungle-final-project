import asyncio
import logging
import threading
import time
from bisect import bisect_left
from collections import Counter
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI, Request

from src.config import settings
from src.db import connect

logger = logging.getLogger("uvicorn.error")

# 걸린 시간을 이 구간으로 묶어요(ms). 137ms는 150에 들어가요.
STEPS = [10, 20, 30, 50, 70, 100, 150, 200, 300, 500, 700]
STEPS += [1000, 1500, 2000, 3000, 5000, 10000, 30000, 60000]
WINDOW = 300  # 초
MAX_KEYS = 5000  # DB가 오래 멈춰도 메모리가 계속 늘지 않게 해요
SAVE = """
INSERT INTO api_stats (at, route, status, ms, calls) VALUES (%s, %s, %s, %s, %s)
ON CONFLICT (at, route, status, ms)
DO UPDATE SET calls = api_stats.calls + EXCLUDED.calls
"""
CLEAN = "DELETE FROM {} WHERE at < now() - interval '90 days'"

counts: Counter = Counter()
lock = threading.Lock()


def add(route: str, status: int, seconds: float) -> None:
    ms = STEPS[min(bisect_left(STEPS, seconds * 1000), len(STEPS) - 1)]
    key = (int(time.time() // WINDOW * WINDOW), route, status, ms)
    with lock:
        if key in counts or len(counts) < MAX_KEYS:
            counts[key] += 1


def flush() -> None:
    """모아 둔 횟수를 DB에 더해요. 실패하면 다음 번에 다시 저장해요."""
    with lock:
        saved = dict(counts)
        counts.clear()
    if not saved:
        return
    rows = [
        (datetime.fromtimestamp(at, UTC), *rest, n) for (at, *rest), n in saved.items()
    ]
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.executemany(SAVE, rows)
    except Exception as error:
        with lock:
            counts.update(saved)
        logger.warning("API 호출 기록을 저장하지 못했어요: %s", type(error).__name__)


async def count_calls(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        # 없는 주소는 한 이름으로 묶어요.
        # 그대로 적으면 아무 주소나 부를 때마다 줄이 늘어요.
        path = getattr(request.scope.get("route"), "path", None)
        # 관리자 화면과 상태 확인은 이용자가 부른 것이 아니라서 세지 않아요.
        hidden = request.url.path.startswith(("/api/v1/admin/", "/api/v1/health"))
        if not hidden and request.method != "OPTIONS":
            # 앞의 /api/v1은 모든 주소가 같아서 빼요.
            short = path and path.removeprefix("/api/v1")
            route = f"{request.method} {short}" if short else "없는 주소"
            add(route, status, time.perf_counter() - start)


@asynccontextmanager
async def saving(app: FastAPI):
    """서버가 켜져 있는 동안 10초마다 저장해요. 갑자기 꺼지면 마지막 10초는 사라져요."""

    async def loop():
        while True:
            await asyncio.sleep(10)
            await asyncio.to_thread(flush)

    def clean():
        try:
            with connect() as conn:
                for table in ("api_stats", "server_stats"):
                    conn.execute(CLEAN.format(table))
        except Exception as error:
            name = type(error).__name__
            logger.warning("오래된 호출 기록을 지우지 못했어요: %s", name)

    if not settings.database_url:
        yield
        return
    await asyncio.to_thread(clean)
    task = asyncio.create_task(loop())
    yield
    task.cancel()
    await asyncio.to_thread(flush)
