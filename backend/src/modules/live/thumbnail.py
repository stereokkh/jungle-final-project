"""방송 중인 화면을 5분마다 한 장 찍어서 목록의 대표 화면으로 써요."""

import logging
import threading
import time

from src.config import settings
from src.db import connect
from src.modules.live.replay import look, piece_names
from src.modules.upload.convert import aws

logger = logging.getLogger("uvicorn.error")
EVERY = 300

# 방송마다 (찍은 시각, 주소).
# shortcut: 이 서버의 메모리에만 있어서, API 서버가 둘이 되면 DB로 옮겨요.
# 서버가 다시 켜지면 비지만 바로 새로 찍어요.
shots: dict[str, tuple[float, str]] = {}


def url_of(live_id: str) -> str | None:
    shot = shots.get(live_id)
    return shot and shot[1]


def shoot(live_id: str, now: float) -> None:
    folder = f"hls/live/{live_id}"  # 7일 뒤 저절로 지워져요
    bucket, s3 = settings.media_bucket, aws("s3")

    def get(name: str) -> bytes:
        return s3.get_object(Bucket=bucket, Key=f"{folder}/{name}")["Body"].read()

    # 재생목록의 마지막 조각이라, 시청자가 보는 것보다 앞선 장면은 나가지 않아요.
    picture, _ = look(get(piece_names(get("index.m3u8").decode())[-1]))
    # 찍을 때마다 이름이 달라서, CloudFront나 브라우저에 남은 옛 사진이 나오지 않아요.
    key = f"{folder}/thumb-{int(now)}.jpg"
    s3.put_object(Bucket=bucket, Key=key, Body=picture, ContentType="image/jpeg")
    shots[live_id] = now, f"{settings.media_url}/{key}"


def check(now: float) -> None:
    """한 방송의 오류가 다른 방송을 막지 않아요. 못 찍으면 옛 사진을 두고 다시 해요."""
    with connect() as conn:
        rows = conn.execute(
            """SELECT live_id FROM lives WHERE ended_at IS NULL AND shown_at IS NOT NULL
               AND last_seen_at > now() - interval '2 minutes'"""
        ).fetchall()
    running = {row["live_id"] for row in rows}
    for live_id in shots.keys() - running:
        del shots[live_id]
    for live_id in running:
        if live_id in shots and now - shots[live_id][0] < EVERY:
            continue
        try:
            shoot(live_id, now)
        except Exception:
            logger.exception("대표 화면을 찍지 못했어요: %s", live_id)


def keep_checking() -> None:
    while True:
        try:
            check(time.time())
        except Exception:
            logger.exception("대표 화면을 찍을 방송을 읽지 못했어요")
        time.sleep(30)


def run_in_background() -> None:
    threading.Thread(target=keep_checking, daemon=True).start()
