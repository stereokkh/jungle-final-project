import os
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from fastapi.testclient import TestClient

from src import limits
from src.config import settings
from src.db import connect
from src.main import app
from src.modules.jobs import queue
from src.modules.sound import router, worker
from src.modules.sound.sources import allowed

MODULES = Path(__file__).parents[1] / "src/modules"
VIDEOS = """
INSERT INTO channels (name) VALUES ('집밥');
INSERT INTO videos (video_id, origin, title, channel_id, category, status,
                    published_at, duration_ms, has_audio, thumbnail_url, playback_url,
                    raw_key, source_url, license, credit)
VALUES ('a', 'collected', '영상', 1, '뉴스', 'published', now(), 60000, true, 't',
        'p', 'raw/youtube/a', 'https://example.com/a', 'CC BY', '집밥');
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
            """DROP TABLE IF EXISTS caption_tracks, ai_jobs, ai_calls, videos, lives,
               live_chats, live_settings, users, channels CASCADE"""
        )
        for name in ("users", "videos", "live", "jobs", "sound", "cost"):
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

    def run(path, video_id, category, beat, log, first, better):
        seen.append((path.name, path.read_text(), video_id, category))
        beat()
        log("m", {"total_input_tokens": 7, "total_output_tokens": 2}, True)
        first(TRACK)
        return {"track": TRACK}

    assert worker.work(run, "w") == "done"
    assert seen == [("a.mp4", "raw/youtube/a", "a", "뉴스")]
    assert state(db) == ("done", 1, None)
    assert tracks(db)[0][0]["cues"][0]["text"] == "안녕"
    status = db.execute("SELECT captions_status FROM videos").fetchone()
    assert status == ("done",)
    calls = db.execute("SELECT job_key, input_amount, cost_usd FROM ai_calls")
    assert calls.fetchall() == [("a:captions:1", 7, 0)]
    assert worker.work(run, "w") is None  # 같은 작업을 두 번 하지 않아요


def read_captions():
    return TestClient(app).get("/api/v1/videos/a/captions").json()


BETTER = {"cues": [CUE | {"text": "다듬은 안녕"}]}


def test_shows_the_first_captions_while_polishing(db):
    def run(*a, first, **k):
        first(TRACK)
        got = read_captions()
        assert (got["cues"][0]["text"], got["polishing"]) == ("안녕", True)
        assert state(db)[0] == "processing"  # 볼 수 있어도 작업은 안 끝났어요
        assert ask() == (200, {"status": "done"})
        return {"track": BETTER}

    assert worker.work(run, "w") == "done"
    got = read_captions()
    assert (got["cues"][0]["text"], got["polishing"]) == ("다듬은 안녕", False)
    assert got["version"] == 2


def test_quick_captions_change_only_once(db):
    """빨리 받아쓴 자막이 보이면 다듬은 자막으로 한 번만 바뀌어요."""

    def run(*a, first, better, **k):
        first(TRACK)
        first({"cues": [CUE | {"text": "제대로 안녕"}]})
        got = read_captions()
        assert (got["cues"][0]["text"], got["version"]) == ("안녕", 1)
        better(BETTER)
        first(TRACK)  # 아주 늦게 온 빠른 답도 다듬은 자막을 되돌리지 않아요
        got = read_captions()
        assert (got["cues"][0]["text"], got["version"]) == ("다듬은 안녕", 2)
        return {"track": BETTER}

    assert worker.work(run, "w") == "done"


def test_first_captions_stay_when_polishing_fails(db):
    error = {"code": "failed", "message": "실패"}

    def run(*a, first, **k):
        first(TRACK)
        return {"error": error, "again": True}

    worker.work(run, "w")
    assert read_captions()["polishing"]  # 다시 해 볼 거예요
    for _ in range(2):
        db.execute("UPDATE ai_jobs SET updated_at = now() - interval '2 minutes'")
        worker.work(run, "w")
    assert state(db)[:2] == ("failed", 3)
    got = read_captions()
    # 다시 할 때마다 처음 자막으로 또 바꾸지 않아요.
    assert (got["cues"][0]["text"], got["polishing"], got["version"]) == (
        "안녕",
        False,
        1,
    )


FACE = {"faces": [[0.1, 0.1, 0.2, 0.2]]}


def test_shows_polished_captions_before_finding_faces(db):
    """얼굴 자리는 나중에 붙어요. 그동안 다듬은 자막을 먼저 보여 줘요."""

    def run(*a, first, better, **k):
        first(TRACK)
        better(BETTER)
        got = read_captions()
        assert (got["cues"][0]["text"], got["polishing"]) == ("다듬은 안녕", True)
        assert state(db)[0] == "processing" and len(tracks(db)) == 1
        return {"track": {"cues": [BETTER["cues"][0] | {"near": FACE}]}}

    assert worker.work(run, "w") == "done"
    got = read_captions()
    assert (got["polishing"], got["version"]) == (False, 3)
    assert got["cues"][0]["near"] == FACE and got["cues"][0]["text"] == "다듬은 안녕"


def test_polished_captions_stay_when_faces_fail(db):
    """얼굴을 찾다가 서버가 꺼져 다시 해도 처음 자막으로 돌아가지 않아요."""

    def run(*a, first, better, **k):
        first(TRACK)
        better(BETTER)
        raise RuntimeError

    worker.work(run, "w")
    db.execute("UPDATE ai_jobs SET updated_at = now() - interval '2 minutes'")

    def again(*a, first, **k):
        first(TRACK)
        assert read_captions()["cues"][0]["text"] == "다듬은 안녕"
        return {"track": BETTER}

    assert worker.work(again, "w") == "done"


@pytest.mark.parametrize("moment", ["first", "better"])
def test_later_saves_do_not_replace_human_edits(db, moment):
    """처음 자막 뒤에 고쳤든 다듬은 자막 뒤에 고쳤든 사람이 고친 것이 남아요."""
    edit = "UPDATE caption_tracks SET original = body, version = version + 1"
    edited = []

    def run(*a, first, better, **k):
        for name, save, track in (("first", first, TRACK), ("better", better, BETTER)):
            save(track)
            if name == moment:
                db.execute(edit)
                edited.append(read_captions())
        return {"track": {"cues": [BETTER["cues"][0] | {"near": FACE}]}}

    assert worker.work(run, "w") == "done"
    got = read_captions()
    assert (got["cues"], got["version"]) == (edited[0]["cues"], edited[0]["version"])


def test_polished_captions_are_dropped_when_the_job_was_taken(db):
    def run(*a, first, better, **k):
        first(TRACK)
        db.execute("UPDATE ai_jobs SET worker_id = 'other'")
        better(BETTER)
        return {"track": BETTER}

    assert worker.work(run, "w") == "lost"
    assert tracks(db)[0][0]["cues"][0]["text"] == "안녕"


def test_polished_captions_do_not_replace_human_edits(db):
    def run(*a, first, **k):
        first(TRACK)
        db.execute("UPDATE caption_tracks SET original = body, version = 2")
        return {"track": BETTER}

    assert worker.work(run, "w") == "done"
    assert read_captions()["cues"][0]["text"] == "안녕"


def test_first_captions_are_dropped_when_the_job_was_taken(db):
    def run(*a, first, **k):
        db.execute("UPDATE ai_jobs SET worker_id = 'other'")
        first(TRACK)
        return {"track": TRACK}

    assert worker.work(run, "w") == "lost"
    assert tracks(db) == []


@pytest.mark.parametrize("cues", [[], [CUE | {"endMs": 0}]])
def test_empty_or_bad_first_captions_do_not_stop_polishing(db, cues):
    def run(*a, first, **k):
        first({"cues": cues})
        assert tracks(db) == []
        return {"track": BETTER}

    assert worker.work(run, "w") == "done"
    assert read_captions()["cues"][0]["text"] == "다듬은 안녕"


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


def test_check_looks_at_aws_before_switching(db, monkeypatch, capsys):
    """captions.sh on은 check가 실패하면 돌던 자막 프로그램을 바꾸지 않아요."""
    asked = []

    def ready():
        asked.append(1)
        raise SystemExit("AWS 권한이 없습니다")

    aws = SimpleNamespace(ready=ready)
    code = SimpleNamespace(
        G=SimpleNamespace(read_key=lambda: ""),
        V=SimpleNamespace(Q=SimpleNamespace(A=aws)),
    )
    monkeypatch.setattr(worker, "program", lambda: code)
    monkeypatch.delenv("CAPTION_AI", raising=False)
    worker.main(["check"])  # 구글을 쓸 때는 AWS를 보지 않아요
    assert asked == [] and "준비됐어요" in capsys.readouterr().out

    monkeypatch.setenv("CAPTION_AI", "bedrock")
    with pytest.raises(SystemExit):
        worker.main(["check"])
    assert asked == [1] and "준비됐어요" not in capsys.readouterr().out


def test_never_takes_uploaded_videos(db, capsys):
    """올린 영상의 소리와 화면은 바깥 AI로 보내지 않아요."""
    db.execute("DELETE FROM ai_jobs")
    db.execute(
        """INSERT INTO videos (video_id, origin, title, channel_id, category, status,
                               has_audio, raw_key)
           VALUES ('up', 'upload', '영상', 1, '뉴스', 'review', true, 'raw/up')"""
    )
    with connect() as conn:  # 변환이 끝나면 upload/convert.py가 이렇게 넣어요
        assert queue.request(conn, "up", "captions")
    sent = []

    def run(path, *a, **k):
        sent.append(path.name)
        return {"track": TRACK}

    assert worker.work(run, "w") is None
    assert (sent, state(db)) == ([], ("queued", 0, None))
    assert not worker.waiting()
    worker.main(["add", "up"])
    assert "자막을 만들지 않는 영상" in capsys.readouterr().out

    # 올린 영상이 먼저 줄 서 있어도 수집한 영상은 맡아요.
    worker.main(["add", "a"])
    assert worker.work(run, "w") == "done"
    assert sent == ["a.mp4"]


def test_replays_only_after_the_team_decides(db, monkeypatch):
    """다시보기는 켰을 때만 맡아요. 켜도 직접 올린 영상과 너무 긴 방송은 빠져요."""
    db.execute("DELETE FROM ai_jobs")
    db.execute(
        """INSERT INTO lives (live_id, title, channel_id, category)
           VALUES ('l_r', '방송', 1, '게임'), ('l_long', '방송', 1, '게임')"""
    )
    db.execute(
        """INSERT INTO videos (video_id, duration_ms, origin, title, channel_id,
                               category, status, has_audio, playback_url)
           SELECT id, ms, 'upload', '방송', 1, '게임', 'review', true, 'u'
           FROM (VALUES ('v_r', 60000), ('v_long', 7200000), ('v_up', 60000))
                AS t (id, ms)"""
    )
    with connect() as conn:
        for video_id in ("v_long", "v_up", "v_r"):
            assert queue.request(conn, video_id, "captions")
    joined = []
    monkeypatch.setattr(
        worker.replay_file, "join", lambda url, to, beat: joined.append((url, to.name))
    )
    run = lambda *a, **k: {"track": TRACK}  # noqa: E731
    assert worker.work(run, "w") is None and joined == []

    monkeypatch.setattr(worker, "ALLOWED", allowed(True))
    assert worker.work(run, "w") == "done"
    assert joined == [("u", "v_r.mp4")]
    assert worker.work(run, "w") is None and not worker.waiting()


@pytest.mark.parametrize("code", ["ai_daily_limit", "server_setup"])
def test_limit_or_bad_key_puts_the_job_back(db, code):
    error = {"code": code, "message": "영상 탓이 아닌 오류"}
    run = lambda *a, **k: {"error": error, "again": False}  # noqa: E731
    for _ in range(4):  # 며칠 이어져도 세 번을 다 쓴 것으로 세지 않아요
        assert worker.work(run, "w") == code
        assert state(db) == ("queued", 0, None)
        assert worker.waiting()  # 저장한 답을 아직 지우지 않아요
    assert worker.work(lambda *a, **k: {"track": TRACK}, "w") == "done"
    assert not worker.waiting()


@pytest.mark.parametrize(
    "now, hours",
    [
        ((2026, 12, 29, 2, 5), 6),  # 태평양 28일 18:05
        ((2026, 12, 29, 8, 4), 1 / 60),  # 자정은 지났지만 아직 안 찼을 수 있어요
        ((2026, 12, 29, 8, 5), 24),
        ((2026, 3, 8, 8, 5), 23),  # 서머타임이 시작하는 날
    ],
)
def test_rests_until_the_limit_is_refilled(now, hours):
    left = worker.until_refill(datetime(*now, tzinfo=UTC))
    assert left == pytest.approx(hours * 3600)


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


def ask(video_id="a"):
    sent = TestClient(app).post(
        f"/api/v1/videos/{video_id}/caption-jobs", headers={"X-Viewer-IP": "1.2.3.4"}
    )
    body = sent.json()
    return sent.status_code, {"status": body["status"]} if "status" in body else body


@pytest.fixture
def empty(db):
    """아직 아무도 자막을 만들어 달라고 하지 않은 상태"""
    limits.times.clear()
    db.execute("DELETE FROM ai_jobs")
    db.execute("UPDATE videos SET captions_status = NULL")
    return db


def test_viewer_asks_once_and_the_worker_makes_it(empty):
    assert ask() == (202, {"status": "queued"})
    assert ask() == (200, {"status": "queued"})  # 또 눌러도 작업은 하나예요
    assert empty.execute("SELECT count(*) FROM ai_jobs").fetchone() == (1,)
    assert worker.work(lambda *a, **k: {"track": TRACK}, "w") == "done"
    assert ask() == (200, {"status": "done"})
    assert empty.execute("SELECT attempts FROM ai_jobs").fetchone() == (1,)


def test_failed_captions_can_be_asked_again(empty):
    ask()
    error = {"code": "bad_video", "message": "깨진 영상"}
    worker.work(lambda *a, **k: {"error": error, "again": False}, "w")
    assert state(empty)[0] == "failed"
    assert ask() == (202, {"status": "queued"})
    assert state(empty) == ("queued", 0, None)


def test_refuses_videos_the_worker_never_takes(empty):
    empty.execute(
        """INSERT INTO videos (video_id, origin, title, channel_id, category, status,
               published_at, duration_ms, has_audio, thumbnail_url, playback_url)
           VALUES ('up', 'upload', '영상', 1, '뉴스', 'published', now(), 1, true,
                   't', 'p'),
                  ('hidden', 'upload', '영상', 1, '뉴스', 'review', null, 1, true,
                   't', 'p')"""
    )
    assert ask("up")[1]["error"]["code"] == "captions_unavailable"
    assert ask("hidden")[0] == ask("nope")[0] == ask("%00")[0] == 404
    empty.execute("UPDATE videos SET has_audio = false WHERE video_id = 'a'")
    assert ask()[0] == 409
    assert empty.execute("SELECT count(*) FROM ai_jobs").fetchone() == (0,)


def copy_video(db, video_id, duration_ms):
    db.execute(
        """INSERT INTO videos (video_id, origin, title, channel_id, category, status,
               published_at, duration_ms, has_audio, thumbnail_url, playback_url,
               raw_key, source_url, license, credit)
           SELECT %s, origin, title, channel_id, category, status, published_at, %s,
                  has_audio, thumbnail_url, playback_url, 'raw/youtube/' || %s,
                  'https://example.com/' || %s, license, credit
           FROM videos WHERE video_id = 'a'""",
        [video_id, duration_ms, video_id, video_id],
    )


@pytest.mark.parametrize("name", ["MOST_PER_HOUR", "MOST_WAITING"])
def test_stops_when_too_many_are_asked(empty, monkeypatch, name):
    copy_video(empty, "b", 60000)
    monkeypatch.setattr(router, name, 1)
    assert ask()[0] == 202
    assert ask("b")[0] == 429
    assert ask()[0] == 200  # 이미 만드는 중인 영상은 막지 않아요
    assert empty.execute("SELECT count(*) FROM ai_jobs").fetchone() == (1,)


def test_tells_how_long_to_wait(empty):
    def look(video_id):
        got = TestClient(app).get(f"/api/v1/videos/{video_id}/caption-jobs")
        return got.status_code, *got.json().values()

    copy_video(empty, "b", 120_000)
    copy_video(empty, "c", 180_000)
    assert look("a") == (200, None, None, None)
    assert empty.execute("SELECT count(*) FROM ai_jobs").fetchone() == (0,)
    for video_id in "abc":
        ask(video_id)
    # 아무도 만들고 있지 않으면 순번만 알려 주고 시간은 지어내지 않아요.
    assert look("a") == (200, "queued", 0, None)
    assert look("c") == (200, "queued", 2, None)

    with connect() as conn:
        assert queue.claim(conn, "captions", "w")["video_id"] == "a"
    # 1분, 2분, 3분짜리라서 앞의 영상이 끝나기까지 0분, 1.5분, 4.5분이에요.
    assert look("a") == (200, "processing", 0, 1)
    assert look("b") == (200, "queued", 1, 2)
    assert look("c") == (200, "queued", 2, 5)

    # 1분이 지나면 줄고, 예상보다 오래 걸려도 0이나 음수가 되지 않아요.
    query = "UPDATE ai_jobs SET updated_at = now() - %s::interval WHERE video_id = 'a'"
    empty.execute(query, ["1 minute"])
    assert look("c") == (200, "queued", 2, 4)
    empty.execute(query, ["1 hour"])
    assert look("a") == (200, "processing", 0, 1)

    # 자막 프로그램이 꺼져 신호가 끊기면 언제 될지 몰라요.
    empty.execute(
        """UPDATE ai_jobs SET heartbeat_at = now() - interval '3 minutes'
           WHERE video_id = 'a'"""
    )
    assert look("c") == (200, "queued", 2, None)
    assert look("nope")[0] == 404
