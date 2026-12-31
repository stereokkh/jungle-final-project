import os
from pathlib import Path

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api import api, login_api
from src.config import settings
from src.db import connect
from src.errors import add_error_handlers
from src.modules.sound.load_captions import load

MODULES = Path(__file__).parents[1] / "src/modules"
TABLES = (
    "watch_history, tokens, users, ai_calls, ai_jobs, caption_tracks, videos, channels"
)
VIDEOS = """
INSERT INTO channels (name) VALUES ('집밥');
INSERT INTO videos (video_id, origin, title, channel_id, category, status,
                    published_at, duration_ms, has_audio, thumbnail_url, playback_url)
SELECT id, 'upload', '영상 ' || id, 1, '요리', 'published', now(), 60000, true, 't', 'p'
FROM unnest(ARRAY['a', 'b']) AS id;
"""
# 모두 지어낸 글이에요.
WORDS = [
    {"text": "쿵", "startMs": 3000, "endMs": 4000, "effect": "hit"},
    {"text": "소리", "startMs": 3000, "endMs": 4000},
]
TRACK = {
    "cues": [
        {"startMs": 0, "endMs": 2000, "cueType": "dialogue", "text": "불을 줄여요"},
        {"startMs": 3000, "endMs": 4000, "cueType": "sfx", "text": "쿵 소리"}
        | {"words": WORDS},
        {"startMs": 5000, "endMs": 6000, "cueType": "bgm", "text": "음악"},
    ]
}
URL = "/api/v1/admin/captions"
# 로그인 API는 기본으로 꺼져 있어서, 켠 서버를 따로 만들어 시험해요.
app = FastAPI()
add_error_handlers(app)
app.include_router(api)
app.include_router(login_api)
client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def admin(monkeypatch):
    # 표를 지우고 다시 만들기 때문에 진짜 DB 주소(DATABASE_URL)는 쓰지 않아요.
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL이 없어요")
    monkeypatch.setattr(settings, "database_url", url)
    monkeypatch.setattr(settings, "admin_password", "test-admin")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f"DROP TABLE IF EXISTS {TABLES} CASCADE")
        for name in ("users", "videos", "jobs", "sound"):
            conn.execute((MODULES / name / "schema.sql").read_text(encoding="utf-8"))
        conn.execute(VIDEOS)
    with connect() as conn:
        load(conn, "a", TRACK)
    return login("admin", "test-admin")


def login(account, password=""):
    body = {"account": account, "password": password}
    token = client.post("/api/v1/login", json=body).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def save(who, version, edits=(), reviewed=False):
    edits = [{"id": number, "text": text} for number, text in edits]
    body = {"version": version, "edits": edits, "reviewed": reviewed}
    return client.put(f"{URL}/1", json=body, headers=who)


def seen():
    """시청자가 받는 자막"""
    return client.get("/api/v1/videos/a/captions").json()


def test_only_admin(admin):
    calls = [("GET", URL), ("GET", f"{URL}/1"), ("PUT", f"{URL}/1")]
    for method, url in calls:
        assert client.request(method, url).status_code == 401
        assert client.request(method, url, headers=login("demo1")).status_code == 403


def test_list_puts_unreviewed_first(admin):
    with connect() as conn:
        load(conn, "b", {"cues": []})
    save(admin, 1, reviewed=True)
    res = client.get(URL, headers=admin)
    assert res.headers["cache-control"] == "no-store"
    rows = [(i["videoId"], i["reviewed"], i["lines"]) for i in res.json()["items"]]
    assert rows == [("b", False, 0), ("a", True, 3)]
    first = client.get(f"{URL}?size=1", headers=admin).json()
    assert (len(first["items"]), first["next_page"]) == (1, 2)


def test_delete_edit_and_restore(admin):
    before = seen()
    res = save(admin, 1, [(2, None), (1, "  불을\n꺼요 ")])
    assert res.status_code == 200
    lines = [(c["aiText"], c["text"]) for c in res.json()["cues"]]
    assert lines == [
        ("불을 줄여요", "불을 꺼요"),
        ("[쿵 소리]", None),
        ("[♬ 음악]", "[♬ 음악]"),
    ]
    now = seen()
    assert [(c["id"], c["version"], c["text"]) for c in now["cues"]] == [
        (1, 2, "불을 꺼요"),
        (3, 1, "[♬ 음악]"),
    ]
    assert (now["version"], now["reviewed"]) == (2, False)

    save(admin, 2, [(2, "[쿵 소리]"), (1, "불을 줄여요")])
    plain = [{k: v for k, v in c.items() if k != "version"} for c in seen()["cues"]]
    old = [{k: v for k, v in c.items() if k != "version"} for c in before["cues"]]
    assert plain == old  # 단어의 시각과 움직임도 돌아와요


def test_new_text_drops_old_words_and_keeps_brackets(admin):
    save(admin, 1, [(2, "문 닫는 소리"), (3, "[잔잔한 음악")])
    cues = seen()["cues"]
    assert [c["text"] for c in cues[1:]] == ["[문 닫는 소리]", "[♬ 잔잔한 음악]"]
    assert "words" not in cues[1]


def test_reviewed_mark(admin):
    save(admin, 1, reviewed=True)
    assert (seen()["reviewed"], seen()["credit"]) == (
        True,
        "AI가 만들고 사람이 검수한 자막",
    )
    save(admin, 2, reviewed=False)
    assert seen()["credit"] == "AI가 만든 자막 (검수 전)"


def test_saving_the_same_changes_nothing(admin):
    tag = client.get("/api/v1/videos/a/captions").headers["etag"]
    assert save(admin, 1, [(1, "불을 줄여요")]).json()["version"] == 1
    assert client.get("/api/v1/videos/a/captions").headers["etag"] == tag


def test_old_version_is_409_and_keeps_the_first_save(admin):
    save(admin, 1, [(1, None)])
    res = save(admin, 1, [(2, None)])
    assert (res.status_code, res.json()["error"]["code"]) == (409, "conflict")
    assert [c["id"] for c in seen()["cues"]] == [2, 3]


@pytest.mark.parametrize("edit", [(9, "글"), (9, None), (1, " "), (2, "[ ]")])
def test_wrong_edit_is_422_and_saves_nothing(admin, edit):
    assert save(admin, 1, [(3, None), edit]).status_code == 422
    assert len(seen()["cues"]) == 3


def test_missing_track(admin):
    assert client.get(f"{URL}/99", headers=admin).status_code == 404
