from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from test_comments import write
from test_reactions import me, you  # noqa: F401
from test_signup import NEW
from test_users_history import client, db, error  # noqa: F401

from src import limits
from src.modules.community import comments
from src.modules.users import router


def send(path, ip=None, **body):
    sent = {"X-Viewer-Ip": ip} if ip else {}
    return client.post(f"/api/v1/{path}", json=body, headers=sent)


def login(account, password, ip=None):
    return send("login", ip, account=account, password=password)


@pytest.mark.parametrize(
    "sent, ip",
    [
        ("1.2.3.4", "1.2.3.4"),
        ("9.9.9.9, 1.2.3.4", "1.2.3.4"),  # 앞쪽은 보낸 사람이 지어낸 값이에요
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::"),
        ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::"),
        ("1.2.3.4, 아무 글자", None),
        ("", None),
    ],
)
def test_viewer_ip(sent, ip):
    request = SimpleNamespace(headers={"x-viewer-ip": sent})
    assert limits.viewer_ip(request) == ip


def test_old_keys_are_forgotten(monkeypatch):
    monkeypatch.setattr(limits, "times", {})
    monkeypatch.setattr(limits, "MAX_KEYS", 2)
    for name in "abac":
        limits.limit((name,), 5, 60, "")
    assert list(limits.times) == [("a",), ("c",)]


@pytest.mark.parametrize("account", ["hana2027", "admin", "nobody"])
def test_sending_at_once_does_not_help(db, account):  # noqa: F811
    send("signup", **NEW)
    with ThreadPoolExecutor(20) as pool:
        tries = pool.map(lambda _: login(account, "wrong").status_code, range(30))
    assert sorted(tries) == [401] * 10 + [429] * 20


def test_others_cannot_lock_the_owner_out(db):  # noqa: F811
    send("signup", **NEW)
    bad, home = "1.1.1.1", "2.2.2.2"
    for account, password in (("hana2027", NEW["password"]), ("admin", "test-admin")):
        for _ in range(10):
            login(account, "wrong", bad)
        blocked = login(account, password, bad)
        assert error(blocked) == (429, "too_many_requests")
        assert login(account, password, home).status_code == 200


def test_many_accounts_from_one_address(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(router, "MAX_WRONG_IP", 3)
    codes = [login(f"user{n}", "wrong", "1.1.1.1").status_code for n in range(4)]
    assert codes == [401] * 3 + [429]
    assert login("user9", "wrong", "2.2.2.2").status_code == 401
    # 체험 계정은 그대로 들어와요.
    assert login("demo1", "", "1.1.1.1").status_code == 200


def test_signup_limit(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(router, "MAX_SIGNUP_IP", 2)
    codes = [
        send("signup", ip, **NEW | {"account": f"user{n}"}).status_code
        for n, ip in enumerate(["1.1.1.1", "1.1.1.1", "1.1.1.1", "2.2.2.2"])
    ]
    assert codes == [201, 201, 429, 201]
    assert db.execute("SELECT 1 FROM users WHERE account = 'user2'").fetchone() is None


def test_comment_limit(me, you, monkeypatch):  # noqa: F811
    monkeypatch.setattr(comments, "MAX_PER_MINUTE", 2)
    first = write(me, "하나").json()["id"]
    assert write(me, "답글", first).status_code == 200
    assert error(write(me, "셋")) == (429, "too_many_requests")
    assert write(you, "다른 사람").status_code == 200
