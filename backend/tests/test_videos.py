import json
import os
from datetime import date
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from src.config import settings
from src.db import connect
from src.main import app
from src.modules.videos import load_channels, load_collected
from tests.test_load_collected import ITEM

SCHEMA = Path(__file__).parents[1] / "src/modules/videos/schema.sql"
PUBLISH = """
UPDATE videos SET status = 'published', published_at = %s, thumbnail_url = 't',
                  playback_url = 'https://cdn.example.com/hls/' || video_id
WHERE video_id = %s
"""
client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def db(monkeypatch):
    # 표를 지우고 다시 만들기 때문에 진짜 DB 주소(DATABASE_URL)는 쓰지 않아요.
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL이 없어요")
    monkeypatch.setattr(settings, "database_url", url)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS videos, channels CASCADE")
        conn.execute(SCHEMA.read_text(encoding="utf-8"))
        yield conn


@pytest.fixture
def videos(db, tmp_path):
    """요리 3개와 음악 1개는 공개, 요리 1개는 변환 중이에요."""
    for name, genre in zip("abcde", ["cooking"] * 3 + ["music", "cooking"]):
        item = ITEM | {"source_id": name, "url": f"https://y/{name}", "genre": genre}
        (tmp_path / genre).mkdir(exist_ok=True)
        path = tmp_path / genre / f"{name}.json"
        path.write_text(json.dumps(item), encoding="utf-8")
    with connect() as conn:
        assert load_collected.load(conn, tmp_path) == 5
    days = {"a": 21, "b": 22, "c": 22, "d": 23}
    for name, day in days.items():
        db.execute(PUBLISH, (f"2026-12-{day}T01:00:00+00:00", name))
    return tmp_path


def ids(query=""):
    body = client.get(f"/api/v1/videos{query}").json()
    return [v["video_id"] for v in body["items"]], body["next_page"]


def test_newest_first_and_only_published(videos):
    # b와 c는 같은 시각이라 video_id 순서예요. e는 변환 중이라 안 나와요.
    assert ids() == (["d", "b", "c", "a"], None)


def test_category_and_pages(videos):
    assert ids("?category=요리") == (["b", "c", "a"], None)
    assert ids("?category=요리&size=2") == (["b", "c"], 2)
    assert ids("?category=요리&size=2&page=2") == (["a"], None)
    assert ids("?size=4") == (["d", "b", "c", "a"], None)  # 딱 맞으면 다음 쪽이 없어요
    assert ids("?page=1000000&size=100") == ([], None)
    assert ids("?category=없는분류") == ([], None)
    assert ids("?category=' OR 1=1 --") == ([], None)


def test_one_video_has_every_field_of_the_document(videos):
    video = client.get("/api/v1/videos/a").json()
    assert video.pop("channel")["name"] == "집밥"
    assert video.pop("created_at") == "2026-12-21T14:54:58Z"
    assert video == {
        "video_id": "a",
        "origin": "collected",
        "title": "김밥 만들기",
        "description": "",
        "category": "요리",
        "tags": [],
        "series_title": None,
        "episode": None,
        "status": "published",
        "tracks": {"description": None, "captions": None},
        "view_count": 0,
        "published_at": "2026-12-21T01:00:00Z",
        "duration_ms": 200500,
        "has_audio": True,
        "thumbnail_url": "t",
        "playback_url": "https://cdn.example.com/hls/a",
        "reviewed_at": None,
        "source_url": "https://y/a",
        "license": "CC BY",
        "license_url": load_collected.LICENSE_URL,
        "credit": "김밥 만들기 / 집밥 / CC BY / https://y/a",
        "can_make_captions": True,
    }


@pytest.mark.parametrize("video_id", ["none", "e", "%00", "a' OR '1'='1"])
def test_missing_or_unpublished_is_404(videos, video_id):
    res = client.get(f"/api/v1/videos/{video_id}")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "video_not_found"


def test_loading_again_keeps_published(videos, db):
    with connect() as conn:
        load_collected.load(conn, videos)
    assert ids() == (["d", "b", "c", "a"], None)
    assert db.execute("SELECT count(*) FROM channels").fetchone() == (1,)


@pytest.mark.parametrize(
    "query", ["page=0", "size=0", "size=101", "page=x", "page=1000001", "category=%00"]
)
def test_wrong_values_are_422(query):
    res = client.get(f"/api/v1/videos?{query}")
    assert res.status_code == 422
    assert res.json()["error"]["fields"][0]["field"] == query.split("=")[0]


def test_no_database_is_500_without_password(monkeypatch, caplog):
    url = "postgresql://u:hidden-pw@127.0.0.1:1/none"
    monkeypatch.setattr(settings, "database_url", url)
    res = client.get("/api/v1/videos")
    assert res.status_code == 500
    assert "hidden-pw" not in res.text + caplog.text


def test_channel_profile(videos):
    profile = {
        "id": "UC1",
        "about": "매일 집밥을 만들어요.\na@b.com\n010-1234-5678\n카카오뱅크 33\n구독!",
        "picture": "https://p/1",
        "hidden": False,
        "subscribers": "38000",
    }
    with connect() as conn:
        # 우리에게 없는 채널은 건너뛰어요
        rows = [profile, profile | {"id": "UC9"}]
        assert load_channels.load(conn, rows, date(2026, 12, 29)) == (1, 0)
    channel = client.get("/api/v1/videos/a").json()["channel"]
    assert (channel["picture_url"], channel["youtube_subscribers"]) == (
        "https://p/1",
        38000,
    )
    url = f"/api/v1/channels/{channel['id']}"
    assert client.get(url).json() == channel  # 소개는 내보내지 않아요
    with connect() as conn:
        about = conn.execute("SELECT about FROM channels WHERE source_id = 'UC1'")
        # 연락처가 적힌 줄은 빼고 저장해요
        assert about.fetchone()["about"] == "매일 집밥을 만들어요.\n구독!"
        # 채널 주인이 수를 숨겼으면 우리도 숨겨요
        load_channels.load(conn, [profile | {"hidden": True}], date(2027, 1, 20))
        day = conn.execute("SELECT youtube_fetched_on AS day FROM channels").fetchone()
        assert day["day"] == date(2027, 1, 20)
    assert client.get(url).json()["youtube_subscribers"] is None
    assert client.get("/api/v1/channels/99").status_code == 404
    with connect() as conn:
        with pytest.raises(ValueError):  # 빈 파일로 모든 프로필을 지우지 않아요
            load_channels.load(conn, [], date(2027, 1, 20))
        # 새 파일에 없는 채널은 유튜브에서 사라진 것이라 비워요
        rows = [profile | {"id": "UC9"}]
        assert load_channels.load(conn, rows, date(2027, 1, 21)) == (0, 1)
        left = conn.execute(
            """SELECT num_nonnulls(picture_url, about, youtube_subscribers,
                                   youtube_fetched_on) AS n FROM channels"""
        )
        assert left.fetchone()["n"] == 0
    with connect() as conn:  # 공개한 영상이 없는 채널
        conn.execute("UPDATE videos SET status = 'review'")
    assert client.get(url).status_code == 404
