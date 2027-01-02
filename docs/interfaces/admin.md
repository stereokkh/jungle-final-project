# 관리자 화면 API

- 상태: **초안** (2026-12-31)
- 담당: 혜성(`backend/src/modules/admin/`, `frontend/src/admin/`) / 화면: 와이어프레임 v0.7의 A1~A10
- 시청자용 신고 API를 뺀 모두에 관리자 로그인이 필요하다. 로그인하지 않으면 `401`, 관리자가 아니면 `403`이다.

| 요청 | 하는 일 | 화면 |
| --- | --- | --- |
| `GET /admin/overview` | 실패·대기 영상 수, 새 신고 수, 최근 올라온 영상 3개 | 대시보드, 메뉴의 숫자 |
| `GET /admin/costs` | AI 비용 합계와 영상별 비용. `since`, `latest`, `page`, `size` | AI 비용 |
| `GET /admin/costs/{video_id}` | 영상 하나를 처리하며 AI를 부른 기록 | 영상별 비용 상세 |
| `GET /admin/videos` | 영상 목록. `work`, `origin`, `category`, `status`, `q`, `sort`, `page`, `size` | 영상 처리 현황, 영상 관리 |
| `POST /admin/videos/{video_id}/retry` | 실패한 것 하나를 다시 처리. `{"type": "convert" \| "description" \| "captions"}` | 다시 처리 확인창 |
| `POST /admin/videos/{video_id}/hide`, `/show` | 공개 중지, 다시 공개 | 영상 관리 |
| `GET /admin/reports` | 신고 목록. `state`(`new` \| `closed`), `page`, `size` | 신고 관리 |
| `POST /admin/reports/{id}/close` | 신고 끝내기 | 신고 관리 |
| `GET /admin/users` | 사용자 목록. `kind`(`member` \| `demo` \| `admin`), `q`, `page`, `size` | 사용자 관리 |
| `POST /admin/users/{id}/suspend`, `/restore` | 이용 정지(`{"reason": "저작권 침해"}`), 다시 허용 | 사용자 관리 |
| `GET /admin/stats` | API, 서버, AI, 작업의 현황 숫자와 볼 문제. `hours` | 서비스 현황 |
| `GET /admin/aws` | AWS 비용과 이번 달 CloudFront 전송량 | 서비스 현황 |
| `POST /videos/{video_id}/reports` | **시청자가** 신고하기. 로그인 필요 | 시청 화면 |

## 처리 상태: `work`

영상마다 하나만 고른다. 위에 있는 것이 먼저다.

| 값 | 뜻 |
| --- | --- |
| `failed` | 변환, 해설, 자막 가운데 하나라도 실패했다 |
| `processing` | 올리거나 변환하는 중이거나, 해설이나 자막을 만드는 중이다 |
| `queued` | 해설이나 자막이 차례를 기다린다 |
| `done` | 해설과 자막이 모두 끝났다. 소리가 없는 영상은 해설만 본다 |
| `waiting` | 아직 만들기를 시작하지 않은 해설이나 자막이 있다 |

## 다시 처리

- **실패한 것만** 다시 한다. 아니면 `409` `not_failed`다. 잘 된 것을 다시 만들려면 I4의 `version`을 올린다.
- 변환은 올린 원본 파일이 있어야 한다. 없으면 `409` `file_missing`이고, 올린 사람이 다시 올려야 한다.

## 공개 중지

- 영상의 `status`가 `hidden`이 된다([video-metadata.md](video-metadata.md)). 목록, 검색, 시청 화면에서 사라지고, 올린 사람이 다시 공개할 수 없다.
- 파일은 지우지 않아서 다시 공개할 수 있다. 저작권 신고처럼 완전히 없애야 하면 파일도 따로 지운다.

## 이용 정지

