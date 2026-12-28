import os
from pathlib import Path

import psycopg
import pytest

from src.config import settings
from src.db import connect
from src.modules.jobs import queue
from src.modules.sound import worker

MODULES = Path(__file__).parents[1] / "src/modules"
VIDEOS = """
INSERT INTO channels (name) VALUES ('집밥');
INSERT INTO videos (video_id, origin, title, channel_id, category, status,
                    published_at, duration_ms, has_audio, thumbnail_url, playback_url,
                    raw_key)
VALUES ('a', 'upload', '영상', 1, '뉴스', 'published', now(), 60000, true, 't', 'p',
        'raw/upload/a');
"""
CUE = {"startMs": 0, "endMs": 900, "cueType": "dialogue", "text": "안녕"}
TRACK = {"cues": [CUE]}


@pytest.fixture
def db(monkeypatch):
    # 표를 지우고 다시 만들기 때문에 진짜 DB 주소(DATABASE_URL)는 쓰지 않아요.
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL이 없어요")
    monkeypatch.setattr(settings, "database_url", url)
    save = lambda key, to: to.write_text(key)  # noqa: E731
    monkeypatch.setattr(worker, "download", save)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            """DROP TABLE IF EXISTS caption_tracks, ai_jobs, ai_calls, videos,
               channels CASCADE"""
        )
        for name in ("videos", "jobs", "sound", "cost"):
            conn.execute((MODULES / name / "schema.sql").read_text(encoding="utf-8"))
        conn.execute(VIDEOS)
        with connect() as mine:
            queue.request(mine, "a", "captions")
        yield conn


def state(db):
    return db.execute("SELECT status, attempts, error FROM ai_jobs").fetchone()


def tracks(db):
    return db.execute("SELECT body FROM caption_tracks").fetchall()


def test_makes_and_saves_captions(db):
    seen = []

    def run(path, video_id, category, beat, log, first):
        seen.append((path.name, path.read_text(), video_id, category))
        beat()
        log("m", {"total_input_tokens": 7, "total_output_tokens": 2}, True)
        first(TRACK)
        return {"track": TRACK}

    assert worker.work(run, "w") == "done"
    assert seen == [("a.mp4", "raw/upload/a", "a", "뉴스")]
    assert state(db) == ("done", 1, None)
    assert tracks(db)[0][0]["cues"][0]["text"] == "안녕"
    status = db.execute("SELECT captions_status FROM videos").fetchone()
    assert status == ("done",)
    calls = db.execute("SELECT job_key, input_amount, cost_usd FROM ai_calls")
    assert calls.fetchall() == [("a:captions:1", 7, 0)]
    assert worker.work(run, "w") is None  # 같은 작업을 두 번 하지 않아요


def test_retries_only_when_it_can_help(db):
    error = {"code": "ai_unavailable", "message": "AI가 응답하지 않았습니다."}
    run = lambda *a, **k: {"error": error, "again": True}  # noqa: E731
    assert worker.work(run, "w") == "ai_unavailable"
    assert state(db) == ("queued", 1, None)
    assert worker.work(run, "w") is None  # 1분 기다려요

    db.execute("UPDATE ai_jobs SET updated_at = now() - interval '2 minutes'")
    run = lambda *a, **k: {"error": error, "again": False}  # noqa: E731
    worker.work(run, "w")
    assert state(db) == ("failed", 2, error)
    assert tracks(db) == []


def test_crash_and_bad_track_do_not_stop_the_worker(db):
    def crash(*a, **k):
        raise RuntimeError("비밀 주소")

    assert worker.work(crash, "w") == "failed"
    db.execute("UPDATE ai_jobs SET updated_at = now() - interval '2 minutes'")
    bad = {"cues": [CUE | {"endMs": 0}]}  # 저장할 수 없으면 끝냄도 취소돼요
    assert worker.work(lambda *a, **k: {"track": bad}, "w") == "failed"
    assert state(db)[:2] == ("queued", 2)
    assert tracks(db) == []


def test_result_is_dropped_when_another_worker_took_the_job(db):
    def run(*a, **k):
        db.execute("UPDATE ai_jobs SET worker_id = 'other'")
        return {"track": TRACK}

    assert worker.work(run, "w") == "lost"
    assert tracks(db) == []
    assert state(db)[0] == "processing"
