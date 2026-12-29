# 측정 지표

지표마다 날짜, 조건, 숫자, 잰 사람을 적어요. 잰 값은 나쁜 것도 빼지 않아요.

## 기준선 (#90)

| ID | 지표 | 목표 | 기준선 | 잰 날 | 잰 사람 |
| --- | --- | --- | --- | --- | --- |
| M4 | 영상 10개 이상 AI 처리 비용 | 확인 필요 | 측정 전, 1/2 측정 예정 (해설 비용 기록 없음, 소리 자막은 무료 키라 0달러로만 기록) | - | 상균 |
| M5 | 10분 영상 처리 시간 5개 평균 | 확인 필요 | 아직 없음 | - | 건호 |
| M7 | 소리 구분 정확도와 시작 시각 오차 | 확인 필요 | 아직 없음 | - | 정혁 |
| M13 | 첫 재생까지 시간 | 3초 이하 | 평균 3.19초, 30번 중 2번 실패 (목표에 못 미침) | 12/29 | 혜성 |

## M13 첫 재생까지 시간

**재는 방법:** 재생 버튼을 누른 때부터 화면이 처음 움직일 때까지예요. 배포 주소(audivia.cloud)에서 시연 후보 영상 10개를 한 번씩 재면 1회차예요. 영상마다 브라우저 캐시를 비워요. Edge 159를 창 없이 켰고, 노트북 1대를 일반 와이파이에 연결했어요.

| 잰 때 | 성공 | 평균 | 가장 빠름 | 가장 느림 |
| --- | --- | --- | --- | --- |
| 12/28 15:16 | 10/10 | 1.63초 | 0.98초 | 2.40초 |
| 12/28 15:17 | 10/10 | 1.23초 | 0.75초 | 2.23초 |
| 12/29 16:02 | 9/10 | 2.54초 | 1.03초 | 5.70초 |
| 12/29 16:04 | 9/10 | 5.04초 | 1.24초 | 9.46초 |
| 12/29 16:08 | 10/10 | 2.11초 | 0.79초 | 3.74초 |

- 실패는 10초 안에 재생되지 않은 것이고, 평균에 넣지 않았어요. 두 번 모두 같은 영상이고 첫 조각이 6.9MB로 커요. 16:08에는 기다리는 시간을 15초로 늘려서 쟀고, 이 영상은 3.7초 안에 재생됐어요.
- 16:08에 시간을 나눠 재 보니 거의 다 첫 영상 조각을 받는 시간이었어요. 다 받은 뒤 화면이 뜨기까지는 약 0.1초예요.
- 같은 영상도 0.65초에서 9.3초까지 달라져서(첫 장면 기준) 와이파이 속도가 흔들린 영향으로 보여요. 다른 인터넷에서는 재지 않아서 확실하지는 않아요.
- 최종 측정은 1/11이에요. 그때는 유선이나 다른 와이파이에서도 함께 재요.

## M4 영상 1개 처리 비용

| 항목 | 내용 |
| --- | --- |
| 상태 | **측정 전** (2026-12-29 기준). 측정은 2027-01-02로 옮겼습니다 |
| 작성 | 상균 |
| 근거 | `docs/interfaces/ai-cost-log.md`(I7), `backend/src/modules/cost/`, 각 기능 브랜치의 코드 |
| 목표 | 확인 필요. 절감 목표와 하루 상한은 아직 팀이 확정하지 않았습니다 |

### 1. 정의

10분 길이 영상 1개를 AI로 처리하는 데 드는 비용(USD)입니다. 해설(`description`), 소리 자막(`sound`), 둘의 합을 따로 적습니다.

```text
M4 = 비용 기록 합계 ÷ 처리한 영상 길이(분) × 10
```

- 비용 기록은 영상과 파트마다 **가장 최근 버전의 `job_key`** 만 더합니다. 개발 중에 같은 영상을 여러 번 처리하므로, 모두 더하면 실제보다 비싸게 나옵니다(I7).
- 같은 `job_key` 안의 실패한 호출과 다시 시도한 호출은 더합니다. 실패해도 요금이 나올 수 있기 때문입니다(I7 규칙 2).
- 영상 길이는 `videos.duration_ms`를 씁니다.
- 영상 10개 이상을 처리한 뒤 잽니다.
- 관리자 비용 화면(`/admin/costs`)은 모든 버전을 더해 보여 주므로 M4 값으로 그대로 쓰지 않습니다.

### 2. 비용 기록 상태

2026-12-29에 저장소의 모든 브랜치를 읽고 확인했습니다. 배포 서버의 DB는 확인하지 못했습니다.

| 파트 | AI를 부르는 코드 | `log_ai_call()` 호출 | 기록되는 금액 | 위치 |
| --- | --- | --- | --- | --- |
| 소리 자막 (`sound`) | Google Gemini로 대사 받아쓰기와 효과음 구분 | 부릅니다. 토큰 수와 `job_key`를 남깁니다 | **항상 0달러.** 결제를 연결하지 않은 무료 키를 써서 `cost_usd=0`으로 고정했습니다 | `feat/#164-ai-captions`의 `backend/src/modules/sound/worker.py` (dev에는 아직 없습니다) |
| 해설 (`description`) | 없습니다. API는 I2의 예시 해설을 그대로 돌려줍니다 | 부르지 않습니다 | 없습니다 | dev의 `backend/src/modules/description/router.py`. 해설용 입력 실험(`experiments/`)에도 외부 AI 호출 코드가 보이지 않습니다 |
| 음성 명령 (`voice`) | AI 게이트웨이(채팅 API) | 부릅니다 | 단가표가 비어 있어 `null`입니다 | `feat/#91-voice-ai`. 영상과 상관없는 호출이라 M4에 넣지 않습니다 |

