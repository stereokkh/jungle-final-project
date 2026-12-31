import pytest
from test_live_studio import API, hook, host, studio  # noqa: F401
from test_replay import PLAYLIST, piece, s3  # noqa: F401
from test_users_history import client, db  # noqa: F401

from src.modules.live import thumbnail


@pytest.fixture
def live_id(host, s3, monkeypatch):  # noqa: F811
    monkeypatch.setattr(thumbnail, "aws", lambda _: s3)
    monkeypatch.setattr(thumbnail, "shots", {})
    key = studio(host)["stream_key"]
    live_id = hook("start", key=key).json()["live_id"]
    folder = f"hls/live/{live_id}"
    s3.files[f"{folder}/000002.ts"] = piece()  # 마지막 조각만 있으면 돼요
    s3.files[f"{folder}/index.m3u8"] = PLAYLIST.replace("#EXT-X-ENDLIST\n", "").encode()
    hook("beat", key=key, live_id=live_id, shown=True)
    yield live_id
    hook("end", key=key, live_id=live_id)
    thumbnail.check(9999)
    assert not thumbnail.shots  # 끝난 방송은 잊어요


def shown(live_id):
    [live] = client.get(f"{API}/lives").json()["items"]
    assert live["live_id"] == live_id
    return live["thumbnail_url"]


def test_new_picture_every_five_minutes(live_id, s3):  # noqa: F811
    folder = f"hls/live/{live_id}"
    assert shown(live_id) is None
    thumbnail.check(1000)
    assert shown(live_id) == f"https://cdn/{folder}/thumb-1000.jpg"
    assert s3.files[f"{folder}/thumb-1000.jpg"].startswith(b"\xff\xd8")
    thumbnail.check(1299)
    assert shown(live_id).endswith("thumb-1000.jpg")
    thumbnail.check(1300)
    assert shown(live_id).endswith("thumb-1300.jpg")


def test_old_picture_stays_when_it_fails(live_id, s3):  # noqa: F811
    thumbnail.check(1000)
    broken = s3.files.pop(f"hls/live/{live_id}/000002.ts")
    thumbnail.check(1300)
    assert shown(live_id).endswith("thumb-1000.jpg")
    s3.files[f"hls/live/{live_id}/000002.ts"] = broken
    thumbnail.check(1330)  # 5분을 더 기다리지 않고 다시 찍어요
    assert shown(live_id).endswith("thumb-1330.jpg")
