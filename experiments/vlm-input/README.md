# VLM에 보내기 직전의 묶음 만들기 (배틀그라운드)

공유한 화면을 실시간으로 보고 들으며 **15초마다 VLM에 넘길 프레임·화면 글자·말·소리를 한 묶음으로 저장**한다. VLM은 부르지 않고, 지시문도 만들지 않는다. 보낼 재료까지만 만든다.

## 실행

사이트를 켜고 화면을 공유하면 묶음이 15초마다 쌓인다.

```powershell
cd experiments\vlm-input
$env:CUDA_DLLS = (Resolve-Path ..\yolo-world\.venv\Lib\site-packages\torch\lib).Path
..\yolo-world\.venv\Scripts\python server.py
```

`CUDA_DLLS`는 받아쓰기가 쓸 그래픽카드 파일이 있는 곳이고 **터미널을 새로 열 때마다** 넣는다. 없으면 화면 공유가 켜지지 않는다. `frame-select/.venv`에 torch가 있는 PC에서는 넣지 않아도 된다.

Chrome이나 Edge로 http://localhost:8830 을 열고 `화면 공유 시작`을 누른다. 고르는 창에서 **오디오도 공유**를 켜야 말과 소리가 들어간다. 모델을 켜는 데 10~25초가 걸리고 그 뒤부터 센다. 화면은 이 PC 안에서만 처리하고 영상으로 저장하지 않지만, **묶음에 들어간 프레임과 글은 `out/`에 남는다**.

`영상 파일로 넣기`로 파일을 넣을 수도 있다. 화면 글자와 말·소리를 뽑고, 물건·체력바·버프바를 보고, 묶음을 만든다. 한 번에 한 영상씩 처리하고 화면 공유와 함께 돌지 않으며, 서버를 끄면 기다리던 것은 사라진다.

글자와 소리를 이미 뽑아 두었으면 묶기만 할 수 있다.

```powershell
..\yolo-world\.venv\Scripts\python build.py 영상.mp4 --name 이름 --texts 글자.json --audio 소리.json
..\yolo-world\.venv\Scripts\python -m unittest
```

옆 폴더 `live-caption`, `screen-text`, `audio-timeline`의 코드와 모델, `yolo-world`의 모델을 쓴다. 이 폴더들은 같은 브랜치에 있지만 **파이썬 환경과 모델은 Git에 없어서** 아래 `처음 설치`를 한 번 해야 한다. NVIDIA 그래픽카드와 Windows, 파이썬 3.13에서 돌렸다. `yolo-world`가 쓰는 ultralytics는 AGPL-3.0이라 서비스에 넣기 전에 라이선스를 정해야 한다.

- `--every 2`: 기본 프레임 간격(2~3초). `--limit 8`: 묶음당 더 넣는 프레임 수. `--think 5`: VLM에 넘긴 뒤 해설이 나올 때까지의 시간. `--start 160 --seconds 30`: 그 구간만.
- 같은 이름으로 다시 돌리면 `out/이름/`의 옛 묶음은 지워진다.
- 결과 파일의 모양은 [SPEC.md](SPEC.md)에 있다.

| 파일 | 하는 일 |
|---|---|
| `server.py`, `index.html` | 화면 공유와 영상 받기, 진행 상황, 묶음 보기 |
| `share.py`, `live.py` | 공유한 화면을 실시간으로 처리해 묶음 만들기 |
| `listen.py` | 실시간 받아쓰기·소리 구분, 화자, 화면 글자. 프로세스 셋으로 나뉜다 |
| `jobs.py`, `prepare.py` | 올린 영상을 차례로 처리. 글자(`screen-text`)와 말·소리(`audio-timeline`)는 옆 폴더의 것을 부른다 |
| `build.py`, `bundle.py` | 영상을 흘려보내며 묶음 만들기 |
| `flow.py` | 자를 곳, 해설할 자리, VLM의 지난 답 |
| `objects.py`, `bars.py` | 물건 찾기, 체력바·버프바 읽기 |
| `pubg/` | 배틀그라운드에 맞춘 값. 다른 게임이면 이것을 바꾼다 |

## 실시간으로 처리하는 방식

- 체력바는 1초에 10장, 물건은 끝날 때마다 가장 새 화면을 본다. 화면 글자는 한 장에 1~2초가 걸려 그사이 화면은 건너뛴다.
- 말은 끝날 때마다 받아쓰고, 화자 번호는 한 번 붙이면 바꾸지 않는다.
- 15초가 차면 그때까지의 말과 1.5초 전까지의 화면 글자를 기다렸다가 묶는다. 가장 길게 2.5초 기다린다. 늦게 온 것은 버리지 않고 다음 묶음에 넣는다.
- 화면이 10초 동안 오지 않으면 공유가 끊긴 것으로 보고 남은 것을 묶는다.

## 처음 설치

