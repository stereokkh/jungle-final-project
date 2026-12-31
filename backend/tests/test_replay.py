import io

import av
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_live_studio import API, hook, host, studio  # noqa: F401
from test_users_history import client, db, error  # noqa: F401

from src.api import api
from src.config import settings
from src.errors import add_error_handlers
from src.modules.live import replay

app = FastAPI()
add_error_handlers(app)
app.include_router(api)
viewer = TestClient(app)  # 로그인하지 않은 시청자


def piece():
    """진짜 방송 조각처럼 화면과 소리가 든 짧은 MPEG-TS."""
    out = io.BytesIO()
    with av.open(out, "w", "mpegts") as file:
        video = file.add_stream("mpeg2video", 30)
        picture = video.codec_context
        picture.width, picture.height, picture.pix_fmt = 1280, 720, "yuv420p"
        sound = file.add_stream("aac", 48000)
        blue = np.full((720, 1280, 3), (0, 0, 255), np.uint8)
        frame = av.VideoFrame.from_ndarray(blue, "rgb24")
        file.mux(video.encode(frame) + video.encode(None))
        quiet = np.zeros((1, 1024), np.float32)
        frame = av.AudioFrame.from_ndarray(quiet, "fltp", "mono")
        frame.sample_rate = 48000
        file.mux(sound.encode(frame) + sound.encode(None))
    return out.getvalue()


PLAYLIST = """#EXTM3U
#EXT-X-TARGETDURATION:2
#EXTINF:2.000,
000000.ts
#EXT-X-GAP
#EXTINF:2.000,
000001.ts
#EXT-X-DISCONTINUITY
#EXTINF:1.500,
000002.ts
#EXT-X-ENDLIST
"""


class FakeS3:
    def __init__(self):
        self.files, self.down = {}, False

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.files[Key])}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.files[Key] = Body

    def copy_object(self, Bucket, Key, CopySource):
        if self.down:
            raise OSError
        self.files[Key] = self.files[CopySource["Key"]]


@pytest.fixture
def s3(monkeypatch):
    fake = FakeS3()
    monkeypatch.setattr(replay, "aws", lambda _: fake)
    monkeypatch.setattr(settings, "media_url", "https://cdn")
    return fake


def broadcast(host, s3, shown=True):  # noqa: F811
    key = studio(host, title="김장", category="요리")["stream_key"]
    live_id = hook("start", key=key).json()["live_id"]
    folder = f"hls/live/{live_id}"
    s3.files |= {f"{folder}/00000{n}.ts": piece() for n in (0, 2)}
    s3.files[f"{folder}/index.m3u8"] = PLAYLIST.encode()
    hook("beat", key=key, live_id=live_id, shown=shown)
    hook("end", key=key, live_id=live_id)
    return "v" + live_id[1:]


def watch(video_id):
    return viewer.get(f"{API}/videos/{video_id}")


def test_ended_live_becomes_a_video(host, s3):  # noqa: F811
    video_id = broadcast(host, s3)
    assert watch(video_id).status_code == 404
    s3.down = True
    replay.check()  # 실패하면 다음에 다시 해요
    assert watch(video_id).status_code == 404
    s3.down = False
    replay.check()
    replay.check()
    video = watch(video_id).json()
    assert (video["title"], video["category"]) == ("김장", "요리")
    assert (video["duration_ms"], video["has_audio"]) == (5500, True)
    folder = f"hls/{video_id}/"
    saved = {k.removeprefix(folder) for k in s3.files if k.startswith(folder)}
    assert saved == {"000000.ts", "000002.ts", "index.m3u8", "thumb.jpg"}
    assert video["playback_url"] == f"https://cdn/hls/{video_id}/index.m3u8"
    with av.open(io.BytesIO(s3.files[f"{folder}thumb.jpg"])) as thumb:
        picture = thumb.streams.video[0].codec_context
        assert (picture.width, picture.height) == (640, 360)


@pytest.mark.parametrize("on", [False, True])
def test_captions_only_after_the_team_decides(host, s3, db, monkeypatch, on):  # noqa: F811
    monkeypatch.setattr(replay, "REPLAYS", on)
    video_id = broadcast(host, s3)
    replay.check()
    query = "SELECT status FROM ai_jobs WHERE video_id = %s AND type = 'captions'"
    jobs = db.execute(query, [video_id]).fetchall()
    assert len(jobs) == on


def test_replay_can_be_turned_off(host, s3):  # noqa: F811
    studio(host, save_replay=False)
    video_id = broadcast(host, s3)
    replay.check()
    assert watch(video_id).status_code == 404


def test_unseen_live_is_not_saved(host, s3):  # noqa: F811
    video_id = broadcast(host, s3, shown=False)  # 잘못 눌러 몇 초만 보낸 방송
    replay.check()
    assert watch(video_id).status_code == 404


def test_cannot_leave_while_copying(host, s3, db):  # noqa: F811
    broadcast(host, s3)
    # 관리자는 탈퇴할 수 없어서 보통 이용자로 바꿔요.
    db.execute(
        "UPDATE users SET account = 'u1', is_admin = false WHERE account = 'admin'"
    )
    left = client.delete(f"{API}/me", headers=host)
    assert error(left) == (409, "still_converting")


def test_running_live_is_not_saved():
    with pytest.raises(ValueError):
        replay.read_playlist(PLAYLIST.replace("#EXT-X-ENDLIST\n", ""))