- 바로 로그아웃되고, 다시 로그인하면 `403` `suspended`다. 방송도 시작할 수 없다.
- 이미 올린 영상은 그대로 보인다. 관리자는 정지할 수 없다.
- 정지할 때 `reason`을 꼭 보낸다: `저작권 침해`, `부적절한 영상`, `다른 사람을 괴롭히는 글`, `스팸이나 광고`, `그 밖의 이용약관 위반` 가운데 하나. 그 밖의 값은 `422`다.
- 사유는 정지된 사람이 로그인할 때 보이고([login.md](login.md)), 사용자 목록의 `suspended_reason`에도 나온다. 다시 허용하면 지운다.
- 사유를 적기 전에 정지한 계정은 `suspended_reason`이 `null`이다. 로그인 화면은 사유 없이 정지됐다고만 알린다.
- **배포하기 전에** 운영 DB에 `backend/src/modules/users/schema.sql`을 넣는다. 칸이 없으면 관리자 화면의 사용자 목록과 정지된 계정의 로그인이 오류가 난다.

## 서비스 현황

`GET /admin/stats?hours=24`

- `hours`는 `1`, `24`(기본), `168`, `720` 가운데 하나다. 그 밖의 값은 `422`다.
- 디스코드 현황 카드도 같은 숫자를 쓴다. 브라우저는 두 API의 응답을 저장하지 않는다(`no-store`).

| 칸 | 내용 |
| --- | --- |
| `now`, `since` | 지금 시각, 세기 시작한 시각 |
| `problems` | 사람이 봐야 할 것. `text`(보여 줄 글), `server`(`main` \| `live` \| `null`), `to`(자세한 내용이 있는 곳). 없으면 빈 목록이다 |
| `api` | `calls`, `errors`(5xx), `rejected`(4xx), `p95_ms`, `peak`(가장 바빴던 5분), `started_at`, `db_ms`, `counting`(기록이 하나라도 있는지) |
| `routes`, `errors` | 주소별 요청 수와 응답 시간, 주소와 상태 코드별 오류 수 |
| `series` | 차트용. `at`, `api_calls`, `api_errors`, `ai_calls`, `ai_cost_usd`. 막대 길이는 `hours` 차례대로 5분, 1시간, 6시간, 1일이다 |
| `ai`, `jobs` | 모델별 AI 호출 수와 비용, AI 작업의 종류와 상태별 개수 |
| `servers` | `main`과 `live`의 마지막 상태. `running`은 2분 30초 안에 기록이 있었는지다. 한 번도 켜지 않은 서버는 없다 |
| `server_series` | 서버별 차트용. 꺼져 있던 때는 `0`이 아니라 `null`이다 |

`GET /admin/aws`

```json
{
  "fetched_at": "2026-12-31T05:54:02Z",
  "data": {
    "month_usd": "12.34", "credit_usd": "-12.34",
    "days": [{ "day": "2026-12-31", "usd": "1.23" }],
    "services": [{ "name": "Amazon CloudFront", "usd": "1.23" }],
    "traffic": { "video_bytesdownloaded": 1000, "video_requests": 10, "site_bytesdownloaded": 1000, "site_requests": 10 }
  },
  "error": null
}
```

- 금액은 달러이고 글자로 준다. `credit_usd`는 깎아 준 돈이라 음수다. `days`는 최근 31일, 나머지는 이번 달이다.
- 화면을 열 때 전송량은 1시간, 비용은 하루가 지났으면 AWS에 다시 묻는다. `fetched_at`은 **비용**을 받은 시각이다.
- 다시 묻다가 실패해도 `200`이고, `error`에 오류 이름이, `data`에 전에 받은 값이 있다. 한 번도 받지 못했으면 `data`는 `null`이다.

## 신고하기

`POST /videos/{video_id}/reports`

```json
{ "reason": "저작권 침해", "detail": "제 영상이에요." }
```

- `reason`: `자막이 나오지 않음`, `해설이 화면과 다름`, `저작권 침해`, `번쩍이는 장면`, `부적절한 내용`, `기타` 가운데 하나. `detail`은 500자까지이고 비워도 된다.
- 성공하면 `204`다. 공개되지 않은 영상은 `404`, 한 사람이 10분에 10번을 넘으면 `429`다.
- 누가 신고했는지는 관리자에게도 보여 주지 않는다.
