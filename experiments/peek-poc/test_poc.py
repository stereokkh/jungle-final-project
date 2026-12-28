"""모델 없이 돈다. PEEK_WEIGHTS가 있으면 진짜 모델도 확인한다."""

import http.client
import io
import json
import os
import threading
import time
from fractions import Fraction
from http.server import ThreadingHTTPServer
from pathlib import Path

import av
import numpy as np
import pytest
from PIL import Image

import server
from extract import INPUT_SIZE, Peek, extract, sample_5fps, to_model_input


class Bright:
    """밝은 프레임일수록 점수가 높은 가짜 모델."""

    def __init__(self):
        self.sizes = []

    def score(self, images):
        self.sizes.append(len(images))
        return [float(image.mean()) for image in images]


def make_video(path: Path, seconds: float, fps=10, bright=lambda t: 0, shown=lambda t: True):
    with av.open(str(path), "w") as container:
        codec_name = "libvpx-vp9" if path.suffix == ".webm" else "libx264"
        stream = container.add_stream(codec_name, rate=fps)
        codec = stream.codec_context
        codec.width, codec.height, codec.pix_fmt = 320, 180, "yuv420p"
        for i in range(round(seconds * fps)):
            if not shown(i / fps):
                continue
            image = np.full((180, 320, 3), bright(i / fps), np.uint8)
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            frame.pts, frame.time_base = i, Fraction(1, fps)
            container.mux(stream.encode(frame))
        container.mux(stream.encode())
    return path


@pytest.mark.parametrize(("fps", "expected"), [(10, 15), (30, 15), (24, 15), (2, 6)])
def test_samples_at_most_five_per_second(tmp_path, fps, expected):
    video = make_video(tmp_path / "a.mp4", 3, fps)
    with av.open(str(video)) as container:
        samples = list(sample_5fps(container))
    assert len(samples) == expected
    assert samples[0].time == 0
    assert all(0 <= s.time - s.tick / 5 < 0.2 for s in samples)


def test_picks_best_frame_of_each_interval(tmp_path):
    peaks = {1.4, 2.0, 5.8, 7.2, 9.0, 10.8, 12.4}
    # 마지막 3초 창에서는 두 장을 고르므로 1.5초씩 나뉜다
    bright = lambda t: 200 if round(t, 1) in peaks else 20  # noqa: E731
    video = make_video(tmp_path / "a.mp4", 13, bright=bright)
    scorer = Bright()
    result = extract(video, tmp_path / "frames", 2, scorer)
    assert [f["time"] for f in result["frames"]] == [1.4, 2.0, 5.8, 7.2, 9.0, 10.8, 12.4]
    assert scorer.sizes == [50, 15]  # 10초씩 끊어 넣는다
    assert result["sampled"] == 65
    assert result["duration"] == pytest.approx(13, abs=0.1)
    for frame in result["frames"]:
        full = Image.open(tmp_path / "frames" / f"{frame['name']}.jpg")
        assert full.size == (320, 180)
        assert np.asarray(full).mean() > 150  # 저장한 그림이 고른 시각의 그림이다
        assert (tmp_path / "frames" / f"{frame['name']}_s.jpg").is_file()


@pytest.mark.parametrize(("interval", "count"), [(1, 13), (2, 7), (5, 3), (10, 2)])
def test_interval_decides_count(tmp_path, interval, count):
    video = make_video(tmp_path / "a.mp4", 13)
    assert len(extract(video, tmp_path / "f", interval, Bright())["frames"]) == count


def test_even_takes_first_frame_of_each_second(tmp_path):
    video = make_video(tmp_path / "a.mp4", 12.6, bright=lambda t: int(t * 10) % 10 * 20)
    result = extract(video, tmp_path / "f", 1, None)
    assert [f["time"] for f in result["frames"]] == list(range(13))
    assert result["sampled"] == 63


def test_even_skips_empty_seconds(tmp_path):
    video = make_video(tmp_path / "a.mp4", 23, shown=lambda t: t < 2.5 or t >= 20.4)
    times = [f["time"] for f in extract(video, tmp_path / "f", 1, None)["frames"]]
    assert times == [0, 1, 2, 20.4, 21, 22]


def test_late_start_keeps_browser_time(tmp_path):
    video = make_video(tmp_path / "a.webm", 8, shown=lambda t: t >= 5)
    with av.open(str(video)) as container:
        assert container.start_time == 5 * av.time_base
    times = [f["time"] for f in extract(video, tmp_path / "f", 1, Bright())["frames"]]
    assert times == [5, 6, 7]


def test_gaps_do_not_bunch_up(tmp_path):
    video = make_video(tmp_path / "a.mp4", 31, shown=lambda t: t < 4 or t >= 19)
    times = [f["time"] for f in extract(video, tmp_path / "f", 2, Bright())["frames"]]
    assert times == [0, 2, 19, 20, 22, 24, 26, 28, 30]


