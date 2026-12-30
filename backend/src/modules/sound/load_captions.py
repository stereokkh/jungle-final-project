"""만들어 둔 자막 파일을 DB에 넣어요. 손으로 넣을 때만 써요.

python -m src.modules.sound.load_captions <영상 id> <자막.json> [--replace]
접속 정보는 환경 변수 DATABASE_URL에서 읽어요.
같은 방법으로 만든 자막이 이미 있으면 기본값으로는 아무것도 바꾸지 않아요.
--replace를 주면 새 내용으로 바꾸고 version을 올려요.
검수했거나 사람이 고친 자막은 바꾸지 않아요.
"""

import argparse
import json
import sys
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from src.db import connect
from src.modules.jobs.queue import VERSIONS
from src.modules.sound.captions import to_body

METHOD_VERSION = VERSIONS["captions"]


def load(
    conn: psycopg.Connection,
    video_id: str,
    track: dict,
    *,
    replace: bool = False,
) -> str:
    body = Jsonb(to_body(track))
    with conn.transaction():
        # 같은 영상에 두 번 동시에 넣어도 하나씩 하도록 영상 줄을 잠가요.
        query = "SELECT has_audio FROM videos WHERE video_id = %s FOR UPDATE"
        video = conn.execute(query, [video_id]).fetchone()
        if video is None:
            raise SystemExit(f"영상이 없어요: {video_id}")
        if video["has_audio"] is False:
            raise SystemExit("소리가 없는 영상에는 자막을 넣지 않아요")
        query = (
            "SELECT method_version, is_public, "
            "reviewed OR original IS NOT NULL AS touched "
            "FROM caption_tracks WHERE video_id = %s"
        )
        rows = conn.execute(query, [video_id]).fetchall()
        same = next((r for r in rows if r["method_version"] == METHOD_VERSION), None)
        if same is not None:
            if not replace:
                return "이미 있어서 그대로 뒀어요"
            if same["touched"]:
                return "검수했거나 사람이 고친 자막이라 바꾸지 않았어요"
            public = same["is_public"] or not any(r["is_public"] for r in rows)
            conn.execute(
                """UPDATE caption_tracks
                   SET body = %s, version = version + 1, is_public = %s
                   WHERE video_id = %s AND method_version = %s""",
                [body, public, video_id, METHOD_VERSION],
            )
            if public:
                conn.execute(
                    "UPDATE videos SET captions_status = 'done' WHERE video_id = %s",
                    [video_id],
                )
                return "바꿨어요"
            return "바꿨어요. 검수하기 전이라 공개하지 않았어요"
        # 이미 공개한 자막은 바꾸지 않아요. 새 방법의 자막은 검수한 뒤에 바꿔요.
        conn.execute(
            """INSERT INTO caption_tracks (video_id, method_version, is_public, body)
               VALUES (%s, %s, %s, %s)""",
            [video_id, METHOD_VERSION, not rows, body],
        )
        query = "UPDATE videos SET captions_status = 'done' WHERE video_id = %s"
        conn.execute(query, [video_id])
    return "넣었어요" if not rows else "넣었어요. 검수하기 전이라 공개하지 않았어요"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="자막 JSON 파일을 DB에 넣어요.")
    parser.add_argument("video_id")
    parser.add_argument("track_path", type=Path)
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args(argv)
    track = json.loads(args.track_path.read_text("utf-8"))
    with connect() as conn:
        print(load(conn, args.video_id, track, replace=args.replace))


if __name__ == "__main__":
    main(sys.argv[1:])
