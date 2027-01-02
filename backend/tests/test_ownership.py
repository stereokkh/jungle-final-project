"""남의 영상, 댓글, 시청 기록, 후원을 보거나 고치거나 지울 수 없는지 확인해요."""

import re

import pytest
from test_live import donate, live, send  # noqa: F401
from test_reactions import API, me, put, you  # noqa: F401
from test_signup import NEW, signup
from test_upload import URL, aws, member, upload  # noqa: F401
from test_users_history import app, client, db, error, history, save  # noqa: F401

# 로그인하지 않아도 되는 API. 여기 없는 API는 모두 로그인해야 해요.
# 새 API를 누구나 써도 되면 이유를 생각해 보고 여기에 더해요.
PUBLIC = {
    "POST /signup",
    "POST /login",
    "GET /login",
    "GET /login/{name}",
    "GET /login/{name}/callback",
    "POST /login/finish",  # 로그인 쿠키로 확인해요
    "POST /logout",  # 보낸 토큰만 끝내요
    "POST /videos/{video_id}/views",
    "GET /videos/{video_id}/reactions",
    "GET /videos/{video_id}/comments",
    "GET /channels/{channel_id}/subscription",
    "GET /lives",
    "GET /lives/{live_id}",
    "GET /lives/{live_id}/detection",  # 해설 워커가 읽어요. 비밀이 아니에요
    # 라이브 서버가 불러요. 토큰 대신 송출 키로 확인해요.
    "POST /live-hooks/auth",
    "POST /live-hooks/start",
    "POST /live-hooks/beat",
    "POST /live-hooks/end",
}


def private_routes():
    paths = app.openapi()["paths"]
    names = {
        f"{method.upper()} {path.removeprefix(API)}"
        for path, methods in paths.items()
        for method in methods
    }
    assert PUBLIC <= names  # 없어진 API는 PUBLIC에서도 지워요
    return sorted(names - PUBLIC)


def call(name, who):
    method, path = name.split()
    return client.request(method, API + re.sub(r"{\w+}", "1", path), headers=who)


@pytest.mark.parametrize("name", private_routes())
def test_login_is_required(db, name):  # noqa: F811
    assert error(call(name, {})) == (401, "login_required")
    if "/admin/" in name:
        assert error(call(name, member(1))) == (403, "forbidden")


def rows_of(db, user_id):  # noqa: F811
    """이 사람이 가진 모든 줄. user_id 칸이 있는 표를 스스로 찾아서 새 표도 봐요."""
    tables = db.execute(
        """SELECT table_name FROM information_schema.columns
           WHERE table_schema = 'public' AND column_name = 'user_id'
           ORDER BY table_name"""
    ).fetchall()
    rows = {
        table: db.execute(
            f"SELECT to_jsonb(t) FROM {table} t WHERE user_id = %s ORDER BY 1",
            [user_id],
        ).fetchall()
        for (table,) in tables
    }
    rows["videos"] = db.execute(
        """SELECT to_jsonb(v) FROM videos v JOIN channels c ON c.id = v.channel_id
           WHERE c.user_id = %s ORDER BY 1""",
        [user_id],
    ).fetchall()
    return rows


def test_others_cannot_change_mine(db, live, aws):  # noqa: F811
    owner = {"Authorization": f"Bearer {signup().json()['token']}"}
    owner_id = db.execute("SELECT max(id) FROM users").fetchone()[0]
    video_id = upload(aws, owner)
    db.execute("UPDATE videos SET status = 'review' WHERE video_id = %s", [video_id])
    save(owner, "a", 5)
    put(owner, "/videos/a/vote", {"vote": "like"})
    put(owner, "/channels/1/subscription")
    comment = client.post(
        f"{API}/videos/a/comments", json={"text": "내 댓글"}, headers=owner
    ).json()["id"]
    put(owner, f"/comments/{comment}/vote", {"vote": "like"})
    donate(owner)
    client.post(f"{API}/videos/a/reports", json={"reason": "기타"}, headers=owner)
    before = rows_of(db, owner_id)
    assert all(before.values()), before  # 모든 표에 지켜야 할 줄이 있어야 해요

    # 남이 할 수 있는 것을 모두 해 봐요. 내 번호를 함께 보내도 듣지 않아야 해요.
    other = member(1)
    fake = {"user_id": owner_id, "text": "바꿈", "title": "바꿈", "status": "published"}
    mine = f"{URL}/{video_id}"
    assert client.get(mine, headers=other).status_code == 404
    assert client.patch(mine, json=fake, headers=other).status_code == 404
    assert client.post(f"{mine}/uploaded", headers=other).status_code == 404
    assert client.post(f"{mine}/publish", headers=other).status_code == 404
    assert client.delete(mine, headers=other).status_code == 404
    path = f"{API}/comments/{comment}"
    assert client.patch(path, json=fake, headers=other).status_code == 403
    assert client.delete(path, headers=other).status_code == 403
    put(other, f"/comments/{comment}/vote", fake | {"vote": "dislike"})
    put(other, f"/comments/{comment}/vote", fake | {"vote": None})
    put(other, "/videos/a/vote", fake | {"vote": "dislike"})
    put(other, "/videos/a/vote", fake | {"vote": None})
    put(other, "/channels/1/subscription", fake)
    client.delete(f"{API}/channels/1/subscription", headers=other)
    body = fake | {"video_id": "a", "position_ms": 999}
    client.post(f"{API}/history", json=body, headers=other)
    assert history(other)[0] == [("a", 999)]
    client.delete(f"{API}/history/a", headers=other)
    client.delete(f"{API}/history", headers=other)
    for kind in ("chats", "donations"):
        body = fake | {"amount": 1000, "name": NEW["name"]}
        res = client.post(f"{API}/lives/on/{kind}", json=body, headers=other)
        assert res.json()["name"] == "회원 1"
    body = fake | {"reason": "기타", "video_id": "b"}
    client.post(f"{API}/videos/a/reports", json=body, headers=other)
    client.post(f"{API}/logout", headers=other)
    assert client.delete(f"{API}/me", headers=member(1)).status_code == 204

    assert rows_of(db, owner_id) == before


def test_extra_fields_are_ignored(db, aws):  # noqa: F811
    """관리자로 가입하거나, 내 영상의 조회수나 채널을 마음대로 바꿀 수 없어요."""
    res = signup(is_admin=True, id=1)
    assert res.json()["user"]["is_admin"] is False
    who = {"Authorization": f"Bearer {res.json()['token']}"}
    video_id = upload(aws, who)
    find = "SELECT to_jsonb(v) - 'title' FROM videos v WHERE video_id = %s"
    before = db.execute(find, [video_id]).fetchone()
    fake = {
        "title": "새 제목",
        "status": "published",
        "channel_id": 1,
        "video_id": "a",
        "view_count": 1_000_000,
        "raw_key": "raw/upload/남의_파일",
    }
    res = client.patch(f"{URL}/{video_id}", json=fake, headers=who)
    assert res.json()["title"] == "새 제목"
    assert db.execute(find, [video_id]).fetchone() == before
