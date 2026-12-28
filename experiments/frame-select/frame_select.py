"""의미 분석 모델에 보낼 프레임을 고르는 전처리.

순서: 프레임 추출 → 해상도 축소 → 흑백 변환 → 비교 → 변화량 계산 → 고르기
"""
from dataclasses import dataclass

import cv2
import numpy as np

SIZE = (160, 90)       # 비교용으로 줄인 크기 (가로, 세로)
SAMPLE_FPS = 5.0       # 1초에 몇 장을 비교할지
THRESHOLD = 10.0       # 변화량이 이 값(%) 이상이면 고른다


@dataclass
class Sample:
    t: float           # 영상 안에서의 시각(초)
    gray: np.ndarray   # 줄이고 흑백으로 바꾼 프레임


def preprocess(frame, size=SIZE):
    """해상도를 줄이고 흑백으로 바꾼다."""
    small = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)


def extract(path, sample_fps=SAMPLE_FPS, start=0.0, duration=None, size=SIZE):
    """영상에서 sample_fps 간격으로 프레임을 뽑아 전처리한 목록을 돌려준다."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise OSError(f"영상을 열 수 없습니다: {path}")
    if start:
        cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
    samples, next_t = [], start
    try:
        while cap.grab():      # grab은 색 변환을 하지 않아서, 쓰지 않을 프레임을 빨리 넘긴다
            t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if duration is not None and t >= start + duration:
                break
            if t + 1e-6 < next_t:
                continue
            ok, frame = cap.retrieve()
            if not ok:
                continue
            samples.append(Sample(t, preprocess(frame, size)))
            while next_t <= t + 1e-6:
                next_t += 1 / sample_fps
    finally:
        cap.release()
    return samples


def change(a, b):
    """변화량(%). 픽셀 밝기 차이의 평균이다. 0은 똑같음, 100은 검정↔흰색."""
    return float(cv2.absdiff(a, b).mean()) / 255 * 100


def select_consecutive(samples, threshold=THRESHOLD):
    """방법 A. 바로 앞 프레임과 비교한다. F1→F2→F3→…"""
    if not samples:
        return [], []
    scores, picked = [0.0], [0]      # 첫 프레임은 비교할 대상이 없으므로 항상 고른다
    for i in range(1, len(samples)):
        score = change(samples[i - 1].gray, samples[i].gray)
        scores.append(score)
        if score >= threshold:
            picked.append(i)
    return scores, picked


def select_reference(samples, threshold=THRESHOLD):
    """방법 B. 기준 프레임과 비교한다. F1→F2, F1→F3, F1→F4, …

    기준에서 threshold 이상 달라진 프레임을 고르고, 그 프레임을 새 기준으로 삼는다.
    """
    if not samples:
        return [], []
    scores, picked = [0.0], [0]
    ref = samples[0].gray
    for i in range(1, len(samples)):
        score = change(ref, samples[i].gray)
        scores.append(score)
        if score >= threshold:
            picked.append(i)
            ref = samples[i].gray
    return scores, picked


METHODS = {"A": select_consecutive, "B": select_reference}


def staleness(samples, picked):
    """각 시점의 화면이 '모델이 마지막으로 본 프레임'과 얼마나 다른지(%). 클수록 놓친 것이 많다."""
    chosen, last, out = set(picked), 0, []
    for i, s in enumerate(samples):
        if i in chosen:
            last = i
        out.append(change(samples[last].gray, s.gray))
    return out


def threshold_for_count(samples, method, count):
    """고른 장수가 count에 가장 가까워지는 기준값을 찾는다. 두 방법을 같은 장수로 비교할 때 쓴다."""
    best = None
    for threshold in np.arange(0.25, 60, 0.25):
        n = len(METHODS[method](samples, threshold)[1])
        gap = abs(n - count)
        if best is None or gap < best[0]:
            best = (gap, float(threshold), n)
    return best[1], best[2]
