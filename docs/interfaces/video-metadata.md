# I1. 영상 메타데이터 형식

- 상태: **초안** (2026-12-21). 음성·검색 담당과 PM이 승인하면 확정한다.
- 담당: DB·서비스 / 쓰는 사람: 음성·검색 담당(검색), PM(화면)
- 기준: 12월 21일 기획 초안, 와이어프레임 v0.7
- 시간은 **ms**, 날짜와 시각은 ISO 8601(UTC)로 적는다.

영상 1개의 정보를 홈, 검색 결과, 시청, 채널, 스튜디오 화면이 모두 이 형식으로 주고받는다.

## 필드

| 필드 | 형식 | 비어도 되나 | 설명 |
| --- | --- | --- | --- |
| `video_id` | 글자 | 아니요 | 영상마다 하나뿐인 값. 서버가 만든다 |
| `origin` | `upload` \| `collected` | 아니요 | 크리에이터가 올린 영상인지, 시연용으로 수집한 영상인지 |
| `title` | 글자 | 아니요 | 제목 |
| `description` | 글자 | 아니요 | 설명. 없으면 `""` |
| `channel` | `{id, handle, name, picture_url, youtube_subscribers}` | 아니요 | 올린 채널. 아래 "채널" |
| `category` | 글자 | 아니요 | 분류 1개. 아래 "분류"의 값만 쓴다 |
| `tags` | 글자 목록 | 아니요 | 검색에 쓰는 말: 출연자, 인물, 주제. 없으면 `[]` |
| `series_title` | 글자 | 예 | 시리즈 이름. 시리즈가 아니면 `null` |
| `episode` | 정수 | 예 | 회차. 시리즈가 아니면 `null` |
| `status` | 아래 표 | 아니요 | 영상의 상태 |
| `tracks` | `{description, captions}` | 아니요 | 음성 해설과 자막을 만드는 작업의 상태. 아래 표 |
| `view_count` | 정수 | 아니요 | 조회수. 처음에는 `0` |
| `created_at` | 시각 | 아니요 | 올리기 시작한 시각 |
| `published_at` | 시각 | 공개 전 | 공개한 시각. 화면의 "3일 전"은 이 값으로 계산한다 |
| `duration_ms` | 정수 | 공개 전 | 길이. 변환이 끝나야 알 수 있다 |
| `has_audio` | 참/거짓 | 공개 전 | 들리는 소리가 있는지. `false`면 자막을 만들지 않는다 |
| `thumbnail_url` | 주소 | 공개 전 | 썸네일 그림 |
| `playback_url` | 주소 | 공개 전 | HLS 재생목록(`.m3u8`). 주소 규칙은 I5를 따른다 |
| `reviewed_at` | 시각 | 예 | 올린 사람이 편집 창에서 확인하고 공개한 시각. 수집한 영상은 `null` |
| `source_url` | 주소 | 올린 영상 | 수집한 영상의 원본 주소 |
| `license` | 글자 | 올린 영상 | 수집한 영상의 이용 조건. 아래 "이용 조건"의 값만 쓴다 |
| `license_url` | 주소 | 예 | 이용 조건 원문. 저작권이 만료된 영상처럼 원문이 없으면 `null` |
| `credit` | 글자 | 올린 영상 | 화면에 그대로 보여 줄 출처 한 줄: `제목 / 올린 사람 / 이용 조건 / 원본 주소` |
| `can_make_captions` | 참·거짓 | 아니요 | 자막이 없을 때 만들어 달라고 할 수 있는지. 서버가 정한다 |

"공개 전"은 공개되기 전까지만 `null`일 수 있고, 공개된 영상에는 꼭 있어야 한다는 뜻이다.
"올린 영상"은 `origin`이 `upload`일 때만 `null`이라는 뜻이다.

### `channel`: 채널

- `id`와 `name`은 꼭 있고, 나머지는 `null`일 수 있다. 우리 이용자의 채널은 `picture_url`과 `youtube_subscribers`가 `null`이다.
- `picture_url`: 프로필 사진. 유튜브 서버의 주소라서 사진이 바뀌면 열리지 않을 수 있다. 그때는 `null`일 때처럼 이름의 첫 글자를 보여 준다. `<img referrerpolicy="no-referrer">`로 넣는다.
- `youtube_subscribers`: 영상을 모을 때 한 번 가져온 **유튜브**의 구독자 수. 화면은 여기에 우리 서비스의 구독자 수([community.md](community.md)의 `subscriber_count`)를 더해 "구독자 24,601명"처럼 하나로 적는다.
- `GET /channels/{id}`는 이 값 다섯 개를 그대로 준다. 채널 소개는 개인 연락처가 남아 있을 수 있어서 API로 주지 않는다.

### `status`: 영상의 상태

