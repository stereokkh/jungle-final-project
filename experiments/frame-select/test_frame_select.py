"""언제 무엇이 바뀌는지 아는 영상을 만들어, 두 방법이 예상대로 고르는지 확인한다."""
import cv2
import numpy as np
import pytest

from frame_select import (Sample, change, extract, preprocess, select_consecutive,
                          select_reference, staleness)

FPS = 10
W, H = 320, 180


def flat(value):
    return np.full((H, W, 3), value, np.uint8)


def to_samples(frames):
    return [Sample(i / FPS, preprocess(f)) for i, f in enumerate(frames)]


def write_video(path, frames):
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    assert out.isOpened()
    for f in frames:
        out.write(f)
    out.release()


def test_change_is_percent():
    black, white = preprocess(flat(0)), preprocess(flat(255))
    assert change(black, black) == 0
    assert change(black, white) == 100


def test_preprocess_makes_small_gray():
    assert preprocess(flat(50)).shape == (90, 160)


def test_extract_samples_at_requested_rate(tmp_path):
    path = tmp_path / "v.mp4"
    write_video(path, [flat(100)] * 40)          # 4초
    samples = extract(path, sample_fps=5)
    assert len(samples) == 20
    assert np.allclose(np.diff([s.t for s in samples]), 0.2, atol=0.01)


def test_extract_start_and_duration(tmp_path):
    path = tmp_path / "v.mp4"
    write_video(path, [flat(0)] * 20 + [flat(200)] * 20)
    samples = extract(path, sample_fps=5, start=2, duration=1)
    assert len(samples) == 5
    assert all(s.gray.mean() > 150 for s in samples)


def test_missing_video_raises():
    with pytest.raises(OSError):
        extract("없는영상.mp4")


@pytest.mark.parametrize("select", [select_consecutive, select_reference])
def test_empty_input(select):
    assert select([]) == ([], [])


@pytest.mark.parametrize("select", [select_consecutive, select_reference])
def test_still_scene_with_noise_picks_only_first(select):
    rng = np.random.default_rng(0)
    frames = [np.clip(128 + rng.normal(0, 8, (H, W, 3)), 0, 255).astype(np.uint8) for _ in range(20)]
    assert select(to_samples(frames), 10)[1] == [0]


@pytest.mark.parametrize("select", [select_consecutive, select_reference])
def test_hard_cut_is_picked_once(select):
    assert select(to_samples([flat(30)] * 10 + [flat(200)] * 10), 10)[1] == [0, 10]


def test_slow_change_is_missed_by_A_and_caught_by_B():
    samples = to_samples([flat(int(v)) for v in np.linspace(0, 250, 50)])   # 장마다 약 2%씩
    a, b = select_consecutive(samples, 10)[1], select_reference(samples, 10)[1]
    assert a == [0]
    assert len(b) >= 8
    assert max(staleness(samples, a)) > 90
    assert max(staleness(samples, b)) < 10


def test_flash_is_picked_twice_by_both():
    """한 장짜리 번쩍임은 두 방법 모두 '켜질 때'와 '꺼질 때' 두 번 고른다(알려진 약점)."""
    samples = to_samples([flat(30)] * 5 + [flat(250)] + [flat(30)] * 5)
    assert select_consecutive(samples, 10)[1] == [0, 5, 6]
    assert select_reference(samples, 10)[1] == [0, 5, 6]


def test_small_object_is_missed_by_both():
    """화면의 1%짜리 물체가 나타나는 것은 평균 변화량으로는 못 잡는다(알려진 약점)."""
    with_object = flat(30)
    with_object[80:98, 100:132] = 255
    samples = to_samples([flat(30)] * 5 + [with_object] * 5)
    assert select_consecutive(samples, 10)[1] == [0]
    assert select_reference(samples, 10)[1] == [0]
