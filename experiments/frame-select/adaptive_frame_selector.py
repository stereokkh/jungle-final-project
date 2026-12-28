"""VOD에서 VLM에 보낼 프레임을 1.5~2fps로 골라 차례로 돌려준다.

순서: 5fps 샘플링 → MobileCLIP2-S0 특징 → 마지막으로 고른 프레임과의 코사인 거리
      → 최근 1초 평균 → 1.5fps 또는 2fps 결정 → 누적값이 1을 넘을 때 선택
"""

import math
import os
from collections import deque
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import cache
from itertools import batched
from pathlib import Path
from typing import NamedTuple, Protocol

import av
import numpy as np
import open_clip
import torch
from PIL import Image

INPUT_FPS = 5
MIN_FPS = 1.5
MAX_FPS = 2.0
CHANGE_THRESHOLD = 0.03
WINDOW = 5  # 이동평균에 쓰는 변화량 개수(5fps에서 1초)

MODEL_NAME = "MobileCLIP2-S0"
MODEL_PATH_ENV = "MOBILECLIP2_MODEL_PATH"
MODEL_INPUT_SIZE = 256

EPS = 1e-6  # 0.3씩 더한 값이 0.9999999가 되는 것 같은 소수 오차를 흡수한다


@dataclass(frozen=True, slots=True, eq=False)
class SelectedFrame:
    image: np.ndarray  # 원본 해상도 RGB, (높이, 너비, 3) uint8
    timestamp: float  # 영상 시작부터 잰 시각(초)
    frame_index: int  # 원본 영상에서 몇 번째 프레임인지(0부터, 화면에 나오는 순서)


class Encoder(Protocol):
    def encode(self, images: Sequence[np.ndarray]) -> np.ndarray:
        """RGB 이미지 N장을 받아 L2 정규화된 (N, 특징 수) 벡터를 돌려준다."""


class MobileClipEncoder:
    """MobileCLIP2-S0의 이미지 쪽만 쓴다. 글자 쪽은 읽은 뒤 버린다."""

    def __init__(self, model_path: str | Path, device: str) -> None:
        # open_clip은 없는 파일 이름을 받으면 헷갈리는 오류를 내므로 먼저 확인한다.
        if not Path(model_path).is_file():
            raise FileNotFoundError(f"모델 가중치가 없습니다: {model_path}")
        self.device = torch.device(device)
        model = open_clip.create_model(MODEL_NAME, pretrained=str(model_path))
        self.visual = model.visual.eval().requires_grad_(False).to(self.device)

    def encode(self, images: Sequence[np.ndarray]) -> np.ndarray:
        # 가변 3: 중앙 크롭한 이미지의 특징만 계산한다. 반환할 원본 RGB 이미지는 별도로 유지한다.
        pixels = np.stack([to_model_input(image) for image in images])
        with torch.inference_mode():
            x = torch.from_numpy(pixels).to(self.device).permute(0, 3, 1, 2) / 255
            vectors = torch.nn.functional.normalize(self.visual(x).float(), dim=-1)
            return vectors.cpu().numpy()


@cache
def load_encoder(model_path: Path, device: str) -> MobileClipEncoder:
    """같은 모델은 프로세스에서 한 번만 읽고 함께 쓴다."""
    return MobileClipEncoder(model_path, device)


def to_model_input(image: np.ndarray) -> np.ndarray:
    """짧은 변을 256으로 줄이고 가운데 256×256을 잘라 낸다. 원본은 바꾸지 않는다."""
    height, width = image.shape[:2]
    scale = MODEL_INPUT_SIZE / min(width, height)
    size = (round(width * scale), round(height * scale))
    small = Image.fromarray(image).resize(size, Image.Resampling.BILINEAR)
    left = (size[0] - MODEL_INPUT_SIZE) // 2
    top = (size[1] - MODEL_INPUT_SIZE) // 2
    box = (left, top, left + MODEL_INPUT_SIZE, top + MODEL_INPUT_SIZE)
    return np.asarray(small.crop(box))


class AdaptiveRate:
    """특징 벡터를 시간 순서대로 받아 고를지 정한다. 영상마다 새로 만든다."""

    def __init__(self) -> None:
        self.last_selected: np.ndarray | None = None
        self.changes: deque[float] = deque(maxlen=WINDOW)
        self.accumulator = 0.0

    def select(self, vector: np.ndarray, ticks: int = 1) -> bool:
        """ticks는 앞 샘플에서 지난 칸 수다(1칸 = 0.2초, 빈 구간 뒤에만 2 이상)."""
        # 가변 4: 마지막 선택 특징과의 거리 평균으로 1.5/2fps를 고르고 누적값으로 채택 여부를 정한다.
        if self.last_selected is None:
            self.last_selected = vector
            self.changes.append(0.0)
            return True

        self.changes.append(max(0.0, 1.0 - float(vector @ self.last_selected)))
        average = sum(self.changes) / len(self.changes)
        target_fps = MIN_FPS if average < CHANGE_THRESHOLD else MAX_FPS

        self.accumulator += target_fps / INPUT_FPS * ticks
        if self.accumulator < 1 - EPS:
            return False
        # 보통은 1을 뺀다. 빈 구간 뒤에는 밀린 만큼 연달아 고르지 않게 나머지만 남긴다.
        self.accumulator -= math.floor(self.accumulator + EPS)
        self.last_selected = vector
        return True