| 값 | 뜻 | 시청자에게 보이나 |
| --- | --- | --- |
| `uploading` | 파일을 올리는 중 | 아니요 |
| `processing` | 영상을 변환하는 중 | 아니요 |
| `review` | 변환이 끝남. 올린 사람이 편집 창에서 확인하고 [공개]를 누르기를 기다림 | 아니요 |
| `published` | 공개됨 | **예** |
| `hidden` | 관리자가 공개를 멈춤. 관리자만 다시 공개할 수 있다([admin.md](admin.md)) | 아니요 |
| `failed` | 올리기나 변환에 실패함 | 아니요 |

올린 영상은 항상 `uploading → processing → review → published` 순서로 바뀐다. (2026-12-28에 바꿈: 검수를 건너뛰는 설정은 두지 않는다)

- 영상 변환이 끝나면 바로 `review`가 되고 편집 창을 연다. 해설과 자막은 그때부터 만들기 시작하므로, `tracks`를 보고 "만드는 중"으로 보여 주다가 `done`이 되면 채운다.
- 해설이나 자막이 `failed`여도 공개할 수 있다.
- 올리기, 고치기, 공개 API는 [upload.md](upload.md)에 있다.

### `category`: 분류

아래 가운데 하나만 쓴다. 수집한 영상의 분류를 기준으로 정했다. 와이어프레임 v0.7의 분류는 예시였다.

드라마, 다큐, 뉴스, 교육, 예능, 스포츠, 연예, 기타

2026-12-23에 더함: 요리, 게임, 음악, 여행, 연예·일상, 나레이션

2026-12-31에 더함: 버튜버. 수집할 때의 `genre`가 `vtuber`인 영상이다.

수집한 영상에는 예능과 연예를 쓰지 않고 `연예·일상`으로 넣었다. `나레이션`은 화면 위에 설명하는 목소리가 깔리는 영상이다.

### `license`: 이용 조건

수집한 영상은 아래 값만 넣는다. 변경 금지(ND, 공공누리 3·4유형)는 해설과 자막을 붙일 수 없어서 넣지 않는다.

| 값 | 뜻 | 화면에 출처 표시 |
| --- | --- | --- |
| `CC BY 2.0`, `CC BY 3.0`, `CC BY 4.0` 등 | 출처를 적으면 고쳐 써도 된다 | **꼭** |
| `KOGL Type 1` | 공공누리 1유형. 출처를 적으면 고쳐 써도 된다 | **꼭** |
| `CC0` | 만든 사람이 권리를 포기했다 | 권장 |
| `Public domain` | 저작권이 만료됐거나 없다 | 권장 |

### `tracks`: 해설과 자막의 상태

값은 I4를 따른다: `queued`, `processing`, `done`, `failed`. 작업을 만들기 전에는 `null`이다.

| 화면 | 쓰는 방법 |
| --- | --- |
| 올리기 창의 진행 상태 | 해설과 자막을 따로 보여 준다 |
| 시청 화면의 [해설]·[자막] 버튼 | `done`일 때만 켤 수 있다 |
| 소리가 없는 영상 (`has_audio`가 `false`) | 자막 작업을 만들지 않는다. `captions`는 계속 `null`이다 |
| "크리에이터가 검수함" 표시 | `reviewed_at`이 있을 때만 보여 준다. 없으면 "AI가 만듦"으로 보여 준다 |

해설 내용은 I2, 자막 내용은 I3에서 정한다.

## 예시

검수하고 공개한 영상:

```json
{
  "video_id": "v_8f3k2m",
  "origin": "upload",
  "title": "요리 초보도 30분이면 끝나는 저녁 3가지",
  "description": "재료 손질부터 마무리까지 한 번에 따라 하는 저녁 세 가지입니다.",
  "channel": { "id": 1, "handle": "@집밥연구소", "name": "집밥연구소", "picture_url": null, "youtube_subscribers": null },
  "category": "기타",
  "tags": ["집밥", "초보"],
  "series_title": null,
  "episode": null,
  "status": "published",
  "tracks": { "description": "done", "captions": "done" },
  "view_count": 120,
  "created_at": "2026-12-18T03:00:00Z",
  "published_at": "2026-12-18T05:20:00Z",
  "duration_ms": 754000,
  "has_audio": true,
  "thumbnail_url": "https://cdn.example.com/v/v_8f3k2m/thumb.jpg",
  "playback_url": "https://cdn.example.com/v/v_8f3k2m/index.m3u8",
  "reviewed_at": "2026-12-18T05:18:00Z",
  "source_url": null,
  "license": null,
  "license_url": null,
  "credit": null
}
```

올린 뒤 해설을 만들고 있는 영상:

