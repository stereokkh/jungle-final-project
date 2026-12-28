# 가변 FPS 프레임 추출

VOD에서 VLM에 보낼 프레임을 고르는 모듈이다. 화면이 거의 그대로면 1초에 1.5장, 많이 바뀌면 2장을 고른다.

코드는 `adaptive_frame_selector.py` 한 파일이고, 이 폴더의 실험 코드(`frame_select.py`, `compare.py`, `xiph.py`, `run_clip.py`)를 쓰지 않는다.

## 설치

Python 3.12 이상이 필요하다(3.13에서 확인).

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Windows에서 위 명령은 CPU용 PyTorch를 설치한다. NVIDIA GPU를 쓰려면 이어서 CUDA용으로 바꾼다.

```powershell
.venv\Scripts\python -m pip install torch==2.8.0+cu126 torchvision==0.23.0+cu126 --extra-index-url https://download.pytorch.org/whl/cu126
```

모델 가중치 `mobileclip2_s0.pt`(약 300MB)는 [apple/MobileCLIP2-S0](https://huggingface.co/apple/MobileCLIP2-S0)에서 받는다. git에는 올리지 않는다. 서비스에 쓰기 전에 그 페이지의 라이선스를 확인한다.

## 사용

가중치 경로는 환경변수로 주거나 직접 넘긴다.

```powershell
$env:MOBILECLIP2_MODEL_PATH = "가중치\경로\mobileclip2_s0.pt"
```

```python
from adaptive_frame_selector import AdaptiveFrameSelector

selector = AdaptiveFrameSelector()  # 또는 AdaptiveFrameSelector("가중치 경로")

for frame in selector.extract(video_path):
    print(frame.timestamp)    # 영상 시작부터 잰 시각(초)
    print(frame.frame_index)  # 원본 프레임 번호(0부터)
    image = frame.image       # 원본 해상도 RGB 배열 (높이, 너비, 3)
```

- 이미지는 **RGB**다. OpenCV로 저장하려면 BGR로 바꿔야 한다. PIL은 `Image.fromarray(frame.image)`로 바로 쓴다.
- `selector` 하나를 여러 영상에 다시 쓴다. 같은 가중치와 장치로 여러 개를 만들어도 모델은 프로세스에서 한 번만 읽는다.
- `frame.image`를 모두 리스트에 모으면 그만큼 메모리를 쓴다. 하나씩 처리하고 버린다.
- 중간에 멈출 때 파일을 바로 닫으려면 `contextlib.closing(selector.extract(path))`를 쓴다.

| 설정 | 기본값 | 뜻 |
|---|---|---|
| `model_path` | 환경변수 | 가중치 파일 경로 |
| `device` | CUDA가 있으면 `cuda`, 없으면 `cpu` | 추론 장치 |
| `batch_size` | 8 | 한 번에 추론할 장수. 원본 프레임도 이만큼 메모리에 둔다 |

## 고르는 방법

1. PTS를 기준으로 0.2초 칸마다 처음 나오는 프레임을 뽑는다(5fps). 프레임 간격이 일정하지 않은 영상도 된다.
2. 짧은 변을 256으로 줄이고 가운데 256×256을 잘라 MobileCLIP2-S0에 넣는다. 원본 이미지는 따로 둔다.
3. 마지막으로 고른 프레임과의 코사인 거리를 구해 최근 5개를 평균한다.
4. 평균이 0.03보다 작으면 1.5fps, 0.03 이상이면 2fps로 정한다.
5. `목표 fps / 5`를 누적해 1이 넘으면 고르고 1을 뺀다. 첫 프레임은 항상 고른다.

값은 이미 확정했으므로 설정으로 열어 두지 않고 파일 위쪽 상수로 두었다.

명세에 없어서 정한 것:

- 첫 프레임의 변화량은 0으로 치고 평균에 넣는다(실험 코드와 같다).
- 프레임이 빠진 구간이나 5fps보다 느린 영상에서는 지난 시간만큼 누적한다. 같은 프레임을 두 번 고르지는 않는다.
- 시각은 파일 전체의 시작을 0초로 잰다. 영상이 소리보다 늦게 시작하는 파일에서도 소리와 맞는다.
- 회전 정보가 있는 세로 영상은 재생할 때처럼 돌려서 준다.

## 테스트

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest test_adaptive_frame_selector.py
```

모델 없이 돌고, `MOBILECLIP2_MODEL_PATH`가 있으면 진짜 모델까지 확인한다.

## 확인한 결과 (2026-12-25)

MTG-AD 영상 1개(1280×720, 3분 38초, 5,440프레임)를 처리했다.

| 장치 | 걸린 시간 | 고른 장수 |
|---|---|---|
| CPU | 67초 | 387장 (평균 1.78fps) |
| CUDA (MX450 2GB) | 33초 | 387장 (평균 1.78fps) |

- 5fps 샘플 1,088장의 특징이 실험 때 저장한 특징과 같았고, 실험 코드(`grid34.py`)의 계산으로 고른 387장과 모두 일치했다.
- 처리하는 동안 메모리 사용량이 늘지 않았다.
