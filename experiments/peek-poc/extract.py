"""영상을 5fps로 줄이고 PEEK으로 핵심 프레임만 골라 JPEG으로 저장한다.

순서: 5fps 후보 → 10초씩 끊기 → MobileCLIP2-S0 특징 → PEEK 점수
      → 같은 길이의 구간마다 점수가 가장 높은 한 장(공식 stratified_argmax)
비교용으로 PEEK 없이 구간마다 첫 장을 고를 수도 있다.
"""

import io
import math
from collections.abc import Callable, Iterator, Sequence
from itertools import groupby
from pathlib import Path
from typing import NamedTuple, Protocol

import av
import numpy as np
import open_clip
import torch
from PIL import Image
from safetensors.torch import load_file

from peek import PeekScorer, stratified_argmax
from peek.selection import temporal_bucket_ranges

FPS = 5
# PEEK은 짧은 구간(학습 때 최대 32장)의 순위를 매기는 모델이라 긴 영상을 통째로 넣지 않는다.
WINDOW_SECONDS = 10
INTERVALS = (1, 2, 5, 10)  # 몇 초마다 한 장. 10초 창을 나누어떨어지게 하는 값만 둔다
INPUT_SIZE = 256
BATCH = 8
THUMB_SIZE = (320, 320)
EPS = 1e-6  # 0.2초씩 나눌 때 생기는 소수 오차를 흡수한다


class Sample(NamedTuple):
    tick: int  # 0.2초 칸 번호
    time: float  # 영상 시작부터 잰 시각(초)
    pixels: np.ndarray  # 모델 입력, (256, 256, 3) uint8
    jpeg: bytes  # 원본 해상도


class Scorer(Protocol):
    def score(self, images: Sequence[np.ndarray]) -> list[float]:
        """시간 순서로 놓인 모델 입력 N장을 받아 점수 N개를 돌려준다."""


class Peek:
    """공식 가중치를 쓰는 PEEK. 점수는 함께 넣은 프레임끼리만 비교할 수 있다."""

    def __init__(self, weights: Path, device: str | None = None) -> None:
        clip_path, peek_path = weights / "mobileclip2_s0.pt", weights / "peek_base.safetensors"
        for path in (clip_path, peek_path):
            if not path.is_file():
                raise FileNotFoundError(f"모델 가중치가 없습니다: {path}")
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        clip = open_clip.create_model("MobileCLIP2-S0", pretrained=str(clip_path))
        self.visual = clip.visual.eval().to(self.device)
        self.scorer = PeekScorer(embedding_dim=512)
        self.scorer.load_state_dict(load_file(str(peek_path)), strict=True)
        self.scorer.eval().to(self.device)

    @torch.inference_mode()
    def score(self, images: Sequence[np.ndarray]) -> list[float]:
        pixels = torch.from_numpy(np.stack(images)).permute(0, 3, 1, 2)
        features = torch.cat(
            [self.visual(part.to(self.device) / 255).float() for part in pixels.split(BATCH)]
        )
        mask = torch.ones((1, len(features)), dtype=torch.bool, device=self.device)
        return self.scorer(features[None], mask)[0].float().cpu().tolist()


def to_model_input(image: Image.Image) -> np.ndarray:
    """PEEK 공식 전처리와 같다: 짧은 변을 256으로 줄이고 가운데를 잘라 낸다."""
    scale = INPUT_SIZE / min(image.size)
    width, height = (max(1, round(side * scale)) for side in image.size)
    left, top = (width - INPUT_SIZE) // 2, (height - INPUT_SIZE) // 2
    small = image.resize((width, height), Image.Resampling.BILINEAR)
    return np.asarray(small.crop((left, top, left + INPUT_SIZE, top + INPUT_SIZE)))


def to_jpeg(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=88)
    return buffer.getvalue()


