from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from test_users_history import client, db, error, headers  # noqa: F401

API = "/api/v1"
GUEST = {}


@pytest.fixture
def me(db):  # noqa: F811
    return headers("demo1")


@pytest.fixture
def you(db):  # noqa: F811
    return headers("demo2")


def put(who, path, body=None):
    return client.put(API + path, json=body, headers=who)


def reactions(who=GUEST):
    return client.get(f"{API}/videos/a/reactions", headers=who).json()


def view(viewer, video="a"):
    return client.post(f"{API}/videos/{video}/views", json={"viewer_id": str(viewer)})


def test_view_is_counted_once_a_day_per_viewer(db):  # noqa: F811
    first = uuid4()
    assert [view(v).json()["view_count"] for v in (first, first, uuid4())] == [1, 1, 2]
    assert client.get(f"{API}/videos/a/reactions").status_code == 200
    db.execute("UPDATE video_views SET counted_at = now() - interval '1 day'")
    assert [view(first).json()["view_count"] for _ in range(2)] == [3, 3]
    assert error(view(first, "hidden")) == (404, "video_not_found")
    assert error(view("나")) == (422, "invalid_request")


def test_views_at_the_same_time_are_all_counted(db):  # noqa: F811
    same = uuid4()
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(view, [uuid4() for _ in range(15)] + [same] * 5))
    row = db.execute("SELECT view_count FROM videos WHERE video_id = 'a'").fetchone()
    assert row == (16,)


def test_vote_and_cancel(me, you):
    assert reactions()["like_count"] == 0
    put(you, "/videos/a/vote", {"vote": "like"})
    for vote, count in [("like", 2), ("like", 2), ("dislike", 1), (None, 1)]:
        body = put(me, "/videos/a/vote", {"vote": vote}).json()
        assert (body["my_vote"], body["like_count"]) == (vote, count)
        assert reactions(me) == body
    assert reactions(you)["my_vote"] == "like"
    assert reactions()["my_vote"] is None


def test_subscribe_and_unsubscribe(me, you):
    path = "/channels/1/subscription"
    put(you, path)
    for _ in range(2):  # 두 번 눌러도 한 번만 세요
        assert put(me, path).json() == {"subscribed": True, "subscriber_count": 2}
    assert reactions(me)["subscribed"] is True
    assert reactions()["subscribed"] is False
    assert client.get(API + path, headers=me).json() == put(me, path).json()
    assert client.get(API + path).json() == {"subscribed": False, "subscriber_count": 2}
    mine = client.get(f"{API}/subscriptions", headers=me).json()
    channel = {"id": 1, "handle": None, "name": "집밥"}
    channel |= {"picture_url": None, "youtube_subscribers": None}
    assert mine == {"items": [channel], "next_page": None}
    res = client.delete(API + path, headers=me)
    assert res.json() == {"subscribed": False, "subscriber_count": 1}
    assert client.get(f"{API}/subscriptions", headers=me).json()["items"] == []
    assert error(put(me, "/channels/99/subscription")) == (404, "not_found")


def test_hidden_video_shows_nothing(me, db):  # noqa: F811
    db.execute("UPDATE videos SET status = 'review' WHERE video_id = 'a'")
    for res in [
        client.get(f"{API}/videos/a/reactions"),
        client.get(f"{API}/videos/%00/reactions"),
        put(me, "/videos/a/vote", {"vote": "like"}),
    ]:
        assert error(res) == (404, "video_not_found")


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("PUT", "/videos/a/vote", {"vote": "like"}),
        ("PUT", "/channels/1/subscription", None),
        ("DELETE", "/channels/1/subscription", None),
        ("GET", "/subscriptions", None),
    ],
)
def test_login_is_needed(db, method, path, body):  # noqa: F811
    res = client.request(method, API + path, json=body)
    assert error(res) == (401, "login_required")


def test_leaving_user_takes_everything_along(me, db):  # noqa: F811
    put(me, "/videos/a/vote", {"vote": "like"})
    put(me, "/channels/1/subscription")
    db.execute("DELETE FROM users WHERE account = 'demo1'")
    left = {"like_count": 0, "my_vote": None, "subscribed": False}
    assert reactions() == left | {"subscriber_count": 0}
