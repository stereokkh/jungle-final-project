# 영상에서 물건 찾고 따라가기

글로 적은 물건을 영상에서 찾고(YOLO-World, YOLOE-26) 같은 물건에 번호를 붙여 따라가는(FastTrack) 실험이다. `vlm-input`은 이 폴더의 코드가 아니라 파이썬 환경(`.venv`)과 `models/yoloe-26n-seg-pf.pt`를 쓴다.

## 실행

```powershell
cd experiments\yolo-world
.venv\Scripts\python compare.py 영상.mp4 --start 110 --seconds 30
.venv\Scripts\python server.py 영상.mp4 --name yoloe26-s
.venv\Scripts\python live.py
```

- `compare.py`: 여러 모델을 같은 영상과 단어로 비교한다. 결과는 `out/`에 남는다. `run.py`는 YOLO-World 하나만 돌린다.
- `server.py`: 원본과 결과를 나란히 본다(http://localhost:8810).
- `live.py`: 공유한 화면에서 실시간으로 찾는다(http://localhost:8820).
- 찾을 단어는 `words/`에 한 줄에 하나씩 영어로 적는다. `game.txt`는 비어 있으니 `run.py`는 단어를 적거나 `--words words/compare.txt`를 붙여 돌린다. `words/game-pictures.json`은 글 대신 예시 장면으로 알려 줄 때(`--pictures`) 쓰고, 시험한 게임 영상에만 맞는다.

## 준비

`.venv/`, `models/`, `out/`은 Git에 올라가지 않는다. 파이썬 환경은 [vlm-input의 설치 방법](../vlm-input/README.md#처음-설치)대로 만들고, 단어로 찾으려면 `.venv\Scripts\python -m pip install git+https://github.com/ultralytics/CLIP.git@f9e0179f6b99fc3e7fa4914e008b5ddb62c8c5f9`를 더한다.

모델은 [ultralytics/assets](https://github.com/ultralytics/assets/releases/tag/v8.4.0)에서 받아 `models/`에 둔다: `yolov8s-worldv2.pt`, `yoloe-26s-seg.pt`, `yoloe-26l-seg.pt`. 단어를 읽는 모델은 처음 돌릴 때 `models/`에 내려받는다.

**Ultralytics는 AGPL-3.0이다.** 서비스에 넣기 전에 라이선스를 정해야 한다.

## 잰 결과와 한계 (2026-12-29, MX450 2GB)

배틀그라운드 방송 4분 24초를 1초에 10장, 960 크기로 봤다. 정답 표시가 없어 정확도는 재지 않았다.

| | 한 장에 걸린 시간(가운데값) | 뭐라도 찾은 프레임 | 따라가는 중 이름이 바뀐 횟수 |
|---|---|---|---|
| YOLO-World S | 44ms | 1443 | 105 |
| YOLOE-26 S | 57ms | 1573 | 194 |
| YOLOE-26 L | 152ms | 1462 | 191 |

- 같은 차를 car와 jeep으로 번갈아 부른다. 총은 글로 알려 줘도 거의 찾지 못한다.
- MX450에서 절반 정밀도(`--half`)를 켜면 오히려 느리고 좌표가 깨진다.
