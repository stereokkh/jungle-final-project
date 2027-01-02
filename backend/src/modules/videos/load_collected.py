"""수집한 영상 정보(json)를 DB에 넣어요. 여러 번 돌려도 같은 결과예요.

python -m src.modules.videos.load_collected <s3-videos/raw/youtube 폴더>
접속 정보는 환경 변수 DATABASE_URL에서 읽어요.
넣은 영상은 `processing`이라 아직 목록에 나오지 않아요. 변환이 끝나면 공개해요.
채널마다 이용자도 하나씩 만들어요(channel_users.sql). 그 계정으로는 로그인할 수 없어요.
"""

import json
import sys
from pathlib import Path

import psycopg

from src.db import connect

CATEGORIES = {
    "cooking": "요리",
    "documentary": "다큐",
    "drama": "드라마",
    "education": "교육",
    "entertainment": "연예·일상",
    "game": "게임",
    "music": "음악",
    "news": "뉴스",
    "other": "기타",
    "sports": "스포츠",
    "travel": "여행",
    "vtuber": "버튜버",
    "나레이션": "나레이션",
}
# S3 위치에는 영문만 써요. 나머지는 폴더 이름 그대로예요.
S3_FOLDERS = {"나레이션": "narration"}
LICENSES = {"Creative Commons Attribution license (reuse allowed)": "CC BY"}
LICENSE_URL = "https://support.google.com/youtube/answer/2797468"

UPSERT_CHANNEL = """
INSERT INTO channels (source_id, handle, name)
VALUES (%(source_id)s, %(handle)s, %(name)s)
ON CONFLICT (source_id) DO UPDATE SET handle = EXCLUDED.handle, name = EXCLUDED.name
RETURNING id
"""
# 다시 넣어도 상태, 조회수, 재생 주소처럼 우리가 만든 값은 그대로 둬요.
UPSERT_VIDEO = """
INSERT INTO videos (video_id, origin, title, description, channel_id, category, tags,
                    status, created_at, duration_ms, has_audio, source_url, license,
                    license_url, credit, raw_key, flags)
VALUES (%(video_id)s, 'collected', %(title)s, %(description)s, %(channel_id)s,
        %(category)s, %(tags)s, 'processing', %(created_at)s, %(duration_ms)s, true,
        %(source_url)s, %(license)s, %(license_url)s, %(credit)s, %(raw_key)s,
        %(flags)s)
ON CONFLICT (video_id) DO UPDATE SET
    title = EXCLUDED.title, description = EXCLUDED.description,
    channel_id = EXCLUDED.channel_id, category = EXCLUDED.category,
    tags = EXCLUDED.tags, duration_ms = EXCLUDED.duration_ms,
    license = EXCLUDED.license, license_url = EXCLUDED.license_url,
    credit = EXCLUDED.credit, raw_key = EXCLUDED.raw_key, flags = EXCLUDED.flags
"""


def to_row(item: dict) -> tuple[dict, dict]:
    """json 하나를 (채널, 영상) 값으로 바꿔요.

    이용 조건이나 분류를 모르면 KeyError로 멈춰요."""
    y = item["youtube"]
    license = LICENSES[y["license"]]
    channel = {
        "source_id": y["channel_id"],
        "handle": y.get("uploader_id"),
        "name": y["channel"],
    }
    folder = S3_FOLDERS.get(item["genre"], item["genre"])
    video = {
        "video_id": item["source_id"],
        "title": y["title"],
        "description": y.get("description") or "",
        "category": CATEGORIES[item["genre"]],
        "tags": y.get("tags") or [],
        "created_at": item["collected_at"],
        "duration_ms": round(y["duration"] * 1000),
        "source_url": item["url"],
        "license": license,
        "license_url": LICENSE_URL,
        "credit": f"{y['title']} / {y['channel']} / {license} / {item['url']}",
        "raw_key": f"raw/youtube/{folder}/{item['source_id']}.mp4",
        "flags": item.get("flags", []),
    }
    return channel, video


def load(conn: psycopg.Connection, folder: Path) -> int:
    files = sorted(folder.glob("*/*.json"))
    with conn.transaction():
        for file in files:
            channel, video = to_row(json.loads(file.read_text("utf-8")))
            channel_id = conn.execute(UPSERT_CHANNEL, channel).fetchone()["id"]
            conn.execute(UPSERT_VIDEO, video | {"channel_id": channel_id})
    return len(files)


if __name__ == "__main__":
    with connect() as conn:
        here = Path(__file__).parent
        for name in ("users", "videos", "upload"):
            conn.execute((here.parent / name / "schema.sql").read_text("utf-8"))
        print(load(conn, Path(sys.argv[1])), "개 넣음")
        conn.execute((here / "channel_users.sql").read_text("utf-8"))
