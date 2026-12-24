# I6. 검색·시청 기록 API

- 상태: **초안** (2026-12-24)
- 담당: 준우(검색), 혜성(로그인·시청 기록) / 쓰는 사람: 상균(화면), 준우(음성 명령)
- 주소, 목록, 오류의 공통 모양은 I9(`docs/api/conventions.md`)를 따른다.

## 검색

`GET /api/v1/search?q=`는 준우가 #78에서 적는다.

## 로그인

가입하지 않고 체험 계정으로 로그인한다. 계정은 `demo1`부터 `demo5`까지 5개이고 비밀번호가 없다.

`POST /api/v1/login`

```json
{ "account": "demo1" }
```

```json
{
  "token": "...",
  "expires_at": "2027-01-01T03:00:00Z",
  "user": { "id": 1, "account": "demo1", "name": "체험 1", "is_admin": false }
}
```

- 로그인이 필요한 API에는 `Authorization: Bearer {token}` 머리글을 보낸다.
- 토큰은 7일 동안 쓸 수 있다. 끝나면 `401`이 오고, 다시 로그인하면 된다. 시청 기록은 그대로 남는다.
- 없는 계정이거나 비밀번호가 틀리면 `401` `login_required`다.
- **같은 체험 계정을 고른 사람끼리는 시청 기록이 함께 보인다.** 화면에서 미리 알려야 한다.
- 관리자는 `{"account": "admin", "password": "..."}`로 로그인한다. 비밀번호는 저장소에 적지 않는다.

## 시청 기록

두 API 모두 로그인이 필요하다. 로그인한 사람의 기록만 읽고 쓴다.

### `POST /api/v1/history`: 보던 위치 저장

```json
{ "video_id": "abc", "position_ms": 42000 }
```

```json
{ "video_id": "abc", "position_ms": 42000, "watched_at": "2026-12-25T03:00:00Z" }
```

- 영상마다 마지막 위치 하나만 남는다. 다시 보내면 바뀐다.
- 영상이 없거나 공개 전이면 `404` `video_not_found`다.
- `position_ms`가 음수이거나 값이 빠지면 `422`다.

### `GET /api/v1/history`: 시청 기록 목록

```json
{
  "items": [
    { "video": { "video_id": "abc", "title": "..." }, "position_ms": 42000, "watched_at": "2026-12-25T03:00:00Z" }
  ],
  "next_page": null
}
```

- 최근에 본 순서다. `page`와 `size`로 나눠 받는다.
- `video`에는 I1의 영상 정보가 모두 들어 있어서, 화면이 영상마다 다시 요청하지 않아도 된다.
- 공개가 취소된 영상은 목록에서 빠진다.
- "저번에 보던 거 틀어줘"는 `GET /api/v1/history?size=1`의 첫 번째 영상을 `position_ms`부터 재생한다. `items`가 비어 있으면 본 영상이 없는 것이다.
