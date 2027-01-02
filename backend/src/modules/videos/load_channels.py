"""수집한 채널의 유튜브 프로필(json)을 DB에 넣어요. 여러 번 돌려도 같은 결과예요.

python -m src.modules.videos.load_channels <channels_*.json> <받은 날. 예) 2026-12-29>
json은 유튜브 공식 API(channels.list)의 답이에요. 약관에 따라 30일 안에 새로 받아요.
json에 없는 채널은 유튜브에서 사라진 것으로 보고 프로필을 비워요.
그래서 json에 모든 채널을 담아야 해요.
"""

import json
import re
import sys
from datetime import date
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
                    youtube_subscribers = %(youtube_subscribers)s,
                    youtube_fetched_on = %(fetched_on)s
WHERE source_id = %(source_id)s
"""
CLEAR = """
UPDATE channels SET picture_url = NULL, about = NULL, youtube_subscribers = NULL,
                    youtube_fetched_on = NULL
WHERE source_id <> ALL(%s)
  AND num_nonnulls(picture_url, about, youtube_subscribers, youtube_fetched_on) > 0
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


def load(
    conn: psycopg.Connection, items: list[dict], fetched_on: date
) -> tuple[int, int]:
    """(넣은 채널 수, 비운 채널 수)"""
    if not items:
        raise ValueError("채널이 하나도 없는 파일이에요")  # 모든 프로필이 지워져요
    rows = [to_row(item) | {"fetched_on": fetched_on} for item in items]
    with conn.transaction():
        loaded = sum(conn.execute(UPDATE, row).rowcount for row in rows)
        ids = [row["source_id"] for row in rows]
        return loaded, conn.execute(CLEAR, [ids]).rowcount


if __name__ == "__main__":
    with connect() as conn:
        items = json.loads(Path(sys.argv[1]).read_text("utf-8"))
        loaded, cleared = load(conn, items, date.fromisoformat(sys.argv[2]))
        print(f"{loaded}개 채널에 넣고 {cleared}개 채널은 비움")
