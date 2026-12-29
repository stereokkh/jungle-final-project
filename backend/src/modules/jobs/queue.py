"""AI 처리 작업 목록. 규칙은 docs/interfaces/ai-job.md(I4)를 따라요.

처리하는 서버는 이렇게 써요. worker_id는 서버를 켤 때마다 새로 만들어요(uuid4).

    with connect() as conn:
        job = claim(conn, "captions", worker_id)
    # 처리하는 동안 30초마다 heartbeat()를 불러요. False면 작업을 빼앗긴 것이라 멈춰요.
    with connect() as conn:
        if finish(conn, job["job_key"], worker_id):
            ...  # 같은 conn으로 결과를 저장해요. 저장에 실패하면 done도 취소돼요
    # 처리에 실패하면 finish() 대신 fail()을 불러요.
"""

from typing import Literal

import psycopg
from psycopg.types.json import Jsonb

JobType = Literal["description", "captions"]
# 만드는 방법의 버전. 모델이나 지시문을 바꾸면 올려요.
VERSIONS: dict[JobType, int] = {"description": 1, "captions": 1}

# 소리가 있는지 모르거나 없으면 자막 작업을 만들지 않아요.
REQUEST = """
INSERT INTO ai_jobs (video_id, type, version)
SELECT video_id, %(type)s, %(version)s FROM videos
WHERE video_id = %(video_id)s AND (%(type)s <> 'captions' OR has_audio)
ON CONFLICT (job_key) DO UPDATE
SET status = 'queued', attempts = 0, error = NULL, updated_at = now()
WHERE ai_jobs.status = 'failed'
RETURNING *
"""
# 실패했거나 서버가 꺼진 작업. 세 번을 다 썼거나 다시 해도 안 될 오류면 failed예요.
RELEASE = """
UPDATE ai_jobs
SET status = CASE WHEN %(retry)s AND attempts < 3 THEN 'queued' ELSE 'failed' END,
    error = CASE WHEN %(retry)s AND attempts < 3 THEN NULL ELSE %(error)s END,
    worker_id = NULL, heartbeat_at = NULL, updated_at = now()
"""
MINE = "WHERE job_key = %(job_key)s AND worker_id = %(worker_id)s"
LOST = """
WHERE job_key IN (
    SELECT job_key FROM ai_jobs
    WHERE status = 'processing' AND heartbeat_at < now() - interval '2 minutes'
    FOR UPDATE SKIP LOCKED)
"""
# 한 번이라도 시도한 작업은 1분 기다렸다가 다시 해요.
CLAIM = """
UPDATE ai_jobs
SET status = 'processing', attempts = attempts + 1, worker_id = %(worker_id)s,
    heartbeat_at = now(), updated_at = now()
WHERE job_key = (
    SELECT job_key FROM ai_jobs
    WHERE status = 'queued' AND type = %(type)s
      AND (%(origin)s::text IS NULL OR video_id IN
           (SELECT video_id FROM videos WHERE origin = %(origin)s))
      AND (attempts = 0 OR updated_at <= now() - interval '1 minute')
    ORDER BY updated_at, job_key
    LIMIT 1 FOR UPDATE SKIP LOCKED)
RETURNING *
"""
PUT_BACK = f"""
UPDATE ai_jobs
SET status = 'queued', attempts = attempts - 1, worker_id = NULL, heartbeat_at = NULL,
    updated_at = now()
{MINE} RETURNING *
"""
FINISH = f"""
UPDATE ai_jobs
SET status = 'done', worker_id = NULL, heartbeat_at = NULL, updated_at = now()
{MINE} RETURNING *
"""


def _change(conn: psycopg.Connection, query: str, values: dict) -> dict | None:
    """작업의 상태를 바꾸고, 영상의 tracks(I1)에도 같은 상태를 적어요."""
    rows = conn.execute(query, values).fetchall()
    for row in rows:
        column = f"{row['type']}_status"
        # 이미 공개한 결과가 있으면 새 버전을 만드는 동안에도 done으로 둬요.
        conn.execute(
            f"""UPDATE videos SET {column} = %s
                WHERE video_id = %s AND {column} IS DISTINCT FROM 'done'""",
            (row["status"], row["video_id"]),
        )
    return rows[0] if rows else None


def request(conn: psycopg.Connection, video_id: str, type: JobType) -> dict | None:
    """작업을 새로 넣거나, 실패한 작업을 다시 줄 세워요.

    이미 있거나 만들 수 없는 작업이면 아무것도 바꾸지 않고 None이에요."""
    values = {"video_id": video_id, "type": type, "version": VERSIONS[type]}
    return _change(conn, REQUEST, values)


def claim(
    conn: psycopg.Connection,
    type: JobType,
    worker_id: str,
    origin: Literal["upload", "collected"] | None = None,
) -> dict | None:
    """가장 오래 기다린 작업을 하나 맡아요. 할 일이 없으면 None이에요.

    origin을 넘기면 그 영상(올린 것 또는 수집한 것)의 작업만 맡아요."""
    error = {"code": "worker_lost", "message": "처리하던 서버가 멈췄습니다."}
    _change(
        conn, f"{RELEASE} {LOST} RETURNING *", {"retry": True, "error": Jsonb(error)}
    )
    values = {"type": type, "worker_id": worker_id, "origin": origin}
    return _change(conn, CLAIM, values)


def heartbeat(conn: psycopg.Connection, job_key: str, worker_id: str) -> bool:
    values = {"job_key": job_key, "worker_id": worker_id}
    query = f"UPDATE ai_jobs SET heartbeat_at = now() {MINE}"
    return conn.execute(query, values).rowcount == 1


def finish(conn: psycopg.Connection, job_key: str, worker_id: str) -> bool:
    """False면 다른 서버가 맡은 작업이라 결과를 버려야 해요."""
    values = {"job_key": job_key, "worker_id": worker_id}
    return _change(conn, FINISH, values) is not None


def put_back(conn: psycopg.Connection, job_key: str, worker_id: str) -> bool:
    """AI의 하루 한도가 차서 못 한 작업을 줄에 돌려놓아요. 시도한 것으로 세지 않아요."""
    values = {"job_key": job_key, "worker_id": worker_id}
    return _change(conn, PUT_BACK, values) is not None


def fail(
    conn: psycopg.Connection,
    job_key: str,
    worker_id: str,
    code: str,
    message: str,
    retry: bool = True,
) -> bool:
    """깨진 영상처럼 다시 해도 안 될 오류는 retry=False로 불러요.

    code와 message는 API로 나가요. 키, 주소, SQL을 넣지 않아요."""
    error = Jsonb({"code": code, "message": message})
    values = {
        "job_key": job_key,
        "worker_id": worker_id,
        "retry": retry,
        "error": error,
    }
    return _change(conn, f"{RELEASE} {MINE} RETURNING *", values) is not None