def sample_5fps(container: av.container.InputContainer) -> Iterator[Sample]:
    """0.2초 칸마다 처음 나오는 프레임을 준다. 프레임 간격이 들쭉날쭉한 영상도 된다."""
    stream = container.streams.best("video")
    if stream is None:
        raise ValueError("영상 트랙이 없습니다.")
    stream.codec_context.thread_type = "AUTO"
    # 브라우저 재생 시각과 맞춘다. 0초보다 늦게 시작하는 파일은 브라우저도 당겨 주지 않는다.
    file_start = min(0, container.start_time or 0) / av.time_base
    last_tick = -1
    for frame in container.decode(stream):
        if frame.time is None:
            continue
        time = max(0.0, frame.time - file_start)
        tick = math.floor(time * FPS + EPS)
        if tick <= last_tick:
            continue
        last_tick = tick
        array = frame.to_ndarray(format="rgb24")
        turns = round(frame.rotation / 90) % 4  # 세워 찍은 영상은 재생할 때처럼 돌린다
        image = Image.fromarray(np.ascontiguousarray(np.rot90(array, turns)))
        yield Sample(tick, time, to_model_input(image), to_jpeg(image))


def pick(samples: Sequence[Sample], scorer: Scorer, interval: int) -> list[tuple[Sample, float]]:
    """10초 이하의 한 창에서 interval초마다 한 장꼴로 고른다."""
    scored = list(zip(samples, scorer.score([sample.pixels for sample in samples]), strict=True))
    window = WINDOW_SECONDS * FPS
    ticks = samples[-1].tick % window + 1
    picked = []
    # 5fps가 꽉 차 있으면 stratified_argmax를 창 전체에 쓴 것과 같다. 장수가 아니라 시각으로
    # 나누는 까닭은, 프레임이 빠진 녹화에서 몰려 있는 프레임만 줄줄이 고르지 않기 위해서다.
    for start, end in temporal_bucket_ranges(ticks, math.ceil(ticks / (interval * FPS))):
        section = [pair for pair in scored if start <= pair[0].tick % window < end]
        picked += [section[i] for i in stratified_argmax([score for _, score in section], 1)]
    return picked


def pick_evenly(samples: Sequence[Sample], interval: int) -> list[tuple[Sample, None]]:
    """PEEK 없이 interval초 구간마다 처음 나오는 한 장을 고른다."""
    sections = groupby(samples, lambda sample: sample.tick // (interval * FPS))
    return [(next(section), None) for _, section in sections]


def extract(
    video: Path,
    out_dir: Path,
    interval: int,
    scorer: Scorer | None,
    on_progress: Callable[[float], None] = lambda ratio: None,
) -> dict:
    """고른 프레임을 out_dir에 저장하고 시각 목록을 돌려준다.

    scorer가 None이면 PEEK 없이 일정한 간격으로 고른다.
    """
    if interval not in INTERVALS:
        raise ValueError(f"간격은 {INTERVALS} 중 하나여야 합니다.")
    out_dir.mkdir(parents=True, exist_ok=True)
    frames, sampled, end = [], 0, 0.0
    with av.open(str(video)) as container:
        duration = (container.duration or 0) / av.time_base
        windows = groupby(sample_5fps(container), lambda s: s.tick // (WINDOW_SECONDS * FPS))
        for _, group in windows:
            samples = list(group)
            sampled += len(samples)
            end = samples[-1].time
            if scorer is None:
                picked = pick_evenly(samples, interval)
            else:
                picked = pick(samples, scorer, interval)
            for sample, score in picked:
                name = f"{sample.tick:06d}"
                (out_dir / f"{name}.jpg").write_bytes(sample.jpeg)
                with Image.open(io.BytesIO(sample.jpeg)) as image:
                    image.thumbnail(THUMB_SIZE)
                    (out_dir / f"{name}_s.jpg").write_bytes(to_jpeg(image))
                frames.append({"name": name, "time": round(sample.time, 3), "score": score})
            if duration:
                on_progress(min(1.0, end / duration))
    if not frames:
        raise ValueError("영상에서 프레임을 하나도 읽지 못했습니다.")
    return {"duration": max(duration, end), "sampled": sampled, "frames": frames}