class Sample(NamedTuple):
    image: np.ndarray
    timestamp: float
    frame_index: int
    ticks: int


def sample_frames(video_path: str | Path) -> Iterator[Sample]:
    """PTS를 기준으로 0.2초 칸마다 처음 나오는 프레임을 돌려준다."""
    # 가변 2: 여기서는 후보를 고정 5fps로 뽑는다. 실제 가변 선택은 AdaptiveRate.select가 담당한다.
    if not Path(video_path).is_file():
        raise FileNotFoundError(f"영상 파일이 없습니다: {video_path}")
    with av.open(str(video_path)) as container:
        stream = container.streams.best("video")
        if stream is None:
            raise ValueError(f"영상 트랙이 없습니다: {video_path}")
        stream.codec_context.thread_type = "AUTO"
        # 소리와 시각이 맞도록 영상 트랙이 아니라 파일 전체의 시작을 0초로 잡는다.
        file_start = (container.start_time or 0) / av.time_base
        first_time = last_tick = None

        for frame_index, frame in enumerate(container.decode(stream)):
            if frame.time is None:
                raise ValueError(f"시각(PTS)이 없는 프레임이 있습니다: {frame_index}번")
            if first_time is None:
                first_time = frame.time
            tick = math.floor((frame.time - first_time) * INPUT_FPS + EPS)
            if last_tick is not None and tick <= last_tick:
                continue
            ticks = 1 if last_tick is None else tick - last_tick
            last_tick = tick
            yield Sample(to_rgb(frame), frame.time - file_start, frame_index, ticks)


def to_rgb(frame: av.VideoFrame) -> np.ndarray:
    """RGB로 바꾸고, 세워 찍은 영상은 재생할 때처럼 돌려 놓는다."""
    image = frame.to_ndarray(format="rgb24")
    turns = round(frame.rotation / 90) % 4
    return np.ascontiguousarray(np.rot90(image, turns)) if turns else image


class AdaptiveFrameSelector:
    """영상에서 프레임을 고른다. 하나를 만들어 여러 영상에 다시 쓸 수 있다.

    model_path: 가중치 파일. 없으면 환경변수 MOBILECLIP2_MODEL_PATH를 쓴다.
    device: "cpu", "cuda" 등. 없으면 CUDA가 있을 때 CUDA를 쓴다.
    batch_size: 한 번에 추론할 장수. 이만큼의 원본 프레임만 메모리에 둔다.
    encoder: 특징 추출기를 직접 넣을 때 쓴다. 넣으면 model_path와 device는 쓰지 않는다.
    """

    def __init__(
        self,
        model_path: str | Path | None = None,
        *,
        device: str | None = None,
        batch_size: int = 8,
        encoder: Encoder | None = None,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size는 1 이상이어야 합니다")
        self.batch_size = batch_size
        if encoder is None:
            model_path = model_path or os.environ.get(MODEL_PATH_ENV)
            if not model_path:
                raise ValueError(f"model_path나 환경변수 {MODEL_PATH_ENV}가 필요합니다")
            device = device or ("cuda" if torch.cuda.is_available() else "cpu")
            encoder = load_encoder(Path(model_path).resolve(), device)
        self.encoder = encoder

    def extract(self, video_path: str | Path) -> Iterator[SelectedFrame]:
        """고른 프레임을 시간 순서대로 하나씩 돌려준다."""
        # 가변 1/5: 외부 호출 진입점. 5fps 후보 → 배치 특징 → 선택 → 원본 RGB·시점·번호 yield.
        # 자체적으로 VLM을 부르거나 캡션을 저장하지 않으며 caption.py와도 자동 연결되지 않는다.
        samples = sample_frames(video_path)
        rate = AdaptiveRate()
        try:
            for batch in batched(samples, self.batch_size):
                vectors = self.encoder.encode([sample.image for sample in batch])
                for sample, vector in zip(batch, vectors, strict=True):
                    if rate.select(vector, sample.ticks):
                        yield SelectedFrame(
                            sample.image, sample.timestamp, sample.frame_index
                        )
        finally:
            samples.close()  # 중간에 그만두거나 오류가 나도 영상 파일을 바로 닫는다
