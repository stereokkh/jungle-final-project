import os
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src import limits
from src.api import login_api
from src.config import settings
from src.errors import add_error_handlers

MODULES = Path(__file__).parents[1] / "src/modules"
TABLES = """deleted_videos, reports, live_chats, lives, live_settings,
            video_views, video_votes, subscriptions, comment_votes, comments,
            api_stats, aws_usage, server_stats, discord_message, ai_jobs,
            watch_history, login_tickets, consents, tokens, users, ai_calls,
            caption_tracks, videos, channels"""
VIDEOS = """
INSERT INTO channels (name) VALUES ('집밥');
INSERT INTO videos (video_id, origin, title, channel_id, category, status,
                    published_at, duration_ms, has_audio, thumbnail_url, playback_url)
SELECT id, 'upload', '영상 ' || id, 1, '요리', status, now(), 60000, true, 't', 'p'
FROM (VALUES ('a', 'published'), ('b', 'published'), ('c', 'published'),
             ('hidden', 'review')) AS v (id, status);
"""
# 로그인 API는 기본으로 꺼져 있어서, 켠 서버를 따로 만들어 시험해요.
app = FastAPI()
add_error_handlers(app)
app.include_router(login_api)
client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def db(monkeypatch):
    # 표를 지우고 다시 만들기 때문에 진짜 DB 주소(DATABASE_URL)는 쓰지 않아요.
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL이 없어요")
    monkeypatch.setattr(settings, "database_url", url)
    limits.times.clear()
    monkeypatch.setattr(settings, "admin_password", "test-admin")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f"DROP TABLE IF EXISTS {TABLES}")
        # infra/connect-db.sh와 같은 순서예요. 두 번 실행돼도 괜찮아야 해요.
        first = [MODULES / "users/schema.sql", MODULES / "videos/schema.sql"]
        for path in first + sorted(MODULES.glob("*/schema.sql")):
            conn.execute(path.read_text(encoding="utf-8"))
        conn.execute(VIDEOS)
        yield conn


def login(account, password=""):
    body = {"account": account, "password": password}
    return client.post("/api/v1/login", json=body)


def headers(account, password=""):
    return {"Authorization": f"Bearer {login(account, password).json()['token']}"}


def save(who, video_id, position_ms):
    body = {"video_id": video_id, "position_ms": position_ms}
    return client.post("/api/v1/history", json=body, headers=who)


def history(who, query=""):
    body = client.get(f"/api/v1/history{query}", headers=who).json()
    items = [(i["video"]["video_id"], i["position_ms"]) for i in body["items"]]
    return items, body["next_page"]


def error(res):
    return res.status_code, res.json()["error"]["code"]


def test_login_save_and_read_the_same_position(db):
    who = headers("demo1")
    assert history(who) == ([], None)
    assert save(who, "a", 12345).json()["position_ms"] == 12345
    assert history(who) == ([("a", 12345)], None)
    # 다시 로그인해도 남아 있고, 다른 계정에는 보이지 않아요.
    assert history(headers("demo1")) == ([("a", 12345)], None)
    assert history(headers("demo2")) == ([], None)


def test_recent_first_and_pages(db):
    who = headers("demo1")
    for video_id, position in [("a", 1), ("b", 2), ("c", 3), ("a", 4)]:
        assert save(who, video_id, position).status_code == 200
    assert history(who) == ([("a", 4), ("c", 3), ("b", 2)], None)
    assert history(who, "?size=2") == ([("a", 4), ("c", 3)], 2)
    assert history(who, "?size=2&page=2") == ([("b", 2)], None)


def test_unpublished_video_is_hidden(db):
    who = headers("demo1")
    assert error(save(who, "none", 1)) == (404, "video_not_found")
    assert error(save(who, "hidden", 1)) == (404, "video_not_found")
    save(who, "a", 1)
    db.execute("UPDATE videos SET status = 'review' WHERE video_id = 'a'")
    assert history(who) == ([], None)


@pytest.mark.parametrize(
    "body, field",
    [
        ({"position_ms": 1}, "video_id"),
        ({"video_id": "a", "position_ms": -1}, "position_ms"),
        ({"video_id": "a", "position_ms": 2**31}, "position_ms"),
        ({"video_id": "a\0", "position_ms": 1}, "video_id"),
    ],
)
def test_wrong_position_is_422(db, body, field):
    res = client.post("/api/v1/history", json=body, headers=headers("demo1"))
    assert error(res) == (422, "invalid_request")
    assert res.json()["error"]["fields"][0]["field"] == field


