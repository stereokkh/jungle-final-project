# 해설 대시보드 설치와 실행

화면을 공유하거나 영상을 넣어 AI 해설을 시험하고, VLM에 무엇이 들어가 어떤 해설이 나왔는지 돌아보는 화면이다. **설치한 컴퓨터에서만 열린다.** 화면 공유에는 Chrome이나 Edge가 필요하다.

## 1. 받기

```
git clone --single-branch -b "feat/#191-dashboard-only" https://github.com/stereokkh/jungle-final-project.git dashboard
cd dashboard/experiments/vlm-input
```

## 2. 켜기

컴퓨터에 맞는 것 **하나만** 고른다. 처음에는 필요한 것을 모두 받으므로 10~20분쯤 걸리고, 다음부터는 같은 명령으로 바로 켜진다.

| 컴퓨터 | 방법 | 디스크 |
|---|---|---|
| 윈도우 | A. 파이썬 | 5GB, NVIDIA 그래픽카드가 있으면 9GB |
| 맥, 리눅스 | B. 도커 | 6GB |
| 리눅스 + NVIDIA 그래픽카드 | B. 도커(그래픽카드) | 15GB |

### A. 파이썬 (윈도우)

[파이썬 3.13](https://www.python.org/downloads/)(64비트)을 설치하고 실행한다.

```
py -3.13 start.py
```

패키지와 모델을 이 폴더 안에 받고, 서버를 켜고, 브라우저를 연다. 끌 때는 Ctrl+C를 누른다.

### B. 도커

[Docker Desktop](https://www.docker.com/products/docker-desktop/)이나 Docker Engine을 켜고 실행한다.

```
docker compose up --build
```

NVIDIA 그래픽카드를 쓰려면 [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)을 설치하고(윈도우의 Docker Desktop에는 들어 있다) 이렇게 켠다.

```
docker compose -f compose.yaml -f compose.gpu.yaml up --build
```

RTX 50번대는 환경변수 `TORCH`를 `cu128`로 정하고 켠다.

http://localhost:8840 을 연다. 끌 때는 Ctrl+C를 누른다.

## 3. 쓰기

1. `나레이션 시작` → 검은 칸을 눌러 화면을 고른다. **오디오 공유도 켜야** 말과 소리를 분석한다.
2. 해설까지 만들려면 LLM API를 `사용`으로 바꾸고 [Gemini API 키](https://aistudio.google.com/apikey)를 넣는다. 키는 파일에 저장하지 않는다. 화면의 프레임과 글이 구글로 전송되고 요금이 들 수 있다.
3. 모델과 목소리를 고른다. 없는 모델이나 틀린 키는 시작하기 전에 알려 준다.
4. `분석 시작`을 누르면 20초쯤 뒤부터 해설이 얹힌 시청자 화면이 나온다. `분석 종료`를 누르면 나머지를 틀고 목록으로 돌아오며, 결과는 목록에서 연다.

결과와 올린 영상은 이 폴더의 `out/`, `videos/`, `parts/`에 있고 Git에 올라가지 않는다. 다른 컴퓨터로 옮기려면 서버를 끄고 세 폴더와 `custom.json`(탐지 범위 설정)을 같은 자리에 복사한다.

## 컴퓨터마다 다른 점

- **NVIDIA 그래픽카드가 있으면 먼저 쓴다.** 켤 때 실제로 계산이 되는지 보고, 안 되면 CPU로 켠다. 도커는 그래픽카드용 명령으로 켰을 때만 쓴다. AMD·인텔 그래픽카드는 쓰지 않는다.
- **그래픽카드가 없으면** CPU로 분석한다. 느려서 화면을 덜 자주 살피고, 묶음이 늦게 끝난다. 같은 노트북에서 25초를 공유했을 때 첫 묶음이 그래픽카드(MX450)로는 약 2초, CPU로는 약 3초, 도커의 CPU로는 약 9초 늦었다.
- **무료 목소리는 윈도우에서 A로 켰을 때만 있다.** 도커, 맥, 리눅스에서 `없음`을 고르면 해설 글만 남는다. 소리로 들으려면 Gemini 목소리를 고른다. 윈도우에서도 설정 → 시간 및 언어 → 음성에 한국어 음성이 있어야 한다.
- **받아쓰기 모델:** 그래픽 메모리가 4GB 이상이면 whisper-large-v3-turbo, 아니면 faster-whisper-small을 쓴다(둘 다 MIT).

## 어디까지 확인했나 (2026-12-31)

| 환경 | 확인 |
|---|---|
| 윈도우 11 + NVIDIA MX450, 파이썬 | 빈 폴더에서 설치부터 화면 공유, 해설, 목소리까지 |
| 같은 PC에서 `--cpu` | 설치부터 화면 공유, 해설, 목소리까지 |
| 윈도우 11의 Docker Desktop, CPU | 이미지 만들기부터 화면 공유, 영상 파일, 삭제, 껐다 켜기까지 |
| 도커의 그래픽카드 | 컨테이너가 카드를 알아보는 것까지. **대시보드를 켜 보지는 않았다** |
| 맥, 리눅스 PC | **켜 보지 않았다** |

해설은 구글 대신 시험용 가짜 서버로 받았다.

## 안 될 때

| 보이는 것 | 할 일 |
|---|---|
| 파이썬 3.13이 필요합니다 | 3.13을 설치하고 `py -3.13 start.py`로 켠다 |
| 설치·모델 받기가 끊김 | 같은 명령을 다시 실행한다. 받은 것은 다시 받지 않는다 |
| 포트를 열지 못했습니다 | 이미 켜 둔 것이 없는지 보고, `py -3.13 start.py --port 8850`으로 켠다. 도커는 `PORT` 환경변수를 8850으로 정한다 |
| 그래픽카드를 쓸 수 없어 CPU로 켭니다 | NVIDIA 드라이버를 새로 설치한다. 그대로 써도 된다 |
| 그래픽 메모리 오류 | `py -3.13 start.py --cpu`로 켠다 |
| 처음부터 다시 설치하고 싶다 | 이 폴더의 `.venv`를 지우고 다시 켠다. 결과는 지워지지 않는다 |
