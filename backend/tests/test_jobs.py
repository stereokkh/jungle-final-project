import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
import pytest

from src.config import settings
from src.db import connect
from src.modules.jobs import queue, register

MODULES = Path(__file__).parents[1] / "src/modules"
ADD = """
INSERT INTO videos (video_id, origin, title, channel_id, category, status, has_audio)
VALUES (%s, 'upload', '영상', 1, '요리', 'processing', %s)
"""
KEY = "a:captions:1"


@pytest.fixture
def db(monkeypatch):
    # 표를 지우고 다시 만들기 때문에 진짜 DB 주소(DATABASE_URL)는 쓰지 않아요.
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL이 없어요")
    monkeypatch.setattr(settings, "database_url", url)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS ai_jobs, videos, channels CASCADE")
        # 배포할 때 두 번 실행돼도 괜찮아야 해요.
        for name in ("videos", "jobs", "jobs"):
            conn.execute((MODULES / name / "schema.sql").read_text(encoding="utf-8"))
        conn.execute("INSERT INTO channels (name) VALUES ('집밥')")
        for row in (("a", True), ("b", True), ("silent", False), ("unknown", None)):
            conn.execute(ADD, row)
        yield conn


def call(function, *args, **kwargs):
    """서버처럼 부를 때마다 새로 연결해요."""
    with connect() as conn:
        return function(conn, *args, **kwargs)


def state(db, key=KEY):
    query = "SELECT status, attempts, error->>'code' FROM ai_jobs WHERE job_key = %s"
    return db.execute(query, [key]).fetchone()


def track(db, video_id="a"):
    query = "SELECT captions_status FROM videos WHERE video_id = %s"
    return db.execute(query, [video_id]).fetchone()[0]


def pass_time(db, column, interval):
    db.execute(f"UPDATE ai_jobs SET {column} = {column} - %s::interval", [interval])


def test_same_request_makes_one_job(db):
    with ThreadPoolExecutor(10) as pool:
        jobs = list(pool.map(lambda _: call(queue.request, "a", "captions"), range(10)))
    assert [job["job_key"] for job in jobs if job] == [KEY]
    assert state(db) == ("queued", 0, None)
    assert track(db) == "queued"


def test_no_captions_job_without_sound(db):
    for video_id in ("silent", "unknown", "없는 영상"):
        assert call(queue.request, video_id, "captions") is None
    assert track(db, "silent") is None
    assert call(queue.request, "silent", "description")["status"] == "queued"


def test_claim_oldest_and_never_twice(db):
    call(queue.request, "b", "captions")
    call(queue.request, "a", "captions")
    call(queue.request, "a", "description")
    assert call(queue.claim, "captions", "w0")["video_id"] == "b"
    with ThreadPoolExecutor(5) as pool:
        jobs = list(
            pool.map(lambda n: call(queue.claim, "captions", f"w{n}"), range(5))
        )
    assert [job["job_key"] for job in jobs if job] == [KEY]
    assert state(db) == ("processing", 1, None)
    assert track(db) == "processing"


def test_other_worker_waits_only_for_other_jobs(db):
    call(queue.request, "a", "captions")
    call(queue.request, "b", "captions")
    with connect() as first, connect() as second:  # 앞 서버가 아직 저장하기 전이에요
        assert queue.claim(first, "captions", "w1")["video_id"] == "a"
        assert queue.claim(second, "captions", "w2")["video_id"] == "b"


def test_result_and_done_are_saved_together(db):
    call(queue.request, "a", "captions")
    call(queue.claim, "captions", "w1")
    with pytest.raises(ZeroDivisionError), connect() as conn:
        assert queue.finish(conn, KEY, "w1")
        1 / 0  # 결과를 저장하다가 실패
    assert (state(db)[0], track(db)) == ("processing", "processing")
    assert call(queue.finish, KEY, "w1")
    assert (state(db)[0], track(db)) == ("done", "done")
    assert call(queue.request, "a", "captions") is None
    assert call(queue.claim, "captions", "w1") is None


def test_retry_after_a_minute_and_fail_at_third(db):
    call(queue.request, "a", "captions")
    for attempt in (1, 2, 3):
        assert call(queue.claim, "captions", "w1")["attempts"] == attempt
        assert call(
            queue.fail, KEY, "w1", "ai_unavailable", "AI가 응답하지 않았습니다."
        )
        assert call(queue.claim, "captions", "w1") is None  # 1분이 안 지났어요
        pass_time(db, "updated_at", "61 seconds")
    assert state(db) == ("failed", 3, "ai_unavailable")
    assert track(db) == "failed"
    # 사람이 다시 요청하면 처음부터 다시 해요.
    assert call(queue.request, "a", "captions")["attempts"] == 0
    assert state(db) == ("queued", 0, None)
    assert track(db) == "queued"


def test_error_that_cannot_be_retried(db):
    call(queue.request, "a", "captions")
    call(queue.claim, "captions", "w1")
    call(queue.fail, KEY, "w1", "video_broken", "영상을 읽지 못했습니다.", retry=False)
    assert state(db) == ("failed", 1, "video_broken")


def test_dead_worker_loses_the_job(db):
    call(queue.request, "a", "captions")
    call(queue.claim, "captions", "w1")
    pass_time(db, "heartbeat_at", "119 seconds")
    assert call(queue.claim, "captions", "w2") is None
    assert call(queue.heartbeat, KEY, "w1")
    pass_time(db, "heartbeat_at", "121 seconds")
    assert call(queue.claim, "captions", "w2") is None  # 줄로 돌아가 1분 기다려요
    assert state(db) == ("queued", 1, None)
    pass_time(db, "updated_at", "61 seconds")
    assert call(queue.claim, "captions", "w2")["attempts"] == 2
    # 늦게 돌아온 서버는 아무것도 바꾸지 못해요.
    assert not call(queue.heartbeat, KEY, "w1")
    assert not call(queue.finish, KEY, "w1")
    assert not call(queue.fail, KEY, "w1", "x", "x")
    assert state(db) == ("processing", 2, None)


def test_dead_worker_at_third_attempt(db):
    call(queue.request, "a", "captions")
    call(queue.claim, "captions", "w1")
    db.execute("UPDATE ai_jobs SET attempts = 3")
    pass_time(db, "heartbeat_at", "121 seconds")
    assert call(queue.claim, "captions", "w2") is None
    assert state(db) == ("failed", 3, "worker_lost")


def test_new_version_keeps_the_published_track(db, monkeypatch):
    call(queue.request, "a", "captions")
    call(queue.claim, "captions", "w1")
    call(queue.finish, KEY, "w1")
    monkeypatch.setitem(queue.VERSIONS, "captions", 2)
    assert call(queue.request, "a", "captions")["job_key"] == "a:captions:2"
    assert track(db) == "done"


def test_register_ten_videos_once(db):
    assert len(set(register.VIDEO_IDS)) == 10
    for video_id in register.VIDEO_IDS[1:]:
        db.execute(ADD, (video_id, True))
    with pytest.raises(SystemExit, match=register.VIDEO_IDS[0]):
        call(register.register)
    assert db.execute("SELECT count(*) FROM ai_jobs").fetchone() == (0,)
    db.execute(ADD, (register.VIDEO_IDS[0], False))  # 소리가 없으면 해설만 넣어요
    assert call(register.register) == 19
    assert call(register.register) == 0
    assert db.execute("SELECT count(*) FROM ai_jobs").fetchone() == (19,)
