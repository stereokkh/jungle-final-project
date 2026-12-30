import pytest
from test_users_history import client, db, error, headers  # noqa: F401

API = "/api/v1"
STUDIO = f"{API}/studio/live"


@pytest.fixture
def host(db):  # noqa: F811
    return headers("admin", "test-admin")


def hook(name, **body):
    return client.post(f"{API}/live-hooks/{name}", json=body)


def studio(host, **changes):
    return client.patch(STUDIO, json=changes, headers=host).json()


def listed():
    return [live["live_id"] for live in client.get(f"{API}/lives").json()["items"]]


def allowed(key, action="publish"):
    return hook("auth", action=action, path=f"live/{key}", ip="1.1.1.1").status_code


def test_live_appears_and_ends_by_itself(host):
    mine = client.get(STUDIO, headers=host).json()
    assert (mine["title"], mine["state"]) == ("관리자의 방송", "off")
    assert client.get(STUDIO, headers=host).json() == mine  # 키는 열 때마다 같아요
    key = studio(host, title="함께 김장", category="요리")["stream_key"]
    assert key == mine["stream_key"] and allowed(key) == 204

    live_id = hook("start", key=key).json()["live_id"]
    assert key not in live_id
    assert hook("start", key=key).json()["live_id"] == live_id  # 두 서버가 같이 물어요
    hook("beat", key=key, live_id=live_id, shown=False)
    assert studio(host)["state"] == "preparing" and listed() == []

    hook("beat", key=key, live_id=live_id, shown=True)
    hook("beat", key=key, live_id=live_id, shown=False)  # 다른 서버는 아직 몰라요
    assert studio(host)["state"] == "on" and listed() == [live_id]
    assert studio(host, title="김장 끝내기")["live"]["title"] == "김장 끝내기"
    shown = client.get(f"{API}/lives/{live_id}")
    assert (shown.json()["title"], shown.json()["category"]) == ("김장 끝내기", "요리")
    assert key not in shown.text

    assert [hook("end", key=key, live_id=live_id).status_code] * 2 == [204, 204]
    assert studio(host)["state"] == "off" and listed() == []
    assert hook("start", key=key).json()["live_id"] != live_id  # 새 방송은 새 번호


def test_silent_live_disappears(host, db):  # noqa: F811
    key = studio(host)["stream_key"]
    live_id = hook("start", key=key).json()["live_id"]
    hook("beat", key=key, live_id=live_id, shown=True)
    db.execute("UPDATE lives SET last_seen_at = now() - interval '3 minutes'")
    assert studio(host)["state"] == "off" and listed() == []
    hook("beat", key=key, live_id=live_id, shown=True)  # API만 잠깐 멈췄던 거예요
    assert listed() == [live_id]
    db.execute("UPDATE lives SET last_seen_at = now() - interval '3 minutes'")
    assert hook("start", key=key).json()["live_id"] != live_id
    query = "SELECT ended_at = last_seen_at FROM lives WHERE live_id = %s"
    assert db.execute(query, [live_id]).fetchone() == (True,)


def test_new_key_stops_the_old_one(host):
    old = studio(host)["stream_key"]
    live_id = hook("start", key=old).json()["live_id"]
    hook("beat", key=old, live_id=live_id, shown=True)
    new = client.post(f"{STUDIO}/key", headers=host).json()
    assert new["stream_key"] != old and new["state"] == "off" and listed() == []
    assert (allowed(old), allowed(new["stream_key"])) == (403, 204)
    for name in ("start", "beat", "end"):
        answer = hook(name, key=old, live_id=live_id, shown=True)
        assert error(answer) == (403, "forbidden")


def test_key_only_works_on_its_own_live(host, db):  # noqa: F811
    db.execute(
        """INSERT INTO lives (live_id, title, channel_id, category)
           VALUES ('other', '남의 방송', 1, '요리')"""
    )
    key = studio(host, title="내 방송")["stream_key"]
    hook("end", key=key, live_id="other")
    assert listed() == ["other"]  # 직접 넣은 방송은 바로 보이고 저절로 끝나지 않아요


def test_who_can_stream(host):
    key = studio(host)["stream_key"]
    assert allowed(key, "read") == 403
    for bad in ("0" * 32, "", "../live", f"{key}/a", "가"):
        assert allowed(bad) == 403
    assert error(client.get(STUDIO)) == (401, "login_required")
    for call in (client.get(STUDIO, headers=headers("demo1")),
                 client.post(f"{STUDIO}/key", headers=headers("demo1"))):  # fmt: skip
        assert error(call) == (403, "forbidden")


@pytest.mark.parametrize(
    "changes", [{"title": " "}, {"category": "없음"}, {"title": None}]
)
def test_bad_settings(host, changes):
    answer = client.patch(STUDIO, json=changes, headers=host)
    assert error(answer) == (422, "invalid_request")


def test_leaving_removes_lives(host, db):  # noqa: F811
    key = studio(host)["stream_key"]
    hook("start", key=key)
    # 관리자는 탈퇴할 수 없어서 보통 이용자로 바꿔요.
    db.execute(
        "UPDATE users SET account = 'u1', is_admin = false WHERE account = 'admin'"
    )
    assert client.delete(f"{API}/me", headers=host).status_code == 204
    assert db.execute("SELECT count(*) FROM lives").fetchone() == (0,)
    assert allowed(key) == 403
