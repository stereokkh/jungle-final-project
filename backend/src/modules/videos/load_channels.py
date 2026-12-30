"""수집한 채널의 유튜브 프로필(json)을 DB에 넣어요. 여러 번 돌려도 같은 결과예요.

python -m src.modules.videos.load_channels <s3-videos/metadata/youtube/channels_*.json>
json은 유튜브 공식 API(channels.list)의 답이에요. 약관에 따라 30일 안에 새로 받아요.
"""

import json
import re
import sys
from pathlib import Path

import psycopg

from src.db import connect

# 소개에 적힌 연락처, 주소, 계좌, 링크는 옮기지 않아요. 그런 줄은 통째로 빼요.
CONTACT = re.compile(
    r"@|://|www\.|\.(com|net|kr|me)\b|mail|메일|kakao|오픈톡|주소|택배|선물|오시는|계좌|뱅크|은행|농협|카톡|카카오톡|전화|연락|문의"
    r"|\d[\d\s().-]{5,}\d",
    re.IGNORECASE,
)

UPDATE = """
UPDATE channels SET picture_url = %(picture_url)s, about = %(about)s,
                    youtube_subscribers = %(youtube_subscribers)s
WHERE source_id = %(source_id)s
"""


def to_row(item: dict) -> dict:
    lines = item["about"].replace("\0", "").splitlines()
    about = "\n".join(line for line in lines if not CONTACT.search(line)).strip()
    return {
        "source_id": item["id"],
        "picture_url": item["picture"],
        "about": about or None,
        # 채널 주인이 숨긴 수는 보여 주지 않아요
        "youtube_subscribers": None if item["hidden"] else int(item["subscribers"]),
    }


def load(conn: psycopg.Connection, items: list[dict]) -> int:
    with conn.transaction():
        rows = [to_row(item) for item in items]
        return sum(conn.execute(UPDATE, row).rowcount for row in rows)


if __name__ == "__main__":
    with connect() as conn:
        items = json.loads(Path(sys.argv[1]).read_text("utf-8"))
        print(load(conn, items), "개 채널에 넣음")