- 단가표(`backend/src/modules/cost/prices.py`의 `PRICES`)는 비어 있습니다. I7의 「모두: 단가 확정」도 아직 체크되지 않았습니다.
- 비용 기록 함수, 테이블, 관리자 비용 화면은 dev에 있습니다.

### 3. 측정 결과

| 날짜 | 조건 | 해설 | 소리 자막 | 합 | 잰 사람 |
| --- | --- | --- | --- | --- | --- |
| 2026-12-29 | - | 측정 전 | 측정 전 | 측정 전 | 상균 |
| 2027-01-02 (예정) | 영상 10개 이상 | - | - | - | 상균 |

측정하지 못한 까닭은 다음과 같습니다. 그래서 M4 측정만 2027-01-02로 옮겼습니다.

1. 해설은 AI를 부르는 코드가 아직 없어서 기록이 쌓이지 않습니다.
2. 소리 자막은 기록이 쌓이더라도 금액이 0달러로만 남습니다. 토큰 수는 남으므로, 단가가 정해지면 유료 기준으로 환산한 **추정값**을 따로 구할 수 있습니다.
3. 배포 DB에 처리한 영상이 몇 개 쌓였는지 확인하지 못했습니다.

### 4. 측정하려면 필요한 것

| 순서 | 할 일 | 담당 | 완료 기준 |
| --- | --- | --- | --- |
| 1 | 해설을 만드는 코드가 AI를 부를 때마다 `log_ai_call(part="description", job_key=...)`을 부릅니다 | 건호 | 해설 1개를 만들면 `ai_calls`에 `description` 줄이 생깁니다 |
| 2 | 쓰는 모델의 단가를 `PRICES`와 I7 단가표에 적습니다 | 모델을 쓰는 사람(건호, 정혁, 준우) | 확인한 날과 공식 요금 주소가 함께 적혀 있습니다 |
| 3 | 소리 자막을 무료 키 기준(0달러)으로 적을지, 유료 단가로 환산한 추정값도 함께 적을지 1/2 측정 때 정합니다 | 상균, 정혁 | 이 문서에 정한 방식이 적혀 있습니다 |
| 4 | 배포 서버에서 영상 10개 이상을 해설과 소리 자막 모두 처리합니다 | 건호, 정혁, 혜성 | 영상 10개 이상에 두 파트의 최근 `job_key`가 있습니다 |
| 5 | 아래 쿼리를 배포 DB에서 실행해 결과를 넘깁니다 | 혜성 | 결과 표를 팀에 공유합니다 |
| 6 | 결과를 3장 표에 날짜, 조건, 숫자로 적습니다 | 상균 | 목표에 못 미쳐도 숫자를 그대로 적습니다 |

DB는 서버 안에서만 들어갈 수 있으므로, 쿼리는 `infra/connect-db.sh`처럼 서버를 거쳐 실행합니다. 쿼리는 읽기만 합니다.

### 5. 계산 쿼리

```sql
-- M4: 10분 영상 처리 비용. 읽기만 하는 쿼리입니다.
-- 영상과 파트마다 가장 최근 버전의 job_key만 골라 더합니다(I7 「이 기록으로 구하는 값」).
WITH latest AS (
  SELECT DISTINCT ON (video_id, part) video_id, part, job_key
  FROM ai_calls
  WHERE part IN ('description', 'sound')
    AND video_id IS NOT NULL AND job_key IS NOT NULL
  ORDER BY video_id, part, split_part(job_key, ':', -1)::int DESC
),
per_video AS (
  SELECT a.video_id, a.part,
         sum(a.cost_usd) AS cost_usd,
         count(*) AS calls,
         count(*) FILTER (WHERE a.cost_usd IS NULL) AS unknown_calls,
         count(*) FILTER (WHERE NOT a.ok) AS failed_calls,
         sum(a.input_amount) AS input_amount,
         sum(a.output_amount) AS output_amount
  FROM ai_calls a JOIN latest l USING (video_id, part, job_key)
  GROUP BY a.video_id, a.part
)
SELECT p.part,
       count(*) AS videos,
       count(*) FILTER (WHERE v.duration_ms IS NULL) AS videos_without_length,
       round(sum(v.duration_ms) / 60000.0, 2) AS minutes,
       sum(p.cost_usd) AS cost_usd,
       round(sum(p.cost_usd) / (sum(v.duration_ms) / 60000.0) * 10, 6) AS m4_usd_per_10min,
       sum(p.calls) AS calls,
       sum(p.unknown_calls) AS unknown_calls,
       sum(p.failed_calls) AS failed_calls,
       sum(p.input_amount) AS input_amount,
       sum(p.output_amount) AS output_amount
FROM per_video p JOIN videos v USING (video_id)
GROUP BY p.part
ORDER BY p.part;
```

- 쿼리는 파트별 값만 냅니다. `videos`는 파트별 영상 수입니다. 합은 두 파트가 모두 있는 영상들로 따로 구합니다.
- `unknown_calls`가 0이 아니면 금액을 모르는 호출이 있다는 뜻이므로, 그 수를 결과와 함께 적습니다.
- `videos_without_length`가 0이 아니면 길이를 모르는 영상이 섞여 있으므로, 그 영상을 빼고 다시 구합니다.
- `split_part(..., -1)`은 PostgreSQL 14 이상에서 씁니다. 서버는 17입니다.
- 2026-12-29에 PostgreSQL 16에서 지어낸 기록 5줄로 계산이 맞는지 확인했습니다. 실제 기록으로는 아직 실행하지 않았습니다.
