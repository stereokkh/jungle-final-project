import pytest
from test_reactions import API, GUEST, me, put, you  # noqa: F401
from test_users_history import client, db, error  # noqa: F401


def write(who, text, parent_id=None, video="a"):
    body = {"text": text, "parent_id": parent_id}
    return client.post(f"{API}/videos/{video}/comments", json=body, headers=who)


def comments(who=GUEST, query=""):
    return client.get(f"{API}/videos/a/comments{query}", headers=who).json()


def texts(query):
    return [item["text"] for item in comments(query=query)["items"]]


def test_saved_comment_is_read_back(me, you):  # noqa: F811
    saved = write(me, "  첫 댓글\n둘째 줄 ").json()
    assert (saved["text"], saved["name"]) == ("첫 댓글\n둘째 줄", "체험 1")
    reply = write(you, "답글", saved["id"]).json()
    page = comments(me)
    assert page == {
        "items": [saved | {"replies": [reply | {"mine": False}]}],
        "next_page": None,
        "total": 2,
    }
    assert [comments(who)["items"][0]["mine"] for who in (me, you, GUEST)] == [
        True,
        False,
        False,
    ]


def test_order_and_pages(me, you):  # noqa: F811
    ids = [write(me, text).json()["id"] for text in "가나다"]
    put(you, f"/comments/{ids[0]}/vote", {"vote": "like"})
    put(you, f"/comments/{ids[2]}/vote", {"vote": "dislike"})
    assert texts("") == ["가", "다", "나"]
    assert texts("?sort=recent") == ["다", "나", "가"]
    assert comments(query="?size=2")["next_page"] == 2
    assert texts("?size=2&page=2") == ["나"]


def test_edit_and_delete_only_mine(me, you):  # noqa: F811
    first = write(me, "처음").json()["id"]
    write(you, "답글", first)
    path = f"{API}/comments/{first}"
    assert error(client.patch(path, json={"text": "x"}, headers=you))[0] == 403
    assert error(client.delete(path, headers=you)) == (403, "forbidden")
    edited = client.patch(path, json={"text": "고침"}, headers=me).json()
    assert edited["text"] == "고침" and edited["edited_at"]
    assert client.delete(path, headers=me).status_code == 204
    assert comments()["total"] == 0
    assert error(client.delete(path, headers=me)) == (404, "not_found")
    assert error(put(me, f"/comments/{first}/vote", {"vote": "like"}))[0] == 404


def test_reply_only_to_a_comment_of_the_same_video(me):  # noqa: F811
    first = write(me, "댓글").json()["id"]
    reply = write(me, "답글", first).json()["id"]
    assert error(write(me, "답글의 답글", reply)) == (404, "not_found")
    assert error(write(me, "다른 영상", first, video="b")) == (404, "not_found")


@pytest.mark.parametrize("text", ["", " \n ", "가" * 1001, "가\0나"])
def test_bad_text(me, text):  # noqa: F811
    assert error(write(me, text)) == (422, "invalid_request")


def test_hidden_video_shows_nothing(me, db):  # noqa: F811
    first = write(me, "댓글").json()["id"]
    db.execute("UPDATE videos SET status = 'review' WHERE video_id = 'a'")
    for res in [
        write(me, "또"),
        client.get(f"{API}/videos/a/comments"),
        client.get(f"{API}/videos/%00/comments"),
    ]:
        assert error(res) == (404, "video_not_found")
    assert error(put(me, f"/comments/{first}/vote", {"vote": "like"}))[0] == 404


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("POST", "/videos/a/comments", {"text": "가"}),
        ("PATCH", "/comments/1", {"text": "가"}),
        ("DELETE", "/comments/1", None),
        ("PUT", "/comments/1/vote", {"vote": "like"}),
    ],
)
def test_login_is_needed(db, method, path, body):  # noqa: F811
    res = client.request(method, API + path, json=body)
    assert error(res) == (401, "login_required")


def test_leaving_user_takes_comments_along(me, db):  # noqa: F811
    first = write(me, "댓글").json()["id"]
    put(me, f"/comments/{first}/vote", {"vote": "like"})
    db.execute("DELETE FROM users WHERE account = 'demo1'")
    assert comments()["total"] == 0