파이썬 환경 둘을 만든다. 폴더 이름은 코드가 찾는 자리라 바꾸면 안 된다. `live-narration`과 `frame-select`의 코드는 쓰지 않는다.

```powershell
cd experiments
py -3.13 -m venv yolo-world\.venv
yolo-world\.venv\Scripts\python -m pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cu126
yolo-world\.venv\Scripts\python -m pip install -r vlm-input\requirements-look.txt
py -3.13 -m venv live-narration\small\claude\.venv
live-narration\small\claude\.venv\Scripts\python -m pip install -r vlm-input\requirements-listen.txt
```

모델은 세 곳에 둔다.

- `yolo-world/models/`: [yoloe-26n-seg-pf.pt](https://github.com/ultralytics/assets/releases/download/v8.4.0/yoloe-26n-seg-pf.pt)(16MB)
- `screen-text/.cache/models/`: [screen-text의 준비](../screen-text/README.md#준비-한-번만-약-66mb)에 적힌 글자 모델
- `audio-timeline/.cache/models/`: [audio-timeline의 준비](../audio-timeline/README.md#준비-한-번만-약-84mb)에 적힌 소리·화자 모델과 한국어 받아쓰기 모델 `whisper-small-komixv2`(받을 때 967MB). **받아쓰기 모델은 사용 조건이 적혀 있지 않아 실험용으로만 쓴다.**

두 안내의 `.cache/deps` 설치와 받아쓰기 모델 바꾸기는 `experiments`에서 이렇게 한다. 받아쓰기 모델의 원본 파일 셋은 먼저 `audio-timeline/.cache/models/komixv2-original`에 받아 둔다. 첫 줄은 바꿀 때 낱말 목록을 가져다 쓰는 faster-whisper small을 받는다.

```powershell
$listen = (Resolve-Path live-narration\small\claude\.venv\Scripts\python.exe).Path
& $listen -c "from faster_whisper.utils import download_model; download_model('small')"
& $listen -m pip install --no-deps --target screen-text\.cache\deps opencv-python-headless==5.1.0.95
& $listen -m pip install --no-deps --target audio-timeline\.cache\deps sherpa-onnx==2.0.4 sherpa-onnx-core==2.0.4
& $listen audio-timeline\convert_whisper.py audio-timeline\.cache\models\komixv2-original audio-timeline\.cache\models\whisper-small-komixv2
```

이 명령들은 이 PC에 이미 있는 환경의 버전을 옮겨 적은 것이다. **빈 PC에서 처음부터 설치해 보지는 않았다.**

## 사용자가 정한 규칙

- 프레임은 2초마다 한 장이 기본이다. 차·헬기·사람 등이 0.5초 이상 보이면, 체력이 닳으면, 버프가 움직이면 프레임을 더한다.
- 화면 글자를 크기나 위치로 버리지 않는다. 종류별로 나눠 담기만 한다.
- 라이브에 쓸 것이라 뒤를 미리 보지 않는다.
- 15초에 한 번 넘긴다. 다 차면 마지막 3초를 돌아보고 말하는 중이거나 체력이 주는 순간을 피해 자른다. 장면이 바뀐 곳이 있으면 거기서 자른다. 자를 곳이 없으면 15초에서 자르고, 끝나지 않은 문장은 통째로 다음 묶음에 넘긴다.
- 앞 묶음의 마지막 프레임을 `[이미 보낸 장면]`으로 겹쳐 준다.
- VLM이 전에 답한 것을 넣는다. 최근 3번은 그대로, 그 앞은 답과 함께 받은 메모 하나로. 답이 안 왔으면 안 왔다고 적는다.
- 해설할 자리(말이 없는 2초 이상)가 있는 묶음만 요청한다. 건너뛴 묶음의 추가 프레임·마지막 프레임·사건 글자·말은 다음 요청에 `[해설하지 않고 지나간 것]`으로 넘긴다.

## VLM을 연결할 때

`send.txt`와 그 폴더의 그림을 보내고, 답이 오면 `Bundler.answer(묶음 번호, 해설, 새 메모)`를 부른다. 메모는 그때까지의 상황을 VLM이 답과 함께 줄여 쓴 것이다. 지금은 부르는 곳이 없어 모든 묶음에 `(아직 답이 오지 않음)`이 적힌다. `--think`는 그때 잰 값으로 바꾼다.

## 이 폴더에서 정한 규칙

**프레임**
- 0.3초 안의 프레임은 같은 그림으로 보고 한 장만 보낸다. 다만 일이 나기 **전**의 그림은 함께 쓰지 않는다(체력이 줄기 전 그림이 실리지 않게).
- 자리가 모자라면 체력 → 물건 → 버프 순으로 남긴다. 못 넣은 것은 `dropped`에 까닭과 함께 적는다.
- 자른 뒤에야 확정된 일은 다음 묶음에 넣는다. 그 그림을 이미 보냈으면 이유만 적는다(`earlier`).
- 건너뛴 묶음에서 넘기는 것은 프레임 8장, 글 1,500자까지다. 뺀 수는 `carried.lost`에 있다.

**자르기와 해설할 자리**
- 글로 받아쓰지 못했어도 목소리가 들린 구간은 말로 친다. 말 앞뒤 0.3초는 비운다.
- 시청자가 15초 늦게 보고 답에 5초가 걸리므로, 묶음의 처음 5초는 해설할 자리로 치지 않는다.

**글·말·소리가 들어갈 묶음**
- 말은 끝난 묶음, 글은 처음 나타난 묶음에 한 번만 넣는다.
- 5초보다 긴 소리(음악 등)는 묶음마다 그 안의 부분만 나눠 넣고, 짧은 소리는 시작한 묶음에 넘기는 때까지 들은 만큼만 넣는다.

**화면 글자**
- `pubg/text.json`의 말투로 사건(기절·사망·구역·물건·결과)을 가르고, 채팅창 자리의 글은 채팅, 나머지는 모두 화면이다.
- 같은 글을 여러 번 읽은 것은 합치고 점수가 가장 높은 철자를 남긴다. 기절과 사망, 남은 사람 수가 다른 죽음, 숫자가 다른 값은 합치지 않는다. 헷갈리면 합치지 않고 둘 다 남긴다.
- 앞 묶음에서 보낸 글이 다음 묶음에도 떠 있으면 또 보내지 않는다. 그 수는 `continued`에 있다.

물건 찾기는 자주 틀리므로 찾은 이름은 `send.txt`에 쓰지 않는다. 프레임에 붙은 이유 줄에만 나온다.

## 잰 결과

2026-12-29, i7-1165G7, MX450 2GB, 시험 영상은 배틀그라운드 방송 하나(264초)다. 체력바와 물건의 값도 같은 영상에 맞춘 것이라 다른 방송에서는 더 나쁠 수 있다.

**실시간**: 화면 고르기 창만 건너뛰고 브라우저에서 같은 영상 88초를 틀어 공유했다. 다른 프로그램이 CPU를 거의 다 쓰는 중에 쟀다.

- 묶음 6개. 15초가 찬 뒤 1.0~1.9초에 나왔다. 다른 구간 131초를 이어서 공유했을 때는 묶음 9개, 1.0~2.7초였고 말이 이어진 묶음 하나는 건너뛰었다
- 물건은 1초에 6~8장, 화면 글자는 1~2초 전 화면까지 읽었다
- 파일로 처리한 결과와 견주면 체력 감소 5번은 모두 같은 때에 잡았다. 사건 글자는 30개쯤 가운데 몇 개를 놓쳤고 잘려 읽힌 것이 늘었다

**파일**: 묶음 19개, 요청 16개, 건너뜀 3개, 프레임 154장(더한 것 22장, 못 넣은 것 0). 아래 묶는 규칙을 마지막으로 고치기 전의 결과다.

- 눈으로 확인: 체력 감소 12번 모두 맞음, 버프 2번 모두 맞음, 물건 17번 가운데 13번 맞음(3번은 벽·모래주머니·쓰레기통을 사람이나 차로 봄, 1번은 중복)
- 다른 검사와 함께 돌아 화면 글자 읽기까지 971초가 걸렸다

## 한계

1. **놓치거나 잘못 받아쓴 말**이 있으면 말하는 중인데도 해설할 자리로 볼 수 있다.
2. **채팅창 자리는 방송마다 다르다.** `pubg/text.json`의 채팅 값은 시험 영상 하나에 맞춘 것이다. 틀려도 글은 빠지지 않고 `화면`으로 간다.
3. **같은 사건이 두 번 남을 때가 있다.** 글자가 나타나는 중에 잘려 읽히면(`기절했습니다`만 읽힘) 온전한 글과 따로 남는다.
4. **이름이 한 글자만 다른 두 사람**을 같은 무기로 잇달아 기절시키면 하나로 합쳐질 수 있다.
5. **화면 글자의 숫자가 많이 남는다.** 탄약·나침반·남은 시간이 바뀔 때마다 새 글이 된다. 버리지 않기로 해서 그대로 둔다.
6. 앞 묶음에서 보낸 글은 다시 안 보내므로, 묶음를 하나만 떼어 보면 그때 떠 있던 글이 빠져 보일 수 있다.
7. **실시간에서는 1~2초보다 짧게 뜬 글자를 놓친다.** 화면 글자 읽기가 그만큼 걸린다.
8. **Chrome에서 실제 게임 화면을 골라 공유하는 것, 몇 분 넘게 이어서 공유하는 것, 말이 많은 방송을 공유하는 것은 시험하지 않았다.**
9. 컴퓨터가 바쁘면 묶음이 늦어진다. 그만큼 해설할 시간이 줄지만 `slots`에는 반영하지 않는다. 늦은 시간은 `index.json`의 `late`에 있다.
