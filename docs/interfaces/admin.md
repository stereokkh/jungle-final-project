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
| `POST /admin/users/{id}/suspend`, `/restore` | 이용 정지, 다시 허용 | 사용자 관리 |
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

## 신고하기

`POST /videos/{video_id}/reports`

```json
{ "reason": "저작권 침해", "detail": "제 영상이에요." }
```

- `reason`: `자막이 나오지 않음`, `해설이 화면과 다름`, `저작권 침해`, `번쩍이는 장면`, `부적절한 내용`, `기타` 가운데 하나. `detail`은 500자까지이고 비워도 된다.
- 성공하면 `204`다. 공개되지 않은 영상은 `404`, 한 사람이 10분에 10번을 넘으면 `429`다.
- 누가 신고했는지는 관리자에게도 보여 주지 않는다.
