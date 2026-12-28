import json
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from test_upload import aws, upload  # noqa: F401
from test_users_history import app, db, error, headers, history, save  # noqa: F401

from src.config import LoginKey, settings
from src.modules.users import social

SITE = "https://audivia.test"
AGREED = {"agreed": ["age", "service", "privacy"]}
# 각 회사가 실제로 보내는 모양이에요.
ME = {
    "kakao": {"id": 11, "kakao_account": {"profile": {"nickname": "혜"}}},
    "naver": {"resultcode": "00", "response": {"id": "aB-1", "nickname": "나"}},
    "google": {"sub": "99", "name": "Goo"},
}


@pytest.fixture
def web(db, monkeypatch):  # noqa: F811
    """회사에는 진짜로 연결하지 않아요. 쿠키는 https에서만 오가요."""
    monkeypatch.setattr(settings, "site_url", SITE)
    key = LoginKey(id="my-id", secret="my-secret")
    monkeypatch.setattr(settings, "login_keys", {name: key for name in ME})
    sent = []

    def call(url, form=None, token=""):
        sent.append((url, form, token))
        if form:
            return {"access_token": f"for-{form['code']}"}
        return next(ME[n] for n, c in social.COMPANIES.items() if c.me == url)

    monkeypatch.setattr(social, "call", call)
    browser = new_browser()
    browser.sent = sent
    return browser


def new_browser():
    return TestClient(
        app, SITE, raise_server_exceptions=False, follow_redirects=False
    )  # fmt: skip


def come_back(web, name="kakao", **changes):
    """회사 화면까지 갔다가 돌아온 결과"""
    going = web.get(f"/api/v1/login/{name}")
    state = parse_qs(urlsplit(going.headers["location"]).query)["state"][0]
    query = {"code": "abc", "state": state} | changes
    res = web.get(f"/api/v1/login/{name}/callback", params=query)
    assert res.status_code == 302
    return res.headers["location"].removeprefix(f"{SITE}/#/login?result=")


def finish(web, body=AGREED):
    return web.post("/api/v1/login/finish", json=body)


def join(web, name="kakao"):
    assert come_back(web, name) == "done"
    return {"Authorization": f"Bearer {finish(web).json()['token']}"}


@pytest.mark.parametrize(
    "name, account, nickname",
    [("kakao", "kakao:11", "혜"), ("naver", "naver:aB-1", "나"),
     ("google", "google:99", "Goo")],
)  # fmt: skip
def test_first_login_needs_consent(web, db, name, account, nickname):  # noqa: F811
    going = web.get(f"/api/v1/login/{name}").headers["location"]
    query = parse_qs(urlsplit(going).query)
    assert going.startswith(social.COMPANIES[name].authorize)
    callback = f"{SITE}/api/v1/login/{name}/callback"
    assert (query["client_id"], query["redirect_uri"]) == (["my-id"], [callback])
    assert "my-secret" not in going

    assert come_back(web, name) == "done"
    assert web.sent[0][1]["client_secret"] == "my-secret"
    assert web.sent[1][2] == "for-abc"
    assert error(finish(web, {})) == (409, "consent_required")
    assert error(finish(web, {"agreed": ["age", "service", "news"]}))[0] == 409
    assert db.execute("SELECT count(*) FROM users").fetchone() == (6,)
    res = finish(web, {"agreed": ["age", "service", "privacy", "news"]})
    user = res.json()["user"]
    assert (user["account"], user["name"]) == (account, nickname)
    assert user["is_admin"] is False
    who = {"Authorization": f"Bearer {res.json()['token']}"}
    assert save(who, "a", 5).status_code == 200
    assert db.execute("SELECT count(*) FROM consents").fetchone() == (4,)
    # 표를 다 쓰면 다시 쓸 수 없어요.
    assert error(finish(web)) == (401, "login_required")

    # 두 번째부터는 약관을 묻지 않고, 같은 계정이에요.
    assert come_back(web, name) == "done"
    again = finish(web, {}).json()
    assert again["user"]["id"] == user["id"]
    assert history({"Authorization": f"Bearer {again['token']}"})[0] == [("a", 5)]


def test_only_the_browser_that_started_can_finish(web):
    assert come_back(web, state="다른 값") == "failed"
    assert come_back(web, state="") == "failed"
    assert web.sent == []  # 회사에 묻지도 않아요
    # 남이 보낸 돌아오는 주소를 눌러도 로그인되지 않아요.
    going = web.get("/api/v1/login/kakao").headers["location"]
    state = parse_qs(urlsplit(going).query)["state"][0]
    victim = new_browser()
    url = f"/api/v1/login/kakao/callback?code=abc&state={state}"
    assert victim.get(url).headers["location"].endswith("failed")
    assert come_back(web) == "done"
    assert error(finish(victim)) == (401, "login_required")


