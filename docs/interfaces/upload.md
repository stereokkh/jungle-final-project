# 영상 올리기와 편집 창 API

- 상태: **초안** (2026-12-28). 해설, 자막, 화면 담당이 확인하면 확정한다.
- 담당: DB·서비스 / 쓰는 사람: 스튜디오와 편집 창을 만드는 사람
- 모두 로그인해야 하고, **내 영상만** 보고 고칠 수 있다. 남의 영상은 `404`다.
- 영상의 모양은 I1과 같고, `fail_reason`(실패한 까닭, 없으면 `null`)만 더 있다.

```text
① 정보 보내기 → ② 파일을 S3에 올리기 → ③ 다 올렸다고 알리기 → ④ 변환 기다리기 → ⑤ 편집 창 → ⑥ 공개
   uploading                               processing               review          published
```

| 순서 | 요청 | 하는 일 |
| --- | --- | --- |
| ① | `POST /api/v1/studio/videos` | 제목, 분류, 파일 크기를 보내면 파일을 올릴 주소를 준다 |
| ② | `POST {url}` | 파일을 S3에 바로 올린다. 우리 서버를 거치지 않는다 |
| ③ | `POST /api/v1/studio/videos/{video_id}/uploaded` | 변환을 시작한다 |
| ④ | `GET /api/v1/studio/videos/{video_id}` | `status`가 `review`나 `failed`가 될 때까지 5초마다 부른다 |
| ⑤ | `PATCH /api/v1/studio/videos/{video_id}` | `title`, `description`, `category`, `tags` 가운데 보낸 것만 바꾼다 |
| ⑥ | `POST /api/v1/studio/videos/{video_id}/publish` | 시청자에게 공개한다 |
| | `DELETE /api/v1/studio/videos/{video_id}` | 내 영상을 지운다. 성공하면 `204`. 아래 "영상 지우기" |
| | `GET /api/v1/studio/videos?page=1&size=20` | 내 영상 목록. 최근 것부터, 모든 상태 |

해설과 자막의 내용을 고치는 API는 여기에 없다. I2, I3 담당이 정한다.

## 파일 올리기

```js
const { video_id, url, fields } = await post('/api/v1/studio/videos', {
  title: '김치찌개', category: '요리', size_bytes: file.size, // description, tags는 없어도 된다
})
const form = new FormData()
for (const [name, value] of Object.entries(fields)) form.append(name, value)
form.append('file', file) // 꼭 맨 뒤에 넣는다
await fetch(url, { method: 'POST', body: form }) // 성공하면 204. 진행률이 필요하면 XMLHttpRequest를 쓴다
await post(`/api/v1/studio/videos/${video_id}/uploaded`)
```

S3로 보내는 요청에는 로그인 토큰(`Authorization`)을 넣지 않는다. 넣으면 S3가 거절한다.

## 한도와 오류

| 한도 | 넘으면 |
| --- | --- |
| 파일 2GB | `422` `invalid_request` |
| 한 사람이 하루(24시간)에 5개. 지운 영상도 센다 | `429` `too_many_requests` |
| 영상 길이 30분 | 변환하지 않고 `failed` |
| 서비스 전체에서 하루에 200분 | 변환하지 않고 `failed`. 변환 비용이 커지지 않게 막는다 |
| 올릴 주소는 1시간 동안 쓸 수 있음 | S3가 `403`을 준다. ①부터 다시 한다 |

| 오류 | 뜻 |
| --- | --- |
| `409` `file_missing` | 파일이 아직 S3에 없는데 ③을 불렀다 |
| `409` `still_converting` | 변환 중인 영상을 지우려고 했다 |
| `409` `not_ready` | 변환이 끝나지 않았거나 실패한 영상을 공개하려고 했다 |

`failed`면 `fail_reason`을 그대로 보여 주고 새로 올리게 한다.

## 영상 지우기

올린 영상과 방송의 다시보기를 같은 API로 지운다. **되돌릴 수 없으니** 화면에서 한 번 더 묻는다.

- 목록, 검색, 채널에서 바로 사라진다. 해설, 자막, 댓글, 시청 기록도 함께 지운다.
- 원본과 변환한 파일, 방송 조각을 지우고 CloudFront에 남은 사본도 지운다. 전에 쓰던 재생 주소는 몇 분 안에 막힌다.
- 이미 내려받은 부분은 보던 사람의 브라우저에 남아 있을 수 있다.
- 변환 중에는 `409` `still_converting`이다. 끝나거나 실패한 뒤에 지운다.
- 다시보기는 만들어진 뒤에만 지울 수 있다. 방송이 끝나고 1~2분은 목록에 없다.
- 한꺼번에 많이 지우면 `503`이다. `error.message`를 보여 주고 몇 분 뒤에 다시 하게 한다.

## 알아둘 점

- 공개하기 전에도 `playback_url`을 아는 사람은 재생할 수 있다. 주소를 맞히기는 어렵지만, 남에게 보여 주지 않는다.
- 소리 트랙이 있으면 조용한 영상이어도 `has_audio`가 `true`다.
- 체험 계정은 비밀번호가 없어서 영상을 올릴 수 없다(`403` `forbidden`). 회사 계정과 관리자만 올린다.
