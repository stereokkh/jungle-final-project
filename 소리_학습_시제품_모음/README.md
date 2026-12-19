# 소리 학습·시제품 묶음 (`proto/sound` + 자막 연출 AI 에이전트용)

- 생성일: 2026-12-19
- 용도: **비상업 개인 학습 후 폐기용** (`ESC-50`은 `CC BY-NC 3.0` 라이선스)

---

## 1. 폴더 구성

```text
소리_학습_시제품_모음/
├── README.md                      # 이 문서 (실행 방법 + 측정 기록표)
├── requirements.txt               # 백엔드별 설치 패키지 목록
├── docs/
│   └── 소리_데이터셋_정리.md       # 공개 데이터셋 19종 + 시제품 모델 11종 전체 목록·링크
├── scripts/
│   ├── download_datasets.py       # 추가 공개 데이터셋 선택 다운로드 CLI
│   ├── build_test_audio.py        # ESC-50(+선택 대사·음악 WAV) -> 16 kHz 테스트 WAV + 정답 JSON
│   ├── run_prototype.py           # yamnet / panns / ina / clap / sensevoice 실행 + 채점기
│   └── agent_style_mapper.py      # 2단계 연출 AI 에이전트 스키마·프롬프트 + 3단계 안전 JSON 변환기
├── sample_output/                 # build_test_audio + agent_style_mapper 사전 검증 결과 샘플
└── datasets/
    └── ESC-50/                    # 공식 ESC-50 전체 (50종 효과음 2,000개 WAV + meta/esc50.csv)
```

---

## 2. 바로 실행 순서 (표준 라이브러리 기준 먼저 확인 → ML 모델 연결)

### 1단계: 추가 패키지 없이 테스트 오디오 + 정답 JSON(`12`구간) 만들기
```bash
python scripts/build_test_audio.py --esc50 datasets/ESC-50 --out sample_output
```
- 결과: `sample_output/test_audio.wav`(`16 kHz` 모노)와 `sample_output/ground_truth.json`(`12`개 구간) 생성.
- 대사·음악 WAV 파일이 있으면 `--speech-dir 폴더 --music-dir 폴더`를 붙여 `dialogue`·`sfx`·`bgm`이 번갈아 나오는 오디오로 확장할 수 있습니다.

### 2단계: `proto/sound` 구간 분류 시제품 실행 + 채점 (`맞은 개수/전체`, `처리 시간`)
1. `requirements.txt`에서 쓰고 싶은 백엔드 줄의 `#`을 풀어 설치합니다.
   - 가장 가벼운 추천: `yamnet` (`tensorflow`, `tensorflow-hub`, `numpy`) 또는 `inaSpeechSegmenter`
   - 프레임별 527종 시점 탐지: `panns` (`torch`, `librosa`, `panns-inference`)
   - 한국어 대사+감정+이벤트 동시 출력: `sensevoice` (`torch`, `torchaudio`, `funasr`)
2. 아래처럼 실행하면 `prediction.json`과 `metrics.json`(`맞은 개수/전체`, `처리 시간`)이 생성됩니다.
```bash
python scripts/run_prototype.py --audio sample_output/test_audio.wav --backend yamnet --gt sample_output/ground_truth.json --out sample_output/prediction.json
```
*(패키지 설치 전에 출력·채점 파이프라인만 점검하려면 `--backend energy-baseline`으로 먼저 돌릴 수 있습니다. 단, `energy-baseline`은 AI 분류 모델이 아니라 단순 음량 기준선입니다.)*

### 3단계: AI 에이전트 연출 프롬프트 생성 + 자막웹(`schemaVersion=1`) JSON 변환
```bash
# 1) LLM 연출 에이전트에게 넘길 프롬프트 + 허용 폰트(15종)·프리셋(6종) 스키마 추출
python scripts/agent_style_mapper.py --in sample_output/prediction.json --mode export-prompt --out sample_output/agent_prompt.json

# 2) 에이전트 응답(agent_out.json)을 광과민성 안전 규칙으로 검증해 최종 자막 JSON으로 변환
python scripts/agent_style_mapper.py --in sample_output/prediction.json --mode compile-agent --agent-out sample_output/agent_out.json --out sample_output/subtitles.json

# (API 없이 규칙 기반으로 바로 자막 JSON 모양 확인)
python scripts/agent_style_mapper.py --in sample_output/ground_truth.json --mode rule --out sample_output/subtitles_rule.json
```

### 4단계: 추가 공개 데이터셋 선택 다운로드
```bash
python scripts/download_datasets.py --list
python scripts/download_datasets.py --name ravdess --out datasets_extra
python scripts/download_datasets.py --name urbansound8k --out datasets_extra
python scripts/download_datasets.py --name musan --out datasets_extra
```

---

## 3. `prototypes/junghyuk/README.md` 기록표 초안

실제 ML 백엔드(`yamnet` / `panns` / `ina` / `clap` / `sensevoice`)는 이 압축본 제작 환경에서 설치·추론하지 않았으므로 아래 수치는 모두 **측정하지 않음** 상태입니다. 직접 실행한 뒤 `sample_output/metrics.json` 값으로 채우세요.

| 항목 | 기록값 |
| :--- | :--- |
| 사용한 백엔드 모델 | `측정하지 않음` |
| 테스트 오디오 길이 / 구간 수 | `측정하지 않음` (`10`개 이상) |
| 맞은 개수 / 전체 구간 | `측정하지 않음` |
| 처리 시간 (초) | `측정하지 않음` |
| 주요 오분류 메모 | `측정하지 않음` |