def test_model_input_crops_center():
    image = Image.new("RGB", (640, 360), "red")
    image.paste("blue", (200, 0, 440, 360))
    pixels = to_model_input(image)
    assert pixels.shape == (INPUT_SIZE, INPUT_SIZE, 3)
    assert pixels[128, 128].tolist() == [0, 0, 255]
    assert to_model_input(Image.new("RGB", (100, 700))).shape == (INPUT_SIZE, INPUT_SIZE, 3)


@pytest.fixture
def site(tmp_path):
    class Handler(server.Handler):
        library = server.Library(tmp_path / "out", Bright())

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def call(method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=10)
        connection.request(method, path, body, headers or {})
        response = connection.getresponse()
        content = response.read()
        connection.close()
        return response, content

    yield call
    httpd.shutdown()
    httpd.server_close()


def wait(call, video_id):
    for _ in range(200):
        view = json.loads(call("GET", f"/api/videos/{video_id}")[1])
        if view["state"] != "running":
            return view
        time.sleep(0.05)
    raise AssertionError("끝나지 않았다")


def test_upload_to_result(site, tmp_path):
    body = make_video(tmp_path / "a.mp4", 4).read_bytes()
    headers = {"X-File-Name": "%EC%98%81%EC%83%81.mp4"}
    response, content = site("POST", "/api/videos?interval=2", body, headers)
    assert response.status == 201
    video_id = json.loads(content)["id"]
    view = wait(site, video_id)
    assert (view["state"], view["name"], len(view["frames"])) == ("done", "영상.mp4", 2)

    name = view["frames"][0]["name"]
    for suffix in ("", "_s"):
        response, content = site("GET", f"/api/videos/{video_id}/frames/{name}{suffix}.jpg")
        assert response.status == 200
        Image.open(io.BytesIO(content)).verify()

    path = f"/api/videos/{video_id}/file"
    assert site("GET", path)[1] == body
    response, content = site("GET", path, headers={"Range": "bytes=10-19"})
    assert (response.status, content) == (206, body[10:20])
    assert response.headers["Content-Range"] == f"bytes 10-19/{len(body)}"
    assert site("GET", path, headers={"Range": "bytes=-5"})[1] == body[-5:]
    assert site("GET", path, headers={"Range": f"bytes={len(body)}-"})[0].status == 416

    listed = json.loads(site("GET", "/api/videos")[1])
    assert [(v["id"], v["count"]) for v in listed] == [(video_id, 2)]


def test_upload_without_peek(site, tmp_path):
    body = make_video(tmp_path / "a.mp4", 4).read_bytes()
    _, content = site("POST", "/api/videos?interval=1&method=even", body, {"X-File-Name": "a.mp4"})
    view = wait(site, json.loads(content)["id"])
    assert (view["state"], view["method"]) == ("done", "even")
    assert [f["time"] for f in view["frames"]] == [0, 1, 2, 3]
    assert site("POST", "/api/videos?interval=1&method=x")[0].status == 400
    assert json.loads(site("GET", "/api/videos")[1])[0]["method"] == "even"


def test_bad_video_reports_and_leaves_nothing(site, tmp_path):
    _, content = site("POST", "/api/videos?interval=2", b"not a video", {"X-File-Name": "a.mp4"})
    view = wait(site, json.loads(content)["id"])
    assert (view["state"], view["error"][:3]) == ("error", "영상을")
    assert list((tmp_path / "out").iterdir()) == []


def test_rejects_bad_requests(site):
    # 본문은 보내지 않는다. 서버가 읽지 않고 끊으면 Windows에서 답을 못 받을 때가 있다
    def post(interval, size="1", name="a.mp4", **headers):
        headers |= {"X-File-Name": name, "Content-Length": size}
        return site("POST", f"/api/videos?interval={interval}", headers=headers)[0].status

    assert post(2, name="a.exe") == 400
    assert post(3) == 400
    assert post(2, size="0") == 400
    assert post(2, size=str(5 << 30)) == 400
    assert post(2, Origin="http://evil.test") == 403
    assert site("GET", "/api/videos", headers={"Host": "evil.test"})[0].status == 403
    assert site("GET", "/api/videos/0123456789abcdef")[0].status == 404
    assert site("GET", "/api/videos/0123456789abcdef/frames/../../x")[0].status == 404


def test_second_server_on_same_port_is_refused():
    with server.Server(("127.0.0.1", 0), server.Handler) as first:
        with pytest.raises(OSError):
            server.Server(first.server_address, server.Handler)


@pytest.mark.skipif("PEEK_WEIGHTS" not in os.environ, reason="가중치 폴더가 없다")
def test_real_model():
    images = list(np.random.default_rng(0).integers(0, 256, (50, 256, 256, 3), np.uint8))
    peek = Peek(Path(os.environ["PEEK_WEIGHTS"]))
    scores = peek.score(images)
    assert len(scores) == 50
    assert np.isfinite(scores).all()
    assert np.std(scores) > 0
