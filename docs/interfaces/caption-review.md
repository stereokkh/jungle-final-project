# 자막 검수 API

- 상태: **초안** (2026-12-31, #327)
- 담당: 정혁(`backend/src/modules/sound/review.py`) / 쓰는 사람: 자막 검수 화면(`frontend/src/review/`, 주소는 `/review.html`)
- 모든 주소 앞에 `/api/v1`이 붙는다. 오류 모양은 [conventions.md](../api/conventions.md)를, 자막 줄의 뜻은 [sound-caption.md](sound-caption.md)를 따른다.

AI가 만든 자막에서 필요 없는 줄을 지우고 틀린 글을 고친다. AI가 처음 쓴 글은 따로 남겨 두어서, 지운 줄을 되살릴 수 있다. 줄의 시각을 바꾸거나 줄을 새로 더하는 것은 없다.

| API | 보내는 것 | 하는 일 |
| --- | --- | --- |
| `GET /admin/captions` | `page`(1~10,000, 안 보내면 `1`), `size`(1~100, 안 보내면 `50`) | 시청자에게 나가는 자막 목록. 검수하지 않은 것이 먼저, 그 안에서는 새것이 먼저다 |
| `GET /admin/captions/{track_id}` | | 자막 하나의 모든 줄. 지운 줄도 들어 있다 |
| `PUT /admin/captions/{track_id}` | `version`, `edits`, `reviewed` | 바꾼 줄만 저장한다 |

세 API 모두 관리자로 로그인해야 한다. 답은 브라우저에 저장하지 않는다(`Cache-Control: no-store`).

## 목록

```json
{
  "items": [
    { "trackId": 12, "videoId": "v_1a2b3c4d5e6f", "title": "된장찌개 끓이기", "reviewed": false, "lines": 3 }
  ],
  "next_page": null
}
```

`lines`는 지금 시청자에게 보이는 줄 수다. 지운 줄은 세지 않는다.

## 자막 하나

`GET`과 `PUT`이 같은 모양으로 답한다.

```json
{
  "trackId": 12,
  "videoId": "v_1a2b3c4d5e6f",
  "title": "된장찌개 끓이기",
  "playbackUrl": "https://example.com/index.m3u8",
  "version": 2,
  "reviewed": true,
  "cues": [
    { "id": 1, "startMs": 0, "endMs": 2000, "cueType": "dialogue", "speaker": null, "aiText": "불을 줄여요", "text": "불을 꺼요", "unsure": false },
    { "id": 2, "startMs": 3000, "endMs": 4000, "cueType": "sfx", "speaker": null, "aiText": "[쿵 소리]", "text": null, "unsure": true },
    { "id": 3, "startMs": 5000, "endMs": 6000, "cueType": "bgm", "speaker": null, "aiText": "[♬ 음악]", "text": "[♬ 음악]", "unsure": false }
  ]
}
```

| 필드 | 형식 | 비어도 되나 | 설명 |
| --- | --- | --- | --- |
| `playbackUrl` | 글자 | 예 | 검수하면서 들을 영상 주소. `null`이면 글만 고칠 수 있다 |
| `version` | 정수 | 아니요 | 저장할 때 그대로 돌려보낸다. 바뀐 것이 저장될 때마다 1씩 오른다 |
| `reviewed` | 참·거짓 | 아니요 | 검수를 마쳤는지 |
| `cues[].aiText` | 글자 | 아니요 | AI가 처음 쓴 글. 고쳐도 바뀌지 않는다 |
| `cues[].text` | 글자 | 예 | 지금 글. `null`이면 지운 줄이다 |
| `cues[].unsure` | 참·거짓 | 아니요 | AI가 약하게 들은 소리. 화면에서 "확인 필요"로 보여 준다 |

## 저장

위의 답은 `version`이 `1`일 때 아래를 보낸 결과다.

```json
{
  "version": 1,
  "edits": [
    { "id": 1, "text": "불을 꺼요" },
    { "id": 2, "text": null }
  ],
  "reviewed": true
}
```

- 세 칸을 모두 보낸다. `edits`에는 바꾼 줄만 넣는다. 보내지 않은 줄은 그대로다. 바꾼 줄 없이 검수만 마칠 때는 `[]`를 보낸다.
- 지운 줄을 되살리려면 그 줄의 글을 다시 보낸다. `aiText`를 보내면 AI가 만든 줄이 단어의 시각과 움직임까지 그대로 돌아온다.
- `text`는 200자까지다. 줄바꿈과 이어진 빈칸은 한 칸으로 줄인다.
- 효과음과 음악은 서버가 괄호를 맞춘다. 효과음에 `문 닫는 소리`를 보내면 `[문 닫는 소리]`, 음악에 `잔잔한 음악`을 보내면 `[♬ 잔잔한 음악]`이 된다.
- 글을 고친 줄은 단어의 시각과 움직임이 없어진다. 새 글과 맞지 않기 때문이다.
- 저장하면 시청자에게 바로 나간다. `reviewed`가 `true`면 화면의 "AI가 만든 자막 (검수 전)"이 "AI가 만들고 사람이 검수한 자막"으로 바뀐다.
- 검수했거나 고친 자막은 자막 프로그램이 다시 만들어도 덮어쓰지 않는다.

## 오류

| 상황 | 상태 코드 |
| --- | --- |
| 로그인하지 않음 | `401` `login_required` |
| 관리자가 아님 | `403` `forbidden` |
| 없는 `track_id` | `404` `captions_not_found` |
| 여는 동안 다른 사람이 먼저 저장함. 다시 받아서 고친다 | `409` `conflict` |
| 없는 줄 번호, 빈 글(`[♬ ]`처럼 괄호만 있는 것도), 200자를 넘는 글, 빠진 칸, 범위를 벗어난 `page`와 `size` | `422` `invalid_request` |