def test_token_is_required_and_expires(db):
    who = headers("demo1")
    wrong = [{}, {"Authorization": "Bearer x"}, {"Authorization": "Basic x"}]
    for bad in wrong:
        assert error(client.get("/api/v1/history", headers=bad))[0] == 401
        assert error(save(bad, "a", 1)) == (401, "login_required")
    # 표에는 토큰이 그대로 들어 있지 않아요.
    stored = db.execute("SELECT token_hash FROM tokens").fetchone()[0]
    assert stored not in who["Authorization"]
    db.execute("UPDATE tokens SET expires_at = now()")
    assert error(client.get("/api/v1/history", headers=who))[0] == 401
    login("demo2")  # 로그인할 때 끝난 토큰을 지워요
    assert db.execute("SELECT count(*) FROM tokens").fetchone() == (1,)


def test_only_five_demo_accounts_and_admin_password(db, monkeypatch):
    assert [login(f"demo{n}").status_code for n in range(1, 7)] == [200] * 5 + [401]
    assert login("admin").status_code == 401
    assert login("admin", "틀린 비밀번호").status_code == 401
    assert login("admin", "test-admin").json()["user"]["is_admin"] is True
    assert login("a' OR '1'='1").status_code == 422
    # 서버에 비밀번호가 없으면 빈 비밀번호로도 들어갈 수 없어요.
    monkeypatch.setattr(settings, "admin_password", "")
    assert login("admin").status_code == 401


def test_costs_are_for_admin_only(db):
    url = "/api/v1/admin/costs"
    assert error(client.get(url)) == (401, "login_required")
    assert error(client.get(url, headers=headers("demo1"))) == (403, "forbidden")


def test_cost_sums(db):
    who = headers("admin", "test-admin")
    empty = client.get("/api/v1/admin/costs", headers=who).json()
    nothing = {"calls": 0, "unknown_calls": 0, "unpriced_calls": 0}
    assert empty["total"] == {"cost_usd": None} | nothing
    assert (empty["video_count"], empty["ten_minutes"]["videos"]) == (0, 0)
    assert (empty["parts"], empty["items"], empty["next_page"]) == ([], [], None)

    db.execute(
        """INSERT INTO ai_calls (part, provider, model, unit, video_id, cost_usd) VALUES
           ('description', 'x', 'm', 'token', 'a', 0.1),
           ('description', 'x', 'm', 'token', 'a', 0.2),
           ('sound', 'x', 'm', 'token', 'a', NULL),
           ('sound', 'x', 'm', 'token', 'deleted', 0.00000001),
           ('voice', 'x', 'm', 'token', NULL, NULL)"""
    )
    body = client.get("/api/v1/admin/costs", headers=who).json()
    assert Decimal(body["total"]["cost_usd"]) == Decimal("0.30000001")
    assert (body["total"]["calls"], body["total"]["unknown_calls"]) == (5, 2)
    assert [(p["part"], p["calls"]) for p in body["parts"]] == [
        ("description", 2),
        ("sound", 2),
        ("voice", 1),
    ]
    assert body["parts"][2]["cost_usd"] is None  # 모르는 금액은 0이 아니에요
    assert (body["video_count"], body["video_total"]["calls"]) == (2, 4)
    a, deleted = body["items"]
    assert (a["video_id"], a["title"], a["calls"]) == ("a", "영상 a", 3)
    assert Decimal(a["cost_usd"]) == Decimal("0.3")
    assert [(p["part"], p["unknown_calls"]) for p in a["parts"]] == [
        ("description", 0),
        ("sound", 1),
    ]
    assert (deleted["video_id"], deleted["title"]) == ("deleted", None)

    paged = client.get("/api/v1/admin/costs?size=1", headers=who).json()
    assert (len(paged["items"]), paged["next_page"]) == (1, 2)
    assert paged["total"] == body["total"]  # 합계는 쪽과 상관없이 전체예요


def test_collected_channels_become_users_nobody_can_enter(db):
    db.execute("""INSERT INTO channels (source_id, name)
                  VALUES ('UC1', '요리 채널'), ('UC2', '여행 채널')""")
    sql = (MODULES / "videos/channel_users.sql").read_text("utf-8")
    db.execute(sql)
    db.execute(sql)  # 두 번 실행해도 늘지 않아요
    rows = db.execute(
        """SELECT c.name, u.account, u.name FROM channels c
           LEFT JOIN users u ON u.id = c.user_id ORDER BY c.id"""
    ).fetchall()
    assert rows == [
        ("집밥", None, None),  # 수집하지 않은 채널은 건드리지 않아요
        ("요리 채널", "UC1", "요리 채널"),
        ("여행 채널", "UC2", "여행 채널"),
    ]
    # 체험 계정 5개와 관리자, 채널 2개
    assert db.execute("SELECT count(*) FROM users").fetchone() == (8,)
    assert error(login("UC1")) == (422, "invalid_request")
    # 아이디 모양 검사를 지나도 비밀번호 없는 채널 계정은 막아요
    db.execute("UPDATE users SET account = 'uc1' WHERE account = 'UC1'")
    assert error(login("uc1")) == (401, "login_required")