def test_cookies_are_hidden_from_scripts(web):
    cookie = web.get("/api/v1/login/kakao").headers["set-cookie"]
    for part in ("HttpOnly", "Secure", "SameSite=lax", "Path=/api/v1/login/kakao"):
        assert part in cookie


def test_cancel_and_company_errors(web, monkeypatch):
    assert come_back(web, error="access_denied") == "cancelled"

    def broken(url, form=None, token=""):
        raise HTTPError(url, 401, "Unauthorized", {}, None)

    for call in (
        broken,
        lambda *_, **__: {"error": "x"},
        lambda *_, **__: json.loads("x"),
    ):
        monkeypatch.setattr(social, "call", call)
        assert come_back(web) == "failed"
    assert error(finish(web)) == (401, "login_required")


def test_old_ticket_is_refused(web, db):  # noqa: F811
    assert come_back(web) == "done"
    db.execute("UPDATE login_tickets SET expires_at = now()")
    assert error(finish(web)) == (401, "login_required")


def test_only_companies_with_keys(web, monkeypatch):
    assert web.get("/api/v1/login").json() == {
        "companies": ["kakao", "naver", "google"]
    }
    keys = {"google": LoginKey(id="x", secret="y")}
    monkeypatch.setattr(settings, "login_keys", keys)
    assert web.get("/api/v1/login").json() == {"companies": ["google"]}
    assert web.get("/api/v1/login/kakao").headers["location"].endswith("failed")
    assert web.get("/api/v1/login/other").status_code == 422


def test_company_account_cannot_enter_without_password(web, db):  # noqa: F811
    db.execute("INSERT INTO users (account, name) VALUES ('kim', '김')")
    res = web.post("/api/v1/login", json={"account": "kim"})
    assert error(res) == (401, "login_required")
    res = web.post("/api/v1/login", json={"account": "kakao:11"})
    assert res.status_code == 422


def test_logout_ends_only_this_token(web):
    here, there = join(web), join(web)
    assert web.post("/api/v1/logout", headers=here).status_code == 204
    assert web.get("/api/v1/history", headers=here).status_code == 401
    assert web.get("/api/v1/history", headers=there).status_code == 200
    assert web.post("/api/v1/logout").status_code == 204


def test_delete_history(web):
    me, other = join(web), join(web, "naver")
    for who in (me, other):
        for video_id in ("a", "b", "c"):
            save(who, video_id, 1)
    for _ in range(2):  # 두 번 눌러도 괜찮아요
        assert web.delete("/api/v1/history/b", headers=me).status_code == 204
    assert [v for v, _ in history(me)[0]] == ["c", "a"]
    assert web.delete("/api/v1/history", headers=me).status_code == 204
    assert history(me) == ([], None)
    assert len(history(other)[0]) == 3
    assert web.delete("/api/v1/history").status_code == 401


def test_leave_deletes_everything_of_mine(web, db, aws):  # noqa: F811
    me, other = join(web), join(web, "naver")
    for who in (me, other):
        save(who, "a", 1)
    mine, theirs = upload(aws, me), upload(aws, other)
    # 변환 중에는 기다려요.
    assert error(web.delete("/api/v1/me", headers=me)) == (409, "still_converting")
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
    assert web.delete("/api/v1/me", headers=me).status_code == 500
    assert web.get("/api/v1/history", headers=me).status_code == 200
    aws["s3"].add_response("list_objects_v2", listing, where)
    aws["s3"].add_response("delete_objects", {}, deleting)
    assert web.delete("/api/v1/me", headers=me).status_code == 204

    assert web.get("/api/v1/history", headers=me).status_code == 401
    left = db.execute(
        "SELECT video_id FROM videos WHERE raw_key IS NOT NULL"
    ).fetchall()
    assert left == [(theirs,)]
    accounts = "SELECT account FROM users WHERE account LIKE '%:%'"
    assert db.execute(accounts).fetchall() == [("naver:aB-1",)]
    assert db.execute("SELECT count(*) FROM consents").fetchone() == (3,)
    assert history(other)[0] == [("a", 1)]
    # 다시 오면 처음 온 사람이에요.
    assert come_back(web) == "done"
    assert error(finish(web, {})) == (409, "consent_required")


@pytest.mark.parametrize("who", [("demo1", ""), ("admin", "test-admin")])
def test_shared_accounts_cannot_leave(web, who):
    res = web.delete("/api/v1/me", headers=headers(*who))
    assert error(res) == (403, "forbidden")
