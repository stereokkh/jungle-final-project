"""처음 처리할 영상 10개를 작업 목록에 넣어요. 여러 번 돌려도 겹치지 않아요.

python -m src.modules.jobs.register
접속 정보는 환경 변수 DATABASE_URL에서 읽어요. 실패한 작업은 다시 줄 세워요.
"""

import psycopg

from src.db import connect
from src.modules.jobs.queue import VERSIONS, request

# 수집한 영상에서 분류마다 하나씩 골랐어요. 모두 3~6분이고 소리가 있어요.
VIDEO_IDS = [
    "DCyEvlGV00o",  # 요리
    "GRFwYdk3S7A",  # 다큐
    "CkQRqKql0aU",  # 드라마
    "0S1xRr-mgnU",  # 교육
    "l3yyP1Y9mHk",  # 연예·일상
    "EqME6St0aJM",  # 게임
    "wFv1TQtDrEQ",  # 음악
    "1WhVv00idC4",  # 뉴스
    "Cf1o1S5Kgo0",  # 스포츠
    "bFE1RcFAiBU",  # 여행
]


def register(conn: psycopg.Connection) -> int:
    """새로 줄 세운 작업의 수. DB에 없는 영상이 있으면 하나도 넣지 않아요."""
    query = "SELECT video_id FROM videos WHERE video_id = ANY(%s)"
    found = {row["video_id"] for row in conn.execute(query, [VIDEO_IDS])}
    if missing := [v for v in VIDEO_IDS if v not in found]:
        raise SystemExit(f"DB에 없는 영상: {', '.join(missing)}")
    jobs = [request(conn, v, type) for v in VIDEO_IDS for type in VERSIONS]
    return sum(job is not None for job in jobs)


if __name__ == "__main__":
    with connect() as conn:
        print(register(conn), "개 넣음")
