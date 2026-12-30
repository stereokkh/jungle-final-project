# 영상 소리 → 시간표 하나

영상이나 소리 파일 하나에서 **무슨 말을, 누가 했고, 어떤 소리가 났는지**를 뽑아 시간 순서로 합친다. 모두 PC 안에서 돌고 유료 API는 부르지 않는다.

| 하는 일 | 모델 |
|---|---|
| 받아쓰기 | 한국어는 whisper-small-komixv2, 나머지는 faster-whisper small (`--model small`로 한국어도 예전 모델을 쓸 수 있다) |
| 화자 구분 | sherpa-onnx (pyannote segmentation 3.0 + 3D-Speaker eres2net) |
| 소리 구분 | YAMNet, 라벨은 `sounds.py`에서 한국어로 묶음 |

## 실행

`experiments/live-narration/small/claude`의 가상환경을 쓴다.

```powershell
cd experiments\audio-timeline
..\live-narration\small\claude\.venv\Scripts\python timeline.py 영상.mp4
```

한국어 받아쓰기는 NVIDIA 그래픽카드가 있으면 그래픽카드로, 없거나 실패하면 CPU로 한다. CUDA 파일은 `frame-select` 가상환경의 PyTorch 것을 빌려 쓰고, 다른 곳에 있으면 환경 변수 `CUDA_DLLS`로 알려 준다.

결과는 `out/영상.json`과 `out/영상.txt`에 남는다. 사람 수를 알면 `--speakers 2`, 언어를 알면 `--language ko`를 붙인다.

## 화면으로 보기

`python server.py`를 켜고 http://127.0.0.1:8790 을 연다. '영상 넣기'나 끌어다 놓기로 영상·소리 파일(2GB까지)을 넣으면 `videos/`에 저장하고 한 번에 하나씩 처리한다. 서버를 끄면 기다리던 처리는 사라진다. `out/`의 결과를 영상과 함께 보여 준다. 영상은 `narration-editor/data`의 `samples`, `mtg-ad`와 이 폴더의 `videos`에서 같은 파일 이름으로 찾는다.

`/bandit`에서는 나눠 둔 대사·음악·효과음을 원본과 바꿔 가며 듣는다. `videos/`에 `이름 (분리 대사).wav`(Bandit v2)나 `이름 (AV-CASS 대사).wav`처럼 세 소리가 다 있는 영상만 나온다. AV-CASS는 `separate_avcass.py`로 나눈다. 논문은 128번 반복하지만 이 PC에서는 너무 느려 4번만 반복했다.

## 준비 (한 번만, 약 84MB)

`.cache/`는 Git에 올라가지 않는다.

- `.cache/deps`: `python -m pip install --no-deps --target .cache/deps sherpa-onnx==2.0.4 sherpa-onnx-core==2.0.4`
- `.cache/models/yamnet_wave15600.onnx`, `yamnet_class_map.csv`: [bragigmbh/yamnet-onnx](https://huggingface.co/bragigmbh/yamnet-onnx)
- `.cache/models/whisper-small-komixv2`: [seastar105/whisper-small-komixv2](https://huggingface.co/seastar105/whisper-small-komixv2)의 `model.safetensors`(967MB), `config.json`, `generation_config.json`을 받아 `convert_whisper.py`로 바꾼다. **사용 조건이 적혀 있지 않아 실험용으로만 쓴다.**
- `.cache/models/speaker_segmentation.onnx`: [sherpa-onnx-pyannote-segmentation-3-0.tar.bz2](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-segmentation-models) 안의 `model.onnx`
- `.cache/models/speaker_embedding.onnx`: [3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-recongition-models)

## 확인한 것과 한계 (2026-12-28)

정답표를 만들어 정확도를 잰 것이 아니다. 화면과 화면 자막에 대조한 결과다.

- **말과 겹친 소리는 대부분 놓친다.** `mix_check.py`로 소리 6개에 말을 섞었다. 같은 크기로 섞으면 3개, 말이 6dB 크면 1개(음악)만 남는다. 키보드·기침·벌레 소리는 점수가 0.02 아래로 떨어져 기준을 낮춰도 살릴 수 없다.
- **소리 이름이 틀릴 수 있다.** 동물이 없는 장면에 `동물 소리`가 붙었다. 0.975초 창에 한 칸만 걸린 소리는 버리므로 아주 짧은 소리도 빠질 수 있다.
- **화자 번호는 이름이 아니다.** 전화 목소리는 원래 목소리와 전화 음역 유사도를 평균해 묶는다(`speakers.py`). 기준 0.24와 0.7초는 영상 3편에 맞춰 골랐으므로 새 영상에서는 틀릴 수 있다. 어긋나면 `--speakers`나 `--same`으로 바꾼다.
- **먼저 대사만 나눠도 받아쓰기가 나아지지 않았다.** Bandit v2(`separate.py`)로 나눈 대사를 받아쓴 오류율은 small 14.5% → 24.8%, qwen3 30.3% → 34.5%, komixv2 25.5% → 24.8%다(드라마 2편, 145자). 음악이 깔린 전화 대사 한 줄이 음악 쪽으로 넘어갔고, 한 편은 화자가 4명에서 2명으로 합쳐졌다. 그래서 `timeline.py`에는 붙이지 않았다. 모델은 [Zenodo](https://zenodo.org/records/12701995)의 `checkpoint-multi.ckpt`(447MB, CC BY-SA 4.0)를 `.cache/models/bandit-v2`에 둔다.
- **AV-CASS(소리만 보는 판, 4번 반복)로 나눈 대사도 원본보다 낫지 않았다.** 같은 두 편에서 small 14.5% → 21.4%, qwen3 30.3% → 29.7%다. Bandit이 놓친 전화 대사는 살아났다. 나누는 데 1분 영상이 약 8분 걸린다(MX450). float16으로 돌리면 값이 깨져 무음이 나온다.
- **Qwen3-ASR 0.6B (int8)**: `--model qwen3 --hint "편곡, 어쿠스틱"`. 힌트는 단어로 적는다. 문장으로 적으면 모델이 짧은 말 구간에서 그 문장을 대사처럼 베껴 적어서, 베낀 구간은 힌트 없이 다시 받아쓴다. 화면에서는 이것이 처음 값이다. [sherpa-onnx 배포본](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models)의 `sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25.tar.bz2`(879MB, 원래 모델 Apache-2.0)를 `.cache/models/qwen3-asr-0.6b-int8`에 푼다. 단어 시각이 없어서 말 구간을 화자가 바뀌는 곳에서 나눠 구간 단위로 시각을 붙인다. 정확도는 재지 않았다.
- **komixv2의 정확도는 재지 않았다.** 이어진 대사를 한꺼번에 주면 앞부분을 빠뜨려서 말 구간마다 따로 받아쓴다. 아래 받아쓰기 기록은 모두 small과 large-v3-turbo의 것이다.
- **받아쓰기가 틀린다.** 화면 자막 "몇 년째 안 켜지는 거야"를 "몇 년짱 켜지는 거야"로 적어 뜻이 뒤집혔다.
- **큰 받아쓰기 모델로 바꾸지 않았다.** 화면 자막 145자 기준으로 small은 21자, large-v3-turbo는 19자 틀렸다(`asr_check.py`). 받아쓰기 시간은 이 PC에서 1분당 7초와 16초다. 쓰려면 `--model .cache/models/whisper-large-v3-turbo`를 붙인다([mobiuslabsgmbh/faster-whisper-large-v3-turbo](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo), 1.6GB).
