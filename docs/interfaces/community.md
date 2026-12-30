# 조회수·좋아요·구독·댓글 API

- 상태: **초안** (2026-12-28). PM이 승인하면 확정한다.
- 담당: DB·서비스 / 쓰는 사람: PM(화면)
- 이슈: #95. 주소, 목록, 로그인, 오류 형식은 [I9](../api/conventions.md)를 따른다.

좋아요, 구독, 댓글을 서버에 저장하고, 조회수를 센다. 화면은 `frontend/src/data/community.ts`와 `features/comments/useComments.ts`에서 부른다.
서버에서 로그인을 켰을 때만(`LOGIN_ENABLED=true`) 열린다.

| 주소 | 로그인 | 보내는 것 | 받는 것 |
| --- | --- | --- | --- |
| `POST /videos/{video_id}/views` | 아니요 | `{"viewer_id": "UUID"}` | `{"view_count": 121}` |
| `GET /videos/{video_id}/reactions` | 선택 | | 아래 "좋아요와 구독" |
| `PUT /videos/{video_id}/vote` | 예 | `{"vote": "like"}` | 위와 같음 |
| `GET /channels/{id}/subscription` | 선택 | | 아래와 같음 |
| `PUT /channels/{id}/subscription` | 예 | | `{"subscribed": true, "subscriber_count": 8}` |
| `DELETE /channels/{id}/subscription` | 예 | | 위와 같음 |
| `GET /subscriptions?page=&size=` | 예 | | `channel` 목록. 최근에 구독한 순서 |
| `GET /videos/{video_id}/comments?sort=&page=&size=` | 선택 | | 아래 "댓글" |
| `POST /videos/{video_id}/comments` | 예 | `{"text": "좋아요", "parent_id": null}` | 저장한 댓글 1개 |
| `PATCH /comments/{id}` | 예, 내 댓글만 | `{"text": "고친 글"}` | 고친 댓글 1개 |
| `DELETE /comments/{id}` | 예, 내 댓글만 | | `204`, 본문 없음 |
| `PUT /comments/{id}/vote` | 예 | `{"vote": "like"}` | 그 댓글 1개 |

"선택"은 로그인하지 않아도 되지만, 토큰을 보내면 내가 누른 것(`my_vote`, `subscribed`, `mine`)까지 알려 준다는 뜻이다. 기간이 끝난 토큰을 보내면 다른 API처럼 `401`이다.

## 조회수

- 화면은 재생을 시작할 때 한 번 부른다.
- `viewer_id`는 화면이 `crypto.randomUUID()`로 한 번 만들어 브라우저에 저장해 두고 계속 쓰는 값이다. 이름이나 계정을 넣지 않는다.
- 같은 `viewer_id`는 영상마다 24시간에 한 번만 센다. 이미 셌으면 오류가 아니라 지금 조회수를 보낸다.

## 좋아요와 구독

```json
{ "subscribed": true, "subscriber_count": 8, "like_count": 12, "my_vote": "like" }
```

- `vote`와 `my_vote`는 `like`, `dislike`, `null` 가운데 하나다. `null`을 보내면 취소한다.
- `like_count`에는 내가 누른 것도 들어 있다. 화면에서 1을 더하지 않는다.
- 싫어요 수는 보내지 않는다.
- 구독은 채널 이름이 아니라 `channel.id`로 한다. 이름은 겹칠 수 있다.

## 댓글

```json
{
  "items": [
    {
      "id": 31,
      "name": "체험 1",
      "text": "설명이 차분해서 좋네요.",
      "like_count": 3,
      "my_vote": null,
      "mine": false,
      "created_at": "2026-12-28T06:00:00Z",
      "edited_at": null,
      "replies": []
    }
  ],
  "next_page": null,
  "total": 1
}
```

- `sort`는 `popular`(좋아요가 많은 순서, 기본값)와 `recent`(최신순)다. 답글은 항상 쓴 순서다.
- `replies`의 답글도 모양이 같고 `replies`만 없다. 댓글 1개를 받는 API도 `replies`를 보내지 않는다.
- `total`은 답글까지 더한 수다.
- `text`는 앞뒤 빈칸을 뺀 1~1,000자다. 벗어나면 `422`다.
- 댓글과 답글은 한 사람이 1분에 10개까지 쓸 수 있다. 넘으면 `429` `too_many_requests`다.
- 답글에는 답글을 달 수 없다. `parent_id`가 답글이거나 다른 영상의 댓글이면 `404` `not_found`다.
- 댓글을 지우면 딸린 답글도 함께 지워진다.
- 남의 댓글을 고치거나 지우려 하면 `403` `forbidden`이다. 화면은 `mine`이 `true`일 때만 [수정]과 [삭제]를 보여 준다.

## 여기에 없는 것

- 댓글 신고, 관리자가 남의 댓글 지우기, 새 댓글 알림
- 구독한 채널의 새 영상만 모아 받기: 화면은 영상 목록에서 고른다.
