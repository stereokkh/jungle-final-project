import pytest
from test_upload import aws, upload  # noqa: F401
from test_users_history import (  # noqa: F401
    client,
    db,
    error,
    headers,
    history,
    login,
    save,
)

from src.modules.users import router

NEW = {
    "account": "hana2027",
    "password": "correct horse",
    "name": " 하나 ",
    "agreed": ["age", "service", "privacy"],
}


@pytest.fixture(autouse=True)
def forget_wrong_passwords():
    router.wrong.clear()


def signup(**changes):
    return client.post("/api/v1/signup", json=NEW | changes)


def join(account="hana2027"):
    return {"Authorization": f"Bearer {signup(account=account).json()['token']}"}


def test_signup_then_login(db):  # noqa: F811
    res = signup()
    assert (res.status_code, res.headers["cache-control"]) == (201, "no-store")
    user = res.json()["user"]
    assert (user["account"], user["name"]) == ("hana2027", "하나")
    assert set(user) == {"id", "account", "name", "is_admin"}
    assert user["is_admin"] is False
    # 가입하면 바로 로그인돼 있어요.
    who = {"Authorization": f"Bearer {res.json()['token']}"}
    assert save(who, "a", 5).status_code == 200
    assert history(headers("hana2027", NEW["password"]))[0] == [("a", 5)]
    terms = db.execute("SELECT array_agg(term ORDER BY term) FROM consents").fetchone()
    assert terms == (["age", "privacy", "service"],)


def test_password_is_required_and_not_stored(db):  # noqa: F811
    signup()
    signup(account="other1")
    for bad in ("", "Correct horse", "correct horse "):
        assert error(login("hana2027", bad)) == (401, "login_required")
    rows = db.execute("SELECT password_hash FROM users WHERE password_hash <> ''")
    first, second = [row[0] for row in rows]
    assert "correct" not in first and first != second  # 같은 비밀번호도 다르게 저장돼요


@pytest.mark.parametrize("account", ["hana2027", "demo1", "demo99", "admin", "admin2"])
def test_taken_accounts(db, account):  # noqa: F811
    signup()
    res = signup(account=account, password="another one")
    assert error(res) == (409, "account_taken")
    assert login("hana2027", NEW["password"]).status_code == 200


@pytest.mark.parametrize(
    "field, value",
    [
        ("account", "abc"),
        ("account", "Hana2027"),
        ("account", "하나2027"),
        ("password", "7 chars"),
        ("password", "x" * 101),
        ("name", "  "),
        ("name", "가" * 21),
        ("name", "a\0"),
        ("agreed", ["age", "other"]),
    ],
)
def test_wrong_values(db, field, value):  # noqa: F811
    res = signup(**{field: value})
    assert error(res) == (422, "invalid_request")
    assert res.json()["error"]["fields"][0]["field"].startswith(field)


def test_consent_is_required(db):  # noqa: F811
    res = signup(agreed=["age", "service", "news"])
    assert error(res) == (400, "consent_required")
    assert db.execute("SELECT count(*) FROM users").fetchone() == (6,)


def test_too_many_wrong_passwords(db, monkeypatch):  # noqa: F811
    signup()
    signup(account="other1")
    for _ in range(9):
        login("hana2027", "wrong")
    # 맞으면 처음부터 다시 세요.
    assert login("hana2027", NEW["password"]).status_code == 200
    codes = [login("hana2027", "wrong").status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]
    # 맞는 비밀번호도 기다려야 하고, 다른 사람은 괜찮아요.
    res = login("hana2027", NEW["password"])
    assert error(res) == (429, "too_many_requests")
    assert login("other1", NEW["password"]).status_code == 200
    monkeypatch.setattr(router, "WRONG_SECONDS", 0)
    assert login("hana2027", NEW["password"]).status_code == 200


def test_logout_ends_only_this_token(db):  # noqa: F811
    here, there = join(), headers("hana2027", NEW["password"])
    assert client.post("/api/v1/logout", headers=here).status_code == 204
    assert client.get("/api/v1/history", headers=here).status_code == 401
    assert client.get("/api/v1/history", headers=there).status_code == 200
    assert client.post("/api/v1/logout").status_code == 204


def test_delete_history(db):  # noqa: F811
    me, other = join(), join("other1")
    for who in (me, other):
        for video_id in ("a", "b", "c"):
            save(who, video_id, 1)
    for _ in range(2):  # 두 번 눌러도 괜찮아요
        assert client.delete("/api/v1/history/b", headers=me).status_code == 204
    assert [v for v, _ in history(me)[0]] == ["c", "a"]
    assert client.delete("/api/v1/history", headers=me).status_code == 204
    assert history(me) == ([], None)
    assert len(history(other)[0]) == 3
    assert client.delete("/api/v1/history").status_code == 401


def test_leave_deletes_everything_of_mine(db, aws):  # noqa: F811
    me, other = join(), join("other1")
    for who in (me, other):
        save(who, "a", 1)
    mine, theirs = upload(aws, me), upload(aws, other)
    # 변환 중에는 기다려요.
    assert error(client.delete("/api/v1/me", headers=me)) == (409, "still_converting")
    db.execute("UPDATE videos SET status = 'review' WHERE video_id = %s", [mine])

    files = [f"hls/{mine}/index.m3u8", f"hls/{mine}/index_360p.m3u8"]
    listing = {"Contents": [{"Key": key} for key in files]}
    where = {"Bucket": "bucket", "Prefix": f"hls/{mine}/"}
    keys = [{"Key": key} for key in [f"raw/upload/{mine}", *files]]
    deleting = {"Bucket": "bucket", "Delete": {"Objects": keys, "Quiet": True}}
    # 파일을 못 지우면 계정도 그대로예요.
    problem = {"Errors": [{"Key": files[0], "Code": "AccessDenied"}]}
    aws["s3"].add_response("list_objects_v2", listing, where)
    aws["s3"].add_response("delete_objects", problem, deleting)
    assert client.delete("/api/v1/me", headers=me).status_code == 500
    assert client.get("/api/v1/history", headers=me).status_code == 200
    aws["s3"].add_response("list_objects_v2", listing, where)
    aws["s3"].add_response("delete_objects", {}, deleting)
    assert client.delete("/api/v1/me", headers=me).status_code == 204

    assert client.get("/api/v1/history", headers=me).status_code == 401
    left = db.execute(
        "SELECT video_id FROM videos WHERE raw_key IS NOT NULL"
    ).fetchall()
    assert left == [(theirs,)]
    accounts = "SELECT account FROM users WHERE password_hash IS NOT NULL"
    assert db.execute(accounts).fetchall() == [("other1",)]
    assert db.execute("SELECT count(*) FROM consents").fetchone() == (3,)
    assert history(other)[0] == [("a", 1)]
    # 지운 아이디로는 로그인할 수 없고, 다시 가입하면 기록이 비어 있어요.
    assert error(login("hana2027", NEW["password"])) == (401, "login_required")
    assert history(join())[0] == []


@pytest.mark.parametrize("who", [("demo1", ""), ("admin", "test-admin")])
def test_shared_accounts_cannot_leave(db, who):  # noqa: F811
    res = client.delete("/api/v1/me", headers=headers(*who))
    assert error(res) == (403, "forbidden")
