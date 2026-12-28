# 화면 글자 → 시간표

영상에 나온 자막, 간판, 메신저 글자를 읽어 **무슨 글자가 언제부터 언제까지, 어디에 떠 있었는지** 뽑는다. 모두 PC 안에서 돌고 유료 API는 부르지 않는다.

글자 위치는 PP-OCRv5_mobile_det, 글자 읽기는 korean_PP-OCRv5_mobile_rec을 쓴다(둘 다 Apache-2.0).

## 실행

`experiments/live-narration/small/claude`의 가상환경을 쓴다.

```powershell
cd experiments\screen-text
..\live-narration\small\claude\.venv\Scripts\python screen_text.py 영상.mp4
```

결과는 `out/영상.json`과 `out/영상.txt`에 남는다. 1초에 2장을 읽고 `--fps`로 바꾼다.

| `texts[]` 값 | 뜻 |
|---|---|
| `start`, `end` | 떠 있던 시간(초). 0.5초 간격으로 보므로 그만큼 어긋날 수 있다 |
| `text` | 여러 장에서 읽은 것 중 점수 합이 가장 큰 글자 |
| `box` | 위치 `[왼쪽, 위, 오른쪽, 아래]`, 원본 화면의 픽셀 |
| `score`, `shots` | 평균 점수, 읽힌 장수 |
| `fixed` | 영상 절반 넘게 같은 자리에 있던 글자(채널 로고 등). 20초보다 짧은 영상에서는 가리지 않는다 |

## 준비 (한 번만, 약 66MB)

`.cache/`는 Git에 올라가지 않는다.

- `.cache/models/det.onnx`: [PP-OCRv5_mobile_det_onnx](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_det_onnx)의 `inference.onnx`
- `.cache/models/rec.onnx`, `rec.yml`: [korean_PP-OCRv5_mobile_rec_onnx](https://huggingface.co/PaddlePaddle/korean_PP-OCRv5_mobile_rec_onnx)의 `inference.onnx`, `inference.yml`
- `.cache/deps`: `python -m pip install --no-deps --target .cache/deps opencv-python-headless==5.1.0.95`

## 확인한 것과 한계 (2026-12-28)

샘플 드라마 두 편에서 글자가 있는 화면을 1초마다 골라, 눈으로 옮긴 정답 487자와 비교했다(`ocr_check.py`). 띄어쓰기, 문장 부호, 채널 로고는 뺐다.

| | 글자 오류율 | 그대로 맞은 줄 |
|---|---|---|
| Windows 내장 OCR | 19.5% | 31/58 |
| PP-OCRv5 모바일 | 0.4% | 56/58 |

- **또렷한 인쇄체 자막 위주의 결과다.** 같은 자막이 여러 번 들어 있고, `ㅋ` 변환은 이 두 편을 보고 고쳤다. 다른 영상의 오류율은 재지 않았다.
- **물건에 적힌 글자는 자주 틀린다.** 저울과 온도계의 숫자는 믿으면 안 된다. 요리 영상에서 소수점이 빠진 것으로 보이는 `270`이 나왔다.
- **배경을 글자로 읽을 때가 있다.** `1oll`, `35`처럼 짧고 뜻 없는 줄이 남는다. 진짜 숫자까지 지울 수 있어 거르지 않았다. 한 번만 보인 영문 한 글자만 버린다.
- **띄어쓰기가 빠질 때가 있다.** `오케이! 내일모레`가 `오케이!내일모레`로 나온다.
- **두 줄 자막은 두 줄로 따로 나온다.** 자막인지 간판인지도 아직 가리지 않는다.
- **속도:** 이 PC의 CPU로 1분 영상에 약 1분 걸린다(두 편을 동시에 돌렸을 때).
