"""가짜 특징 추출기로 고르는 규칙과 영상 처리를 확인한다.

진짜 모델까지 확인하려면 환경변수 MOBILECLIP2_MODEL_PATH에 가중치 경로를 넣는다.
"""

import os
from fractions import Fraction

import av
import numpy as np
import pytest

import adaptive_frame_selector as module
from adaptive_frame_selector import (
    MODEL_PATH_ENV,
    AdaptiveFrameSelector,
    AdaptiveRate,
    sample_frames,
    to_model_input,
)

W, H = 64, 48


class FakeEncoder:
    """화면 밝기를 각도로 바꾼 2차원 벡터를 쓴다. 밝기가 같으면 거리는 0이다."""

    def __init__(self):
        self.batches = []

    def encode(self, images):
        self.batches.append(len(images))
        angle = np.array([image.mean() / 255 * np.pi / 2 for image in images])
        return np.stack([np.cos(angle), np.sin(angle)], axis=1)


def write_video(path, times, brightness=lambda t: 100):
    """times(초)에 맞춰 프레임을 넣는다. 간격이 달라도 된다(VFR)."""
    with av.open(str(path), "w") as out:
        stream = out.add_stream("mpeg4", rate=30)
        codec = stream.codec_context
        codec.width, codec.height, codec.pix_fmt = W, H, "yuv420p"
        stream.time_base = codec.time_base = Fraction(1, 1000)
        for t in times:
            image = np.full((H, W, 3), brightness(t), np.uint8)
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            frame.pts, frame.time_base = round(t * 1000), Fraction(1, 1000)
            out.mux(stream.encode(frame))
        out.mux(stream.encode())
    return path


def step_brightness(t):
    return int(t) * 25  # 1초마다 밝아진다


def unit_vectors(n, step, seed=0):
    rng = np.random.default_rng(seed)
    vectors = np.cumsum(rng.normal(size=(n, 512)) * step, axis=0) + 1
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


# 고르는 규칙


def test_still_video_is_1_5_fps_and_moving_video_is_2_fps():
    still, moving = AdaptiveRate(), AdaptiveRate()
    a, b = np.eye(2)
    picked_still = [still.select(a) for _ in range(501)]
    picked_moving = [moving.select(b if i % 2 else a) for i in range(501)]
    assert sum(picked_still) == 1 + 150  # 100초
    assert 1 + 199 <= sum(picked_moving) <= 1 + 200


@pytest.mark.parametrize(("change", "added"), [(0.029, 0.3), (0.031, 0.4)])
def test_average_change_decides_fps(change, added):
    rate = AdaptiveRate()
    rate.select(np.array([1.0, 0.0]))
    rate.changes.extend([change] * 5)
    rate.select(np.array([1 - change, 0.0]))
    assert rate.accumulator == pytest.approx(added)


@pytest.mark.parametrize("step", [0.01, 0.03, 0.05, 0.2])
def test_matches_reference_algorithm(step):
    """실험 코드(grid34)처럼 전체 거리표로 계산한 결과와 같아야 한다."""
    vectors = unit_vectors(600, step)
    distance = np.maximum(0, 1 - vectors @ vectors.T)
    np.fill_diagonal(distance, 0)
    expected, changes, last, accumulator = [0], [0.0], 0, 0.0
    for i in range(1, len(vectors)):
        changes.append(distance[i, last])
        accumulator += (1.5 if np.mean(changes[-5:]) < 0.03 else 2) / 5
        if accumulator >= 1 - 1e-10:
            accumulator -= 1
            last = i
            expected.append(i)

    rate = AdaptiveRate()
    assert [i for i, v in enumerate(vectors) if rate.select(v)] == expected


def test_long_gap_does_not_cause_burst():
    rate = AdaptiveRate()
    vector = np.array([1.0, 0.0])
    rate.select(vector)
    assert rate.select(vector, ticks=50)
    assert not rate.select(vector)


# 시간 기준 샘플링


@pytest.mark.parametrize("fps", [5, 12, 23.976, 25, 30, 60])
def test_samples_5_per_second_at_any_fps(tmp_path, fps):
    path = write_video(tmp_path / "v.mp4", np.arange(int(fps * 4)) / fps)
    samples = list(sample_frames(path))
    assert len(samples) == 20
    assert all(
        0 <= s.timestamp - i / 5 < 1 / fps + 0.002 for i, s in enumerate(samples)
    )
    assert all(
        s.timestamp == pytest.approx(s.frame_index / fps, abs=0.002) for s in samples
    )


def test_variable_frame_rate_uses_pts(tmp_path):
    """처음 2초는 30fps, 다음 2초는 10fps다. 프레임 번호로 시각을 계산하면 틀린다."""
    times = [i / 30 for i in range(60)] + [2 + i / 10 for i in range(20)]
    samples = list(sample_frames(write_video(tmp_path / "v.mkv", times)))
    assert len(samples) == 20
    assert all(
        s.timestamp == pytest.approx(times[s.frame_index], abs=0.002) for s in samples
    )


def test_gap_and_slow_video_keep_minimum_rate(tmp_path):
    """2.5fps 영상은 프레임이 부족해도 지난 시간만큼 누적해 1.5fps를 지킨다."""
    path = write_video(tmp_path / "v.mkv", np.arange(100) * 0.4)
    selector = AdaptiveFrameSelector(encoder=FakeEncoder())
    frames = list(selector.extract(path))
    assert len(frames) == pytest.approx(40 * 1.5, abs=1)
    assert len({f.frame_index for f in frames}) == len(frames)


