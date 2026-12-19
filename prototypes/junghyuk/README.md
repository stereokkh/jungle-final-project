# 대사 · 효과음 · 음악 구분 시제품 (`prototypes/junghyuk`)

- 브랜치: `proto/sound`
- 작성·측정일: 2026-12-19
- 목표: 오디오에서 **대사(`dialogue`) · 효과음(`sfx`) · 음악(`bgm`)** 구간을 `10`개 이상 JSON으로 뽑고, **맞은 개수/전체**와 **처리 시간**을 실측해 기록한다.

---

## 1. 실측 결과 요약 (`output/metrics.json`)

- **실행 환경:** Windows, Python `3.14.7`, `onnxruntime 1.31.1` (`CPUExecutionProvider`)
- **사용 모델:** Google YAMNet ONNX ([bragigmbh/yamnet-onnx](https://huggingface.co/bragigmbh/yamnet-onnx), Apache-2.0, AudioSet `521`종, `16 MB`, 확인일: 2026-12-19)
- **테스트 오디오:** `67.0초` (`16 kHz` 모노 WAV, 대사 `5` · 효과음 `5` · 음악 `5` 총 `15`구간을 `4.0초`씩 `0.5초` 간격으로 번갈아 배치)

| 지표 | 측정값 |
| :--- | :--- |
| 출력 JSON 구간 수 (`output/prediction.json`) | **`17`개** (`10`개 이상 조건 충족) |
| **맞은 개수 / 전체** | **`14 / 15` (`93.33%`)** |
| 분류별 정답률 | 대사(`dialogue`) `5/5` · 음악(`bgm`) `5/5` · 효과음(`sfx`) `4/5` |
| **처리 시간 (추론)** | **`0.102초`** (모델 로드 `0.096초`, 합계 **`0.198초`**) |

### 구간별 채점 결과 (`output/ground_truth.json` ↔ `output/prediction.json`)

| # | 구간 (ms) | 정답 범주 (원본 음원) | 예측 범주 (세부 라벨) | 결과 |
| :-: | :--- | :--- | :--- | :-: |
| 01 | `0 ~ 4000` | `dialogue` (`azure_about_speech`) | `dialogue` (`Speech`) | OK |
| 02 | `4500 ~ 8500` | `sfx` (`door_wood_knock`) | `sfx` (`Stomach rumble`*) | OK |
| 03 | `9000 ~ 13000` | `bgm` (`musan_music_1`) | `bgm` (`Music`) | OK |
| 04 | `13500 ~ 17500` | `dialogue` (`azure_katiesteve`) | `dialogue` (`Speech`) | OK |
| 05 | `18000 ~ 22000` | `sfx` (`glass_breaking`) | `sfx` (`Shatter`) | OK |
| 06 | `22500 ~ 26500` | `bgm` (`musan_music_2`) | `bgm` (`Music`) | OK |
| 07 | `27000 ~ 31000` | `dialogue` (`azure_speech_service`) | `dialogue` (`Speech`) | OK |
| 08 | `31500 ~ 35500` | `sfx` (`clock_alarm`) | `sfx` (`Alarm clock`) | OK |
| 09 | `36000 ~ 40000` | `bgm` (`musan_music_3`) | `bgm` (`Music`) | OK |
| 10 | `40500 ~ 44500` | `dialogue` (`silero_test_speech`) | `dialogue` (`Speech`) | OK |
| 11 | `45000 ~ 49000` | `sfx` (`siren`) | `bgm` (`Opera`) | **MISS** |
| 12 | `49500 ~ 53500` | `bgm` (`pyaa_beat_music`) | `bgm` (`Music`) | OK |
| 13 | `54000 ~ 58000` | `dialogue` (`musan_male_speech`) | `dialogue` (`Speech`) | OK |
| 14 | `58500 ~ 62500` | `sfx` (`rain`) | `sfx` (`Rain`) | OK |
| 15 | `63000 ~ 67000` | `bgm` (`pyaa_doremi_music`) | `bgm` (`Music`) | OK |

*\* `#02`는 노크 사이 빈 구간 때문에 `id 2 (Knock, 0.4642)`와 `id 3 (Stomach rumble, 0.2716)` 두 개의 `sfx` 구간으로 나뉘었고, 구간 안 겹침 길이가 긴 `id 3` 라벨이 표에 대표로 찍혔다.*

---

## 2. 동작 원리와 설계 이유

### 왜 이렇게 만들었는가
모든 소리를 처음부터 직접 학습하면 시간과 장비 부담이 커서 당일 시제품 검증이 막힌다. 그래서 AudioSet `521`개 클래스로 미리 학습된 **YAMNet ONNX**를 두고, 공식 클래스 인덱스 블록(`0~12` 대사, `24~32`·`132~276` 음악, `494` 무음, `500~505` 공간 메타 태그 제외, 나머지 효과음)으로 3분류를 묶어 추론한다. 덕분에 `numpy`와 `onnxruntime` 두 패키지만 설치해도 CPU에서 `1분` 남짓 오디오를 `0.2초` 안에 구간 JSON으로 바꿀 수 있다.

### 파이프라인
1. `build_sample_audio.py`: 공개 음원(Azure Speech SDK, Silero VAD, inaSpeechSegmenter/MUSAN, ESC-50, pyAudioAnalysis)을 `.cache/raw_samples/`에 내려받아 `16 kHz` 모노 WAV `.cache/test_15seg.wav`와 `output/ground_truth.json`을 만든다.
2. `classify_sound.py`:
   - `0.975초`(`15,600`샘플) 창을 `50%`(`0.4875초`)씩 밀며 YAMNet ONNX 추론을 수행한다.
   - 각 창에 겹치지 않는 중심 구간(`0.4875초`)을 배정하고 `3`프레임 다수결 평활화로 단일 프레임 튐을 줄인 뒤, 같은 범주끼리 이어 붙여 `output/prediction.json`을 저장한다.
   - 정답 구간마다 가장 길게 겹친 예측 범주로 일치 여부를 세어 `output/metrics.json`에 기록한다.

### 오분류 원인과 보완 방향
- **`#11 siren` → `bgm (Opera)` 오분류:** 유럽식 사이렌의 높은 지속음과 주기적 음고 흔들림이 AudioSet의 성악(`Opera`, 음악 블록)과 주파수 모양이 겹쳐 발생했다. 추후 경고음(`Siren`, `Alarm`, `Car horn`) 클래스 점수가 일정 임계치 이상이면 `sfx`를 우선하거나 `PANNs`/`LAION-CLAP`으로 교차 확인하는 단계를 붙이면 줄일 수 있다.

### 일부러 제외한 대안과 이유
- **TensorFlow Hub YAMNet:** Python `3.14` 환경에서 설치 부담과 패키지 용량이 커서, 가중치가 같고 `16 MB`로 실행되는 Apache-2.0 ONNX 버전을 선택했다.
- **WAV·ONNX 파일 Git 커밋:** 레포 `.gitignore`(`*.wav`, `.cache/`) 규칙을 따라 대용량 파일은 커밋하지 않고, 실행 시 `.cache/`에 자동 생성·SHA256 검증 후 재사용한다.

---

## 3. 재현 방법

```powershell
cd prototypes/junghyuk
python -m pip install -r requirements.txt
python build_sample_audio.py
python classify_sound.py
```

### 파일 목록
- `build_sample_audio.py`: `15`구간 테스트 WAV + 정답 JSON 생성 스크립트
- `classify_sound.py`: YAMNet ONNX 구간 분류 + 채점·시간 측정 스크립트
- `requirements.txt`: `numpy`, `onnxruntime`
- `output/ground_truth.json`: `15`구간 정답 타임스탬프 JSON
- `output/prediction.json`: 실제 실행 결과 `17`구간 JSON
- `output/metrics.json`: 실측 `맞은 개수/전체`, 분류별 결과, 처리 시간 기록

### 미확인 항목
- 한국어 대사 음원과 대사·배경음악이 동시에 겹치는 실제 드라마 영상에서의 일치율은 이번 테스트셋에 포함하지 않아 **미확인**이다.
