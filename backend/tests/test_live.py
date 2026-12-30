import pytest
from starlette.websockets import WebSocketDisconnect
from test_reactions import API, me, you  # noqa: F401
from test_users_history import client, db, error  # noqa: F401

from src.modules.live import rooms
from src.modules.live.words import has_blocked_word


@pytest.fixture
def live(db):  # noqa: F811
    db.execute(
        """INSERT INTO lives (live_id, title, channel_id, category, ended_at) VALUES
           ('on', '김장', 1, '요리', NULL), ('other', '산책', 1, '여행', NULL),
           ('off', '끝난 방송', 1, '요리', now())"""
    )
    with client:  # 보내기와 WebSocket이 진짜 서버처럼 한 이벤트 루프에서 돌아요
        yield


def send(who, text, live_id="on"):
    return client.post(f"{API}/lives/{live_id}/chats", json={"text": text}, headers=who)


def watch(live_id="on"):
    return client.websocket_connect(f"{API}/lives/{live_id}/chat")


def test_two_viewers_see_each_other_and_it_is_saved(live, me, you):  # noqa: F811
    with watch() as first, watch() as second, watch("other") as other:
        for viewer in (first, second, other):
            assert viewer.receive_json() == {"type": "recent", "items": []}
        assert client.get(f"{API}/lives/on").json()["viewer_count"] == 2
        for who, name in [(me, "체험 1"), (you, "체험 2")]:
            sent = send(who, f" {name}입니다 ").json()
            assert (sent["name"], sent["text"]) == (name, f"{name}입니다")
            for viewer in (first, second):
                assert viewer.receive_json() == {"type": "chat", "item": sent}
        only = send(me, "산책 좋아요", "other").json()
        assert other.receive_json()["item"] == only
    assert not rooms.rooms
    with watch() as late:  # 나중에 들어와도 지난 채팅이 보여요
        texts = [chat["text"] for chat in late.receive_json()["items"]]
        assert texts == ["체험 1입니다", "체험 2입니다"]


def test_only_the_last_chats_come_first(live, me):  # noqa: F811
    for n in range(52):
        send(me, f"글 {n}")
    with watch() as viewer:
        items = viewer.receive_json()["items"]
    assert (len(items), items[0]["text"], items[-1]["text"]) == (50, "글 2", "글 51")


def test_blocked_word_is_not_saved(live, me, db):  # noqa: F811
    assert error(send(me, "야 이 시.발")) == (400, "blocked_word")
    assert db.execute("SELECT count(*) FROM live_chats").fetchone() == (0,)


@pytest.mark.parametrize("text", ["", " \n ", "가" * 201, "가\0나"])
def test_bad_text(live, me, text):  # noqa: F811
    assert error(send(me, text)) == (422, "invalid_request")


def test_login_and_a_running_live_are_needed(live, me):  # noqa: F811
    assert error(send({}, "안녕")) == (401, "login_required")
    for live_id in ("off", "none", "%00"):
        assert error(send(me, "안녕", live_id)) == (404, "live_not_found")
        assert error(client.get(f"{API}/lives/{live_id}")) == (404, "live_not_found")
        with pytest.raises(WebSocketDisconnect), watch(live_id):
            pass


def test_list_shows_running_lives(live):
    items = client.get(f"{API}/lives").json()["items"]
    assert {item["live_id"] for item in items} == {"on", "other"}
    on = next(item for item in items if item["live_id"] == "on")
    assert on["playback_url"].endswith("/hls/live/on/index.m3u8")
    assert (on["channel"], on["viewer_count"]) == ({"name": "집밥"}, 0)


def test_slow_viewer_is_let_go():
    queue = rooms.join("slow")
    for n in range(rooms.WAITING + 1):
        rooms.send("slow", n, "글")
    assert queue.get_nowait() is None and queue.empty()
    rooms.leave("slow", queue)


@pytest.mark.parametrize(
    "text", ["시발", "시 발놈 ㅅㅂ", "시.발", "시1발", "ｆｕｃｋ", "병-신", "FUCK"]
)
def test_blocked(text):
    assert has_blocked_word(text)


@pytest.mark.parametrize(
    "text",
    [
        "양념을 다시 발라 주세요",
        "다시발라 주세요",
        "시발점",
        "사장님 안녕하세요",
        "12시 발표",
    ],
)
def test_allowed(text):
    assert not has_blocked_word(text)
