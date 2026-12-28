# PEEK 핵심 프레임 추출 PoC

영상을 넣으면 5fps로 줄이고, [PEEK](https://github.com/momentslab/peek)이 고른 프레임만 보여 준다. 이 PC에서만 열리고, 영상을 밖으로 보내지 않는다.

## 실행

Python 3.13에서 확인했다. ffmpeg을 따로 설치할 필요는 없다.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python server.py
```

`http://127.0.0.1:8780`을 연다. NVIDIA GPU를 쓰려면 CUDA용 PyTorch로 바꾼다.

```powershell
.venv\Scripts\python -m pip install torch==2.8.0+cu126 torchvision==0.23.0+cu126 --extra-index-url https://download.pytorch.org/whl/cu126
```

가중치 두 개를 한 폴더에 둔다. 기본은 `다운로드` 폴더이고, 다른 곳이면 `--weights 폴더`나 환경변수 `PEEK_WEIGHTS`로 알려 준다. git에는 올리지 않는다.

| 파일 | 받는 곳 |
|---|---|
| `peek_base.safetensors` | [momentslab/peek](https://huggingface.co/momentslab/peek) |
| `mobileclip2_s0.pt` | [apple/MobileCLIP2-S0](https://huggingface.co/apple/MobileCLIP2-S0) |

## 화면

- 왼쪽 위는 원본 영상, 오른쪽 위는 지금 보고 있는 프레임, 아래는 PEEK이 고른 프레임이다.
- 아래 프레임을 누르거나 영상 막대를 옮기거나 재생하면 셋이 함께 바뀐다. 오른쪽에는 그 시각까지 나온 프레임 중 마지막 것을 보여 준다.
- 아래 프레임은 빈틈없이 붙여 놓았다. 굵은 눈금은 그 프레임의 시각이고 가는 눈금은 1초다. 프레임 사이 시간이 달라서 눈금 간격도 칸마다 다르다.

넣은 영상과 결과는 `out/영상 id/`에 남는다. 지우려면 그 폴더를 지운다. 처리 중에 서버를 끄면 그 영상은 목록에 나오지 않고 폴더만 남는다.

픽셀이 정사각형이 아닌 영상(DVD 등)은 뽑은 프레임이 원본보다 좁거나 넓게 보인다.

## 고르는 방법

1. 0.2초마다 한 장씩 뽑는다(5fps).
2. 10초(50장)씩 끊어 MobileCLIP2-S0 특징을 구하고 PEEK으로 점수를 매긴다.
3. 10초를 같은 길이의 구간으로 나누고 구간마다 점수가 가장 높은 한 장을 고른다. PEEK 공식 방식(stratified argmax)이다. 프레임이 하나도 없는 구간은 건너뛴다.

비교용으로 "PEEK 없이 일정하게 1초마다 한 장"도 고를 수 있다. 5fps 후보에서 매초 처음 나오는 프레임을 그대로 쓰고 모델은 부르지 않는다.

PEEK은 장수를 스스로 정하지 않는다. 그래서 영상을 넣을 때 1, 2, 5, 10초 중 몇 초마다 한 장을 뽑을지 고른다. 비슷한 장면이 이어져도 구간마다 한 장은 나온다.

공식 코드와 다른 점은 두 가지다. 공식은 2fps로 뽑고 영상 전체를 한 번에 넣는다. PEEK은 최대 32장짜리 구간으로 학습해서, 긴 영상을 통째로 넣지 않고 10초씩 끊었다. 따라서 점수는 같은 10초 안에서만 비교할 수 있다.

## 확인한 결과 (2026-12-28)

MTG-AD 영상 1개(1280×720, 3분 38초)를 MX450 2GB로 처리했다.

- 2초마다 한 장: 5fps 1,088장 중 109장, 58초 걸렸다.
- 1초마다 한 장으로 고른 218장은 이전 PEEK 실험(공식 가중치)에서 고른 218장과 모두 같다.
- 뽑은 프레임 8장을 브라우저가 그 시각에 보여 주는 화면과 비교했고 모두 같은 장면이었다.

고른 프레임이 균등하게 뽑은 것보다 나은지는 이 PoC에서 재지 않았다.

## 테스트

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

모델 없이 돌고, `PEEK_WEIGHTS`가 있으면 진짜 모델도 확인한다.

## 라이선스

- `peek/`는 공식 저장소 커밋 `18b1225`의 파일을 고치지 않고 가져왔다(Apache-2.0, `peek/LICENSE`).
- `peek_base.safetensors`는 **CC BY-NC-SA 4.0이라 상업적으로 쓸 수 없다.** 서비스에 넣으려면 다른 가중치가 필요하다.
- `mobileclip2_s0.pt`는 Apple의 조건을 따로 확인해야 한다.