def test_rotated_video_is_upright(tmp_path):
    path = write_video(tmp_path / "v.mp4", np.arange(10) / 10)
    data = bytearray(path.read_bytes())
    matrix = data.index(b"tkhd") + 4 + 40  # 버전 0 tkhd에서 회전 행렬이 있는 곳
    one = 1 << 16
    values = [0, one, 0, -one, 0, 0, 0, 0, 1 << 30]
    data[matrix : matrix + 36] = b"".join(
        v.to_bytes(4, "big", signed=True) for v in values
    )
    path.write_bytes(data)
    assert next(sample_frames(path)).image.shape == (W, H, 3)


# 영상 전체 처리


def test_extract_returns_original_frames(tmp_path):
    path = write_video(tmp_path / "한글 이름.mp4", np.arange(300) / 30, step_brightness)
    frames = list(AdaptiveFrameSelector(encoder=FakeEncoder()).extract(str(path)))
    assert (frames[0].timestamp, frames[0].frame_index) == (0, 0)
    assert 15 <= len(frames) <= 20
    for frame in frames:
        assert frame.image.shape == (H, W, 3) and frame.image.dtype == np.uint8
        assert frame.timestamp == pytest.approx(frame.frame_index / 30, abs=0.002)
        assert frame.image.mean() == pytest.approx(
            step_brightness(frame.timestamp + 1e-3), abs=4
        )


def test_batch_size_does_not_change_result(tmp_path):
    path = write_video(tmp_path / "v.mp4", np.arange(300) / 30, lambda t: int(t * 20))
    results = []
    for size in (1, 7, 100):
        encoder = FakeEncoder()
        selector = AdaptiveFrameSelector(encoder=encoder, batch_size=size)
        results.append([f.frame_index for f in selector.extract(path)])
        assert max(encoder.batches) <= size
    assert results[0] == results[1] == results[2]


def test_reuse_starts_fresh_for_each_video(tmp_path):
    path = write_video(tmp_path / "v.mp4", np.arange(90) / 30)
    selector = AdaptiveFrameSelector(encoder=FakeEncoder())
    first, second = ([f.frame_index for f in selector.extract(path)] for _ in range(2))
    assert first == second


def test_reads_video_lazily(tmp_path, monkeypatch):
    path = write_video(tmp_path / "v.mp4", np.arange(300) / 30)
    read = []

    def spy(video_path):
        for sample in sample_frames(video_path):
            read.append(sample.frame_index)
            yield sample

    monkeypatch.setattr(module, "sample_frames", spy)
    frames = AdaptiveFrameSelector(encoder=FakeEncoder(), batch_size=4).extract(path)
    assert read == []
    next(frames)
    assert len(read) == 4
    frames.close()


class BrokenEncoder:
    def encode(self, images):
        raise RuntimeError("추론 실패")


def test_file_is_closed_when_stopped_or_failed(tmp_path):
    """Windows에서는 열려 있는 파일을 지울 수 없으므로, 지워지면 닫힌 것이다."""
    stopped = write_video(tmp_path / "stopped.mp4", np.arange(90) / 30)
    frames = AdaptiveFrameSelector(encoder=FakeEncoder()).extract(stopped)
    next(frames)
    frames.close()
    stopped.unlink()

    failed = write_video(tmp_path / "failed.mp4", np.arange(90) / 30)
    frames = AdaptiveFrameSelector(encoder=BrokenEncoder()).extract(failed)
    with pytest.raises(RuntimeError):
        next(frames)
    failed.unlink()


# 잘못된 입력


def test_clear_errors(tmp_path, monkeypatch):
    monkeypatch.delenv(MODEL_PATH_ENV, raising=False)
    with pytest.raises(ValueError, match=MODEL_PATH_ENV):
        AdaptiveFrameSelector()
    with pytest.raises(FileNotFoundError):
        AdaptiveFrameSelector(tmp_path / "없음.pt", device="cpu")
    with pytest.raises(ValueError):
        AdaptiveFrameSelector(encoder=FakeEncoder(), batch_size=0)
    with pytest.raises(FileNotFoundError):
        next(AdaptiveFrameSelector(encoder=FakeEncoder()).extract("없는영상.mp4"))


def test_model_input_is_separate_from_original():
    image = np.random.default_rng(0).integers(0, 256, (300, 500, 3), np.uint8)
    before = image.copy()
    assert to_model_input(image).shape == (256, 256, 3)
    assert np.array_equal(image, before)


# 진짜 모델


@pytest.mark.skipif(not os.environ.get(MODEL_PATH_ENV), reason=f"{MODEL_PATH_ENV} 없음")
def test_real_model():
    selector = AdaptiveFrameSelector(device="cpu")
    again = AdaptiveFrameSelector(device="cpu")
    assert again.encoder is selector.encoder  # 모델은 한 번만 읽는다
    rng = np.random.default_rng(0)
    noise = rng.integers(0, 256, (90, 160, 3), np.uint8)
    images = [noise, np.zeros_like(noise)]
    vectors = selector.encoder.encode(images)
    assert vectors.shape == (2, 512)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    assert np.allclose(vectors[:1], selector.encoder.encode(images[:1]), atol=1e-4)
