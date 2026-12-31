import io
import itertools

import av
import numpy as np
import pytest

from src.modules.live import replay_file
from src.modules.sound.sources import REPLAYS, allowed

LONG, FIRST = 2, 100  # 조각의 길이(초), 방송이 시작한 때(초)


def piece(n):
    """n번째 조각. 1초에서 1.5초까지만 소리가 나요."""
    out, at = io.BytesIO(), FIRST + n * LONG
    with av.open(out, "w", "mpegts") as file:
        video = file.add_stream("mpeg2video", 25)
        picture = video.codec_context
        picture.width, picture.height, picture.pix_fmt = 320, 240, "yuv420p"
        sound = file.add_stream("aac", 48000, layout="mono")
        for k in range(LONG * 25):
            blue = np.full((240, 320, 3), (0, 0, 255), np.uint8)
            frame = av.VideoFrame.from_ndarray(blue, "rgb24")
            frame.pts, frame.time_base = at * 25 + k, video.codec_context.time_base
            file.mux(video.encode(frame))
        file.mux(video.encode(None))
        t = np.arange(LONG * 48000) / 48000
        x = np.where((t >= 1) & (t < 1.5), np.sin(t * 6000) * 0.5, 0).astype("f4")
        for a in range(0, len(x), 1024):
            frame = av.AudioFrame.from_ndarray(x[None, a : a + 1024], "fltp", "mono")
            frame.sample_rate, frame.pts = 48000, at * 48000 + a
            file.mux(sound.encode(frame))
        file.mux(sound.encode(None))
    return out.getvalue()


@pytest.mark.parametrize("lost, begins", [(1, [1, 5, 7]), (0, [3, 5, 7])])
def test_join_keeps_time(tmp_path, lost, begins):
    gap = "#EXT-X-GAP\n"
    names = [f"{gap if n == lost else ''}#EXTINF:2.000,\n{n:06}.ts" for n in range(4)]
    files = {f"https://cdn/v/{n:06}.ts": piece(n) for n in range(4) if n != lost}
    files["https://cdn/v/index.m3u8"] = "\n".join(["#EXTM3U", *names]).encode()
    replay_file.join(
        "https://cdn/v/index.m3u8", tmp_path / "v.mp4", get=files.__getitem__
    )

    with av.open(str(tmp_path / "v.mp4")) as box:
        x = np.concatenate([f.to_ndarray()[0] for f in box.decode(audio=0)])
    with av.open(str(tmp_path / "v.mp4")) as box:
        shown = [f.time for f in box.decode(video=0)]
    assert len(x) == 8 * replay_file.RATE
    # 0.1초마다 소리가 났는지 봐요.
    # 빠진 조각은 조용하고 뒤가 당겨지지 않아요.
    loud = [bool(np.abs(x[a : a + 1600]).max() > 4000) for a in range(0, len(x), 1600)]
    on = [k for k, _ in enumerate(loud) if loud[k] and not loud[k - 1]]
    assert [round(k / 10) for k in on] == begins, on
    assert shown[0] < (0.1 if lost else 2.1) and 7.8 < shown[-1] < 8.1
    assert all(b > a for a, b in itertools.pairwise(shown))


def test_replays_are_off_until_decided():
    assert not REPLAYS
    assert "lives" not in allowed(False) and "lives" in allowed(True)