```json
{
  "video_id": "v_2p7x9q",
  "origin": "upload",
  "title": "5분 반찬 3종",
  "description": "",
  "channel": { "id": 1, "handle": "@집밥연구소", "name": "집밥연구소", "picture_url": null, "youtube_subscribers": null },
  "category": "기타",
  "tags": ["집밥", "초보"],
  "series_title": null,
  "episode": null,
  "status": "processing",
  "tracks": { "description": "processing", "captions": "done" },
  "view_count": 0,
  "created_at": "2026-12-21T01:00:00Z",
  "published_at": null,
  "duration_ms": 312000,
  "has_audio": true,
  "thumbnail_url": null,
  "playback_url": null,
  "reviewed_at": null,
  "source_url": null,
  "license": null,
  "license_url": null,
  "credit": null
}
```

수집해서 공개한 영상:

```json
{
  "video_id": "1rP5pkH9Xdo",
  "origin": "collected",
  "title": "피아골(1955) 복원본 -Piagol (Pi-agol) Restoration Ver",
  "description": "2016년도에 복원한 영화입니다. 감독: 이강천",
  "channel": { "id": 2, "handle": "@koreanfilm", "name": "한국고전영화 Korean Classic Film", "picture_url": null, "youtube_subscribers": null },
  "category": "드라마",
  "tags": ["이강천", "노경희", "이예춘"],
  "series_title": null,
  "episode": null,
  "status": "published",
  "tracks": { "description": "done", "captions": "done" },
  "view_count": 0,
  "created_at": "2026-12-21T07:00:00Z",
  "published_at": "2026-12-22T01:00:00Z",
  "duration_ms": 6505501,
  "has_audio": true,
  "thumbnail_url": "https://cdn.example.com/v/1rP5pkH9Xdo/thumb.jpg",
  "playback_url": "https://cdn.example.com/v/1rP5pkH9Xdo/index.m3u8",
  "reviewed_at": null,
  "source_url": "https://www.youtube.com/watch?v=1rP5pkH9Xdo",
  "license": "Public domain",
  "license_url": null,
  "credit": "피아골(1955) 복원본 -Piagol (Pi-agol) Restoration Ver / 한국고전영화 Korean Classic Film / Public domain / https://www.youtube.com/watch?v=1rP5pkH9Xdo"
}
```

앞의 두 예시는 모두 지어낸 값이다. 세 번째는 실제로 수집한 영상이고, `channel`의 `id`·`handle`, 상태, 시각, CDN 주소는 지어냈다. 설명은 줄였고 `tags`는 원래 설명에서 골랐다.

## 규칙

1. 홈, 검색, 채널 목록에는 `published`만 나온다. 공개 전 영상은 올린 사람만 스튜디오에서 본다.
2. 수집한 영상은 `source_url`이 같으면 같은 영상으로 보고 다시 넣지 않는다.
3. 수집한 영상은 `source_url`, `license`, `credit`, 채널 이름이 없으면 넣지 않는다.
4. 시청 화면은 영상 설명란 안에 수집한 영상의 `credit`을 보여 주고, `license_url`이 있으면 링크로 건다. 해설과 자막을 붙였으므로 "AI 해설·자막 추가"도 함께 적는다.
5. 필드를 더하는 것은 알리고 바로 하고, 빼거나 이름을 바꾸는 것은 음성·검색 담당과 PM이 승인한 뒤에 한다.

## 여기에 없는 것

- 라이브 방송 정보: I5에서 정한다.
- 좋아요 수, 댓글, 구독자 수: [community.md](community.md)에서 정한다.

## 스케줄의 I1과 다른 점

스케줄은 수집한 드라마를 기준으로 적었고, 지금 기획은 누구나 올리는 플랫폼이라 아래처럼 바꿨다. 승인이 필요하다.

| 스케줄에 있는 필드 | 이 문서 | 까닭 |
| --- | --- | --- |
| 공식 채널 여부 | 뺌 | 올린 영상에는 공식 채널이라는 구분이 없다 |
| 업로드일 | `created_at`, `published_at` | 올린 때와 공개한 때가 다르다 |
| 장르 태그 | `category` 1개 | 화면에서 분류를 하나만 고른다 |
| 등장인물·출연 태그 | `tags` | 요리 영상처럼 출연자가 없는 영상도 있다 |
| 시리즈명·회차 | `series_title`, `episode` | "○○ 21회 틀어줘"를 계속 지원한다. 시리즈가 아니면 둘 다 `null`이다 |

## 승인 전에 확인할 것

- [x] 음성·검색 담당: `tags`로 검색이 된다. "○○ 21회 틀어줘"를 계속 지원하므로 `series_title`, `episode`를 더했다.
- [x] PM: 분류 이름은 위의 8개로 시작한다.
- [x] PM: `credit`과 "AI 해설·자막 추가"는 시청 화면의 영상 설명란에 보여 준다.
- [ ] AI 해설·소리 시각화 담당: 소리가 없는 영상은 자막 작업을 만들지 않는 것에 동의하는가?
