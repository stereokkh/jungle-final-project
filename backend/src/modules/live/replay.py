"""끝난 방송을 다시보기 영상으로 옮겨요. 다시 변환하지 않고 조각을 그대로 복사해요.

방송 조각(hls/live/)은 7일 뒤 지워져요.
그래서 남길 것은 올린 영상과 같은 자리(hls/v_...)로 옮겨요.
"""

import io
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction

import av

from src.config import settings
from src.db import connect
from src.modules.jobs.queue import request
from src.modules.sound.sources import REPLAYS
from src.modules.upload.convert import aws

logger = logging.getLogger("uvicorn.error")


def piece_names(text: str) -> list[str]:
    """재생목록의 조각 이름. 올리지 못한 조각(GAP)은 파일이 없어서 빼요."""
    names = re.findall(r"(#EXT-X-GAP\n)?#EXTINF:[\d.]+,\n(\S+)", text)
    return [name for gap, name in names if not gap]


def read_playlist(text: str) -> tuple[list[str], int]:
    """(조각 이름, 길이 ms)."""
    if "#EXT-X-ENDLIST" not in text:
        raise ValueError("아직 끝나지 않은 방송이에요")
    seconds = sum(float(s) for s in re.findall(r"#EXTINF:([\d.]+)", text))
    return piece_names(text), round(seconds * 1000)


def look(piece: bytes) -> tuple[bytes, bool]:
    """조각의 첫 화면으로 만든 썸네일(가로 640 JPEG)과, 소리가 있는지."""
    with av.open(io.BytesIO(piece)) as file:
        frame = next(file.decode(video=0))
        height = max(2, frame.height * 640 // frame.width // 2 * 2)
        frame = frame.reformat(640, height, "yuvj420p")
        jpeg = av.CodecContext.create("mjpeg", "w")
        jpeg.width, jpeg.height, jpeg.pix_fmt = 640, height, "yuvj420p"
        jpeg.time_base = Fraction(1, 30)
        packets = jpeg.encode(frame) + jpeg.encode(None)
        return b"".join(bytes(p) for p in packets), bool(file.streams.audio)


def save(live: dict) -> None:
    # 번호가 정해져 있어서, 중간에 멈췄다가 다시 해도 영상은 하나예요.
    video_id = "v" + live["live_id"].removeprefix("l")
    old, new = f"hls/live/{live['live_id']}", f"hls/{video_id}"
    bucket, s3 = settings.media_bucket, aws("s3")

    def get(name: str) -> bytes:
        return s3.get_object(Bucket=bucket, Key=f"{old}/{name}")["Body"].read()

    def copy(name: str) -> None:
        source = {"Bucket": bucket, "Key": f"{old}/{name}"}
        s3.copy_object(Bucket=bucket, Key=f"{new}/{name}", CopySource=source)

    names, duration_ms = read_playlist(get("index.m3u8").decode())
    # 첫 화면은 준비 화면일 때가 많아서, 올린 영상처럼 30% 지점의 화면을 써요.
    thumbnail, has_audio = look(get(names[len(names) * 3 // 10]))
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(copy, [*names, "index.m3u8"]))
    s3.put_object(
        Bucket=bucket, Key=f"{new}/thumb.jpg", Body=thumbnail, ContentType="image/jpeg"
    )
    url = f"{settings.media_url}/{new}"
    with connect() as conn:
        conn.execute(
            """INSERT INTO videos (video_id, origin, title, description, channel_id,
                                   category, status, published_at, duration_ms,
                                   has_audio, thumbnail_url, playback_url)
               VALUES (%s, 'upload', %s, %s, %s, %s, 'published', now(), %s, %s, %s, %s)
               ON CONFLICT (video_id) DO NOTHING""",
            [video_id, live["title"], live["description"], live["channel_id"],
             live["category"], duration_ms, has_audio, f"{url}/thumb.jpg",
             f"{url}/index.m3u8"],
        )  # fmt: skip
        conn.execute(
            "UPDATE lives SET replay_pending = false WHERE live_id = %s",
            [live["live_id"]],
        )
        if REPLAYS and has_audio:  # 올린 영상처럼 자막을 줄 세워요
            request(conn, video_id, "captions")
    logger.info("다시보기 %s: 조각 %d개", video_id, len(names))


def check() -> None:
    """한 방송의 오류가 다른 방송을 막지 않아요. 하루 동안 안 되면 그만해요."""
    with connect() as conn:
        lives = conn.execute(
            """SELECT * FROM lives WHERE replay_pending
               AND ended_at > now() - interval '1 day' ORDER BY ended_at"""
        ).fetchall()
    for live in lives:
        try:
            save(live)
        except Exception:
            logger.exception("다시보기를 만들지 못했어요: %s", live["live_id"])


def keep_checking() -> None:
    while True:
        try:
            check()
        except Exception:
            logger.exception("다시보기로 만들 방송을 읽지 못했어요")
        time.sleep(30)


def run_in_background() -> None:
    threading.Thread(target=keep_checking, daemon=True).start()
