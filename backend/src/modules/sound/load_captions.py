"""만들어 둔 자막 파일을 DB에 넣어요. 작업 목록(I4)이 생기기 전까지 손으로 써요.

python -m src.modules.sound.load_captions <영상 id> <자막.json>
접속 정보는 환경 변수 DATABASE_URL에서 읽어요.
같은 방법으로 만든 자막이 이미 있으면 아무것도 바꾸지 않아요.
"""

import json
import sys
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from src.db import connect
from src.modules.sound.captions import to_body

METHOD_VERSION = 1  # 모델이나 AI에게 주는 지시문을 바꾸면 올려요


def load(conn: psycopg.Connection, video_id: str, track: dict) -> str:
    body = Jsonb(to_body(track))
    with conn.transaction():
        # 같은 영상에 두 번 동시에 넣어도 하나씩 하도록 영상 줄을 잠가요.
        query = "SELECT has_audio FROM videos WHERE video_id = %s FOR UPDATE"
        video = conn.execute(query, [video_id]).fetchone()
        if video is None:
            raise SystemExit(f"영상이 없어요: {video_id}")
        if video["has_audio"] is False:
            raise SystemExit("소리가 없는 영상에는 자막을 넣지 않아요")
        query = "SELECT method_version FROM caption_tracks WHERE video_id = %s"
        made = [r["method_version"] for r in conn.execute(query, [video_id])]
        if METHOD_VERSION in made:
            return "이미 있어서 그대로 뒀어요"
        # 이미 공개한 자막은 바꾸지 않아요. 새 방법의 자막은 검수한 뒤에 바꿔요.
        conn.execute(
            """INSERT INTO caption_tracks (video_id, method_version, is_public, body)
               VALUES (%s, %s, %s, %s)""",
            [video_id, METHOD_VERSION, not made, body],
        )
        query = "UPDATE videos SET captions_status = 'done' WHERE video_id = %s"
        conn.execute(query, [video_id])
    return "넣었어요" if not made else "넣었어요. 검수하기 전이라 공개하지 않았어요"


if __name__ == "__main__":
    with connect() as conn:
        print(load(conn, sys.argv[1], json.loads(Path(sys.argv[2]).read_text("utf-8"))))
