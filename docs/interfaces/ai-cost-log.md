# I7. AI 호출 비용 기록 형식

- 상태: **초안** (2026-12-22). 혜성이 승인하면 확정한다.
- 담당: 상균 / 만드는 사람: 혜성(`backend/src/modules/cost/`, #74) / 쓰는 사람: AI를 부르는 모두
- 금액은 **미국 달러**, 소리 길이는 **ms 정수**, 시각은 ISO 8601(UTC)로 적는다.

AI를 한 번 부를 때마다 한 줄을 남긴다. 영상 1개를 처리하는 데 얼마가 들었는지, 시청자가 늘어도 AI를 더 부르지 않는지를 이 기록으로 확인한다.

```text
AI 호출 → log_ai_call() → 비용 기록 테이블 → 관리자 비용 화면(#83), 지표 M1·M4
```

## 쓰는 방법

AI를 부른 바로 뒤에 `log_ai_call()`을 한 번 부른다. 부르는 쪽은 사용량만 넘기고, 금액은 함수가 단가표로 계산한다.

```python
from src.modules.cost import log_ai_call

log_ai_call(
    part="description",
    provider="example-ai",
    model="example-vision-1",
    video_id="v_8f3k2m",
    job_key="v_8f3k2m:description:1",
    unit="token",
    input_amount=61000,
    output_amount=1800,
)
```

스케줄과 이슈에 `logAiCall()`로 적힌 함수다. 백엔드가 파이썬이라 이름만 파이썬 방식으로 바꿨다.

## 필드

| 필드 | 형식 | 비어도 되나 | 넣는 쪽 | 설명 |
| --- | --- | --- | --- | --- |
| `id` | 정수 | 아니요 | 함수 | 기록 번호 |
| `created_at` | 시각 | 아니요 | 함수 | 기록한 시각 |
| `part` | 아래 표 | 아니요 | 부르는 쪽 | 어느 기능이 불렀는지 |
| `provider` | 글자 | 아니요 | 부르는 쪽 | AI 서비스 이름. 우리 서버에서 직접 돌리는 모델은 `self` |
| `model` | 글자 | 아니요 | 부르는 쪽 | 모델 이름. 서비스에 보낸 이름을 그대로 쓴다 |
| `video_id` | 글자 | 예 | 부르는 쪽 | I1의 `video_id`. 음성 검색처럼 영상과 상관없는 호출은 `null` |
| `job_key` | 글자 | 예 | 부르는 쪽 | I4의 캐시 키 `{video_id}:{type}:{version}`. 작업이 아닌 호출은 `null` |
| `unit` | `token` \| `char` \| `audio_ms` | 아니요 | 부르는 쪽 | 사용량을 세는 단위. 아래 표 |
| `input_amount` | 정수 | 예 | 부르는 쪽 | 입력량. 실패해서 모르면 `null` |
| `cached_input_amount` | 정수 | 아니요 | 부르는 쪽 | 입력량 가운데 AI 서비스의 캐시로 싸게 처리된 양. 안 넘기면 `0` |
| `output_amount` | 정수 | 예 | 부르는 쪽 | 출력량. 출력에 요금이 없거나 모르면 `null` |
| `cost_usd` | 소수 | 예 | 함수 | 금액. 단가나 사용량을 모르면 `null` |
| `ok` | 참/거짓 | 아니요 | 부르는 쪽 | 호출이 성공했는지. 안 넘기면 `true` |

### `part`: 어느 기능이 불렀는지

`backend/src/modules/`의 폴더 이름과 같게 쓴다.

| 값 | 기능 | 담당 |
| --- | --- | --- |
| `description` | 해설 문장 만들기, 해설 음성(TTS) | 건호 |
| `sound` | 소리 구분, 대사 받아쓰기, 자막 꾸미기 | 정혁 |
| `voice` | 음성 명령 받아쓰기(STT) | 준우 |
| `search` | 자연어 검색. 지금은 적지 않는다(규칙 3) | 준우 |

### `unit`: 사용량을 세는 단위

그 모델이 **요금을 매기는 단위**를 고른다.

| 값 | 쓰는 곳 | 주의할 점 |
| --- | --- | --- |
| `token` | 영상·글 이해 모델, 토큰으로 요금을 받는 TTS | 생각하는 데 쓴 토큰에도 출력 요금이 붙으면 `output_amount`에 더한다 |
| `char` | 글자 수로 요금을 받는 TTS | 띄어쓰기도 센다. `output_amount`는 `null` |
| `audio_ms` | 소리 길이로 요금을 받는 STT | 보낸 소리의 길이. `output_amount`는 `null` |

`input_amount`에는 캐시로 처리된 양까지 모두 넣는다. 캐시된 양을 입력에서 빼고 알려 주는 서비스라면 더해서 넘긴다.

## 금액 계산

```text
cost_usd = ( (input_amount - cached_input_amount) × 입력 단가
           + cached_input_amount × 캐시 입력 단가
           + output_amount × 출력 단가 ) ÷ 단가의 기준 수량
```

단가표는 `backend/src/modules/cost/` 안에 한 곳만 두고, 단가마다 확인한 날짜와 공식 요금 주소를 함께 적는다.

| 서비스·모델 | 단위 | 기준 수량 | 입력 | 캐시 입력 | 출력 | 확인한 날 |
| --- | --- | --- | --- | --- | --- | --- |
| 해설 문장 모델 | `token` | 1,000,000 | 확정 필요 | 확정 필요 | 확정 필요 | |
| 해설 음성(TTS) | 확정 필요 | 확정 필요 | 확정 필요 | 확정 필요 | 확정 필요 | |
| 받아쓰기(STT) | 확정 필요 | 확정 필요 | 확정 필요 | 확정 필요 | 확정 필요 | |
| 직접 돌리는 모델(`self`) | 모두 | 1 | 0 | 0 | 0 | |

- 단가표에 없는 모델도 기록은 남긴다. 이때 `cost_usd`는 `0`이 아니라 `null`이다. `0`으로 두면 공짜로 보인다.
- 단가가 정해지면 `null`인 줄을 남아 있는 사용량으로 다시 계산한다. 이미 금액이 있는 줄은 단가가 바뀌어도 고치지 않는다.
- 글과 소리처럼 입력 종류마다 단가가 다른 모델은 `log_ai_call(..., cost_usd=금액)`으로 계산한 금액을 직접 넘긴다. 넘긴 금액이 단가표보다 먼저다.
- 금액은 소수점 아래 8자리까지 저장하고 `Decimal`로 더한다. 한 번에 0.0001달러가 안 되는 호출도 있다.

## 예시

서비스·모델 이름, 사용량, 금액은 모두 지어낸 값이다. 단가는 해설 문장 모델이 100만 토큰에 입력 1달러·출력 4달러, TTS가 100만 글자에 20달러라고 놓았다.

```json
[
  {
    "id": 101, "created_at": "2026-12-24T05:10:00Z", "part": "description",
    "provider": "example-ai", "model": "example-vision-1",
    "video_id": "v_8f3k2m", "job_key": "v_8f3k2m:description:1",
    "unit": "token", "input_amount": 61000, "cached_input_amount": 0, "output_amount": 1800,
    "cost_usd": 0.0682, "ok": true
  },
  {
    "id": 102, "created_at": "2026-12-24T05:10:20Z", "part": "description",
    "provider": "example-ai", "model": "example-tts-1",
    "video_id": "v_8f3k2m", "job_key": "v_8f3k2m:description:1",
    "unit": "char", "input_amount": 640, "cached_input_amount": 0, "output_amount": null,
    "cost_usd": 0.0128, "ok": true
  },
  {
    "id": 103, "created_at": "2026-12-24T05:12:00Z", "part": "voice",
    "provider": "example-ai", "model": "example-stt-1",
    "video_id": null, "job_key": null,
    "unit": "audio_ms", "input_amount": null, "cached_input_amount": 0, "output_amount": null,
    "cost_usd": null, "ok": false
  }
]
```

## 규칙

1. **저장해 둔 결과를 다시 쓸 때는 적지 않는다.** AI를 부르지 않았기 때문이다. 그래서 같은 영상을 1,000명이 봐도 줄이 늘지 않아야 한다.
2. 실패한 호출도 적는다. 다시 시도하면 시도마다 한 줄이다. 실패해도 요금이 나올 수 있다.
3. 직접 돌리는 모델도 적는다. 잘게 나눠 돌려도 파일 하나에 한 줄만 적는다. 검색은 적지 않는다. 외부 AI를 부르지 않고 우리 서버의 작은 모델만 써서 금액이 0원인데, 적으면 검색할 때마다 DB 쓰기가 1번 늘기 때문이다. 검색이 외부 AI를 부르게 되면 그때부터 `search`로 적는다.
4. 기록하다가 오류가 나도 영상 처리는 멈추지 않는다. 대신 서버 로그에 오류를 남긴다.
5. AI에 보낸 글, 받은 글, 사용자의 음성과 검색어, API 키는 적지 않는다.
6. 테이블에 직접 쓰지 않고 `log_ai_call()`로만 적는다.
7. 필드를 더하는 것은 알리고 바로 하고, 빼거나 이름을 바꾸는 것은 혜성과 상균이 승인한 뒤에 한다.

## 이 기록으로 구하는 값

| 값 | 구하는 방법 |
| --- | --- |
| 영상별·파트별 비용 (#83) | `video_id`와 `part`로 묶어 `cost_usd`를 더한다. `ok`가 `true`인데 `cost_usd`가 `null`인 줄이 있으면 그 수를 함께 보여 준다 |
| M1 시청자 수 대비 AI 호출 수 | 봇을 돌리기 전과 후에 그 `video_id`의 줄 수를 센다. 늘어난 줄이 0이어야 한다 |
| M4 10분 영상 처리 비용 | 영상과 파트마다 가장 최근 버전의 `job_key`만 골라 더한 금액 ÷ 그 영상들의 길이(분) × 10. `description`, `sound`, 둘의 합을 따로 적는다 |

M4에서 `job_key`를 고르는 까닭은 개발하면서 같은 영상을 여러 번 처리하기 때문이다. 모두 더하면 실제보다 비싸게 나온다.

## 여기에 없는 것

- AWS 서버 비용: 직접 돌리는 모델의 서버 비용도 여기에 들어가지 않는다. AWS 청구 화면에서 본다.
- 라이브 방송을 구분하는 값: 방송 id가 I5에서 정해지면 필드를 더한다.

## 승인 전에 확인할 것

- [x] 혜성: 이 필드로 테이블과 함수를 만든다(#74). `workers/`도 `backend` 코드를 불러 같은 함수를 쓴다.
- [x] 건호: I4의 캐시 키를 `job_key`로 써도 되는가? 된다. (12월 28일)
- [ ] 모두: 쓰는 모델과 단가가 정해지면 단가표의 "확정 필요"를 채운다.
