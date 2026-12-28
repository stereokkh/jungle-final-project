# I3. 소리 자막 형식

- 상태: **완성 v1** (2026-12-22). 건호와 상균이 승인하면 확정한다.
- 담당: 정혁 / 쓰는 사람: 건호(해설 배치), 상균(플레이어·화면)
- 시간은 **ms 정수**로 적는다.

대사, 효과음, 배경음악 자막을 플레이어와 해설 배치가 모두 이 형식으로 받는다.

```text
소리 분류(classify_sound.py) + 대사 받아쓰기(STT) → 연출 변환기(agent_style_mapper.py) → I3 JSON → 플레이어, 해설 배치
```

## 요청과 응답

| 요청 | 응답 |
| --- | --- |
| `GET /api/v1/videos/{video_id}/captions` | 아래 JSON |
| `GET /api/v1/videos/{video_id}/captions?format=vtt` | WebVTT (`text/vtt; charset=utf-8`) |

`video_id`는 I1의 값이다. 시청 화면은 영상 id만 알기 때문에 영상을 기준으로 주소를 정했다.

| 상황 | 상태 코드 | 화면이 할 일 |
| --- | --- | --- |
| 자막이 있음 | `200` + `ETag` | 자막을 보여 준다 |
| 받은 뒤 바뀌지 않음 (`If-None-Match`가 같음) | `304`, 본문 없음 | 갖고 있는 자막을 쓴다 |
| 자막은 만들었는데 보여 줄 줄이 없음 | `200`, `cues`는 `[]` | 자막 없이 재생한다 |
| 영상은 있는데 자막이 없음: 만드는 중, 실패, 소리가 없는 영상 | `404` `captions_not_found` | 영상은 그대로 재생하고 [자막] 버튼을 끈다. 오류 창은 띄우지 않는다 |
| 영상이 없거나 공개 전 | `404` `video_not_found` | "영상을 찾을 수 없습니다" 화면을 보여 준다 |

- 화면은 I1의 `tracks.captions`가 `done`일 때만 요청한다. 만드는 중인지 실패했는지도 그 값으로 안다.
- 소리가 없는 영상(`has_audio`가 `false`)은 자막 작업을 만들지 않는다. 그래서 요청하면 `404` `captions_not_found`다.
- 오류 본문의 모양은 I9, 작업과 캐시의 규칙은 I4를 따른다. `?format=vtt`로 요청해도 오류 본문은 JSON이고, 오류 응답에는 `Cache-Control: no-store`를 붙인다.

## JSON 예시

지어낸 값이다.

```json
{
  "schemaVersion": 1,
  "videoId": "v_8f3k2m",
  "trackId": 1,
  "version": 1,
  "aiGenerated": true,
  "reviewed": false,
  "credit": "AI가 만든 자막 (검수 전)",
  "usedFonts": ["pretendard", "hakgyo-dunggeunmiso"],
  "styles": { "default": { "fontKey": "pretendard", "fontScale": 0.045 } },
  "cues": [
    {
      "id": 1, "version": 1, "startMs": 244, "endMs": 3656, "layer": 0,
      "cueType": "dialogue", "speaker": "진행자", "text": "이제 불을 줄여 주세요.",
      "style": "default"
    },
    {
      "id": 2, "version": 1, "startMs": 4144, "endMs": 5644, "layer": 0,
      "cueType": "sfx", "speaker": null, "text": "[타이머 알림음]", "important": true,
      "style": "default", "styleOverride": { "fontKey": "hakgyo-dunggeunmiso" },
      "motionPreset": "calm-bottom",
      "motion": {
        "anchor": [0.5, 0.5],
        "keyframes": [{ "t": 0, "x": 0.5, "y": 0.88, "scaleX": 1, "scaleY": 1, "opacity": 1, "rotate": 0 }]
      }
    },
    {
      "id": 3, "version": 1, "startMs": 8531, "endMs": 13406, "layer": 1,
      "cueType": "bgm", "speaker": null, "text": "[♬ 배경음악]", "style": "default"
    }
  ]
}
```

## 필드

### 트랙

| 필드 | 형식 | 비어도 되나 | 설명 |
| --- | --- | --- | --- |
| `schemaVersion` | 정수 | 아니요 | JSON 모양의 버전. 지금은 `1` |
| `videoId` | 글자 | 아니요 | I1의 `video_id` |
| `trackId` | 정수 | 아니요 | 자막 트랙의 번호 |
| `version` | 정수 | 아니요 | 내용이 바뀐 횟수. 바뀌면 `ETag`도 바뀐다 |
| `aiGenerated` | 참/거짓 | 아니요 | AI가 만들었는지 |
| `reviewed` | 참/거짓 | 아니요 | 크리에이터가 검수했는지. 검수 전에는 `false` |
| `credit` | 글자 | 아니요 | 자막을 어떻게 만들었는지 한 줄. 영상의 출처는 I1의 `credit`에 있다 |
| `usedFonts` | 글자 목록 | 아니요 | 이 영상에 쓰는 `fontKey`. 재생 전에 이것만 받는다 |
| `styles` | 객체 | 아니요 | 공통 스타일. `default`는 꼭 있다 |
| `cues` | 목록 | 아니요 | 자막 줄. `startMs`가 빠른 순서. 없으면 `[]` |

### 자막 줄 (`cues`)

| 필드 | 형식 | 비어도 되나 | 설명 |
| --- | --- | --- | --- |
| `id`, `version` | 정수 | 아니요 | 줄 번호와 그 줄이 바뀐 횟수 |
| `startMs`, `endMs` | 정수 | 아니요 | `0 ≤ startMs < endMs`. 시작은 포함하고 끝은 포함하지 않는다 |
| `layer` | 정수 | 아니요 | 겹칠 때 순서. `bgm`은 `1`, 나머지는 `0` |
| `cueType` | `dialogue` \| `sfx` \| `bgm` | 아니요 | 대사, 효과음, 배경음악 |
| `text` | 글자 | 아니요 | 화면에 보일 글. 아래 "글 표기" |
| `speaker` | 글자 | 예 | 말한 사람. 모르면 `null`이고 이름을 보여 주지 않는다 |
| `style` | 글자 | 아니요 | `styles`에 있는 이름 |
| `important` | 참/거짓 | 생략 가능 | 놓치면 안 되는 소리. 화면이 알림 카드로 한 번 더 보여 준다. 없으면 `false` |
| `unsure` | 참/거짓 | 생략 가능 | AI가 약하게 들은 소리. 검수 화면에서 "확인 필요"로 보여 준다. 시청 화면은 쓰지 않는다. 없으면 `false` |
| `urgent` | 참/거짓 | 생략 가능 | 급한 말이나 소리. 화면이 짧게 강조한다. 없으면 `false` |
| `styleOverride` | 객체 | 생략 가능 | 이 줄만 바꿀 값: `fontKey`, `fontScale`, `color` |
| `motionPreset`, `motion` | 글자, 객체 | 생략 가능 | 움직임 이름과 실제 값. 화면은 `motion`으로 그린다 |
| `words` | 목록 | 생략 가능 | 단어마다 `text`, `startMs`, `endMs`, `fontKey`(생략 가능). 시각은 줄 안에 있어야 한다 |

### 글 표기

| 종류 | JSON의 `text` | WebVTT |
| --- | --- | --- |
| 대사 | `문구` | `(화자) 문구`, 화자를 모르면 `문구` |
| 효과음 | `[문구]` | `[문구]` |
| 배경음악 | `[♬ 문구]` | `[♬ 문구]` |

- 효과음과 음악은 대괄호까지 `text`에 들어 있다. 받는 쪽은 다시 붙이지 않는다.
- 대사를 아직 받아쓰지 못했으면 `[음성 대사 구간]`, 소리를 믿기 어려우면(신뢰도 0.25 미만) `[알 수 없는 소리]`를 넣는다.

### 글꼴

영상 하나에 최대 5종이다. 목록에 없는 `fontKey`를 받으면 `pretendard`로 보여 준다.

| `fontKey` | 이름 | 쓰는 곳 |
| --- | --- | --- |
| `pretendard` | 고딕 | 기본 |
| `maruburi` | 명조 | 내레이션, 배경음악 |
| `nanum-square-round` | 둥근 글꼴 | 부드러운 말 |
| `hakgyo-dunggeunmiso` | 카툰·예능 | 효과음, 웃음 |
| `d2coding` | 고정폭 | 전화, 기계음. 사용자가 고르는 목록에는 없다 |

### 움직임

- 키프레임의 `t`는 줄 길이를 기준으로 한 비율이다. `0`이 `startMs`, `1`이 `endMs`다.
- 흔들림은 초당 2번 이하, 모두 0.5초 이하다. 깜빡임은 초당 3번 미만이다.
- `t`가 비율이라 줄이 길면 흔들림도 길어진다. 그래서 흔들림이 끝나는 `t`는 `500 ÷ 줄 길이(ms)` 이하로 둔다. 예: 4000ms인 줄은 `0.125` 이하.
- 줄은 적어도 1초 동안 보여 준다.

## WebVTT 예시

위 JSON을 바꾼 결과다. 글꼴, 움직임, `important`, `urgent`는 담지 않는다.

```vtt
WEBVTT

1
00:00:00.244 --> 00:00:03.656
(진행자) 이제 불을 줄여 주세요.

2
00:00:04.144 --> 00:00:05.644
[타이머 알림음]

3
00:00:08.531 --> 00:00:13.406
[♬ 배경음악]
```

## 해설을 넣을 빈 구간

건호의 해설 배치는 위 JSON에서 `startMs`, `endMs`, `cueType`만 읽으면 된다.

1. `cueType`이 `dialogue`인 줄만 모아, 겹치거나 맞닿은 줄을 합친다.
2. 영상 전체(`0`부터 I1의 `duration_ms`까지)에서 합친 구간을 뺀다.
3. 남은 구간 가운데 **800ms 이상**인 것만 쓴다.

예: 10500ms 영상에 대사가 500~3000, 6000~9000이면 빈 구간은 3000~6000, 9000~10500이다. 0~500은 800ms보다 짧아서 뺀다.

해설 글은 여기에 넣지 않는다. I2에서 정한다.

## 규칙

1. 사용자가 고른 자막 설정(글꼴, 크기, 색)이 `styles`와 `styleOverride`보다 우선한다. 움직임을 끄면 `motion`을 쓰지 않는다.
2. 자막 글은 `textContent`로 넣는다. HTML로 해석하지 않는다.
3. 모르는 필드는 무시한다. 필드를 더하는 것은 알리고 바로 하고, 빼거나 이름을 바꾸는 것은 건호와 상균이 승인한 뒤에 한다.
4. JSON과 WebVTT는 같은 `version`이면 시각과 글이 같다.
5. 시청 주소는 게시된 자막만 준다. 검수 화면에서 승인 전과 후를 나눠 받아야 하면 `trackId`를 쓰는 주소를 따로 만든다.

## 기술적 챌린지: 소리에 맞춰 글꼴 15종 고르기

기본은 위의 5종이다. 여기에 더해, AI가 소리의 느낌에 맞는 글꼴을 15종 가운데 고르게 하는 것에 도전한다. 예: 유리 깨지는 소리는 `hs-winter-snow`, 물소리는 `hakgyo-mulgyeol`.

더해지는 10종: `gmarket-sans`, `paperlogy-extrabold`, `nanum-barunpen`, `bm-kkubulim`, `naver-handletter`, `hakgyo-geurimilgi`, `galmuri14`, `hakgyo-mulgyeol`, `hakgyo-butpen`, `hs-winter-snow`.

| 어려운 점 | 지금 값 | 풀 방법 |
| --- | --- | --- |
| 받을 글꼴이 많아진다 | 시험 영상 A는 7종, B는 6종을 썼다. 15종을 모두 받으면 13.98MB다(`자막웹_기술정리.md` 기록) | 영상마다 많이 쓴 순서로 5종만 남기고, 나머지는 기본 5종 가운데 비슷한 글꼴로 바꾼다 |
| 장식 글꼴은 읽기 어렵다 | 측정하지 않음 | 효과음에만 쓰고 대사에는 쓰지 않는다 |
| 받는 쪽이 모르는 글꼴일 수 있다 | 목록에 없으면 `pretendard` | 형식은 그대로 두고 허용 목록만 늘린다 |

켜는 조건: 영상마다 5종 이하이고, 재생 전에 글꼴을 다 받는 것을 확인했을 때.

## 형식과 아직 다른 코드

이 문서가 기준이고, 아래 코드를 문서에 맞춘다. 2026-12-22에 코드와 출력 파일을 확인했다.

| 지금 코드 | 맞출 것 |
| --- | --- |
| `subtitle_validator.py`가 글꼴 15종을 허용하고, 5종 상한을 검사하지 않는다 | 기본 5종과 상한 검사 |
| `shake-short`, `phone-ring`이 비율로만 흔들린다. 시험 영상 B의 4387ms 줄은 흔들림이 1.05초다 | 줄 길이에 맞춰 `t` 계산, `motion`의 흔들림도 검사 |
| 빈 구간을 파일로 낼 때 영상 길이를 받지 않아, 마지막 자막이 끝나는 곳까지만 계산한다 | `duration_ms` 넣기 |
| `kind`를 함께 내보내고, 밑줄 표기(`start_ms`) 출력도 고를 수 있다 | `cueType`과 `startMs`만 남기기 |
| `videoId`, `important`, `urgent`를 넣지 않는다 | 서버가 `videoId`를 넣고, `important`와 `urgent`는 판단 기준을 정한 뒤 넣기 |
| 시청 주소가 아직 없다 | #77에서 만들기 |

## 승인 전에 확인할 것

- [ ] 건호: 빈 구간 기준 800ms로 해설을 넣을 수 있는가?
- [ ] 건호: 밑줄 표기(`start_ms`, `kind`)를 없애고 `startMs`, `cueType`만 받아도 되는가?
- [x] 상균: 자막이 아직 없을 때 `404`로 답해도 되는가? I9와 맞는가? (12월 22일에 맞다고 답함. 오류 코드는 위 표에 넣었다)
- [ ] 상균: `important`는 알림 카드, `urgent`는 짧은 강조로 쓰는 것이 화면과 맞는가?
- [ ] 혜성: I1은 `video_id`, I3는 `videoId`로 표기가 다르다. 그대로 두어도 되는가?

## 초안 때의 근거와 미결 항목 (기록)

초안에 있던 내용을 그대로 남긴 것이다. 위 내용과 다르면 위가 맞다.

- `classify_sound.py` 입력 구간은 `startMs`, `endMs`, `cueType`, `detail`, `confidence`를 쓴다.
- 현재 작업 트리의 `agent_style_mapper.py`는 전체 트랙, WebVTT, I3 경량 배열을 출력한다. 해당 파일과 `font_registry.json`에 미커밋 변경이 있어 덮어쓰지 않았다.
- 세트 A의 `shake-short`(13번 사이렌)는 한 번 왕복이 약 0.35초라 2 Hz 규칙을 넘을 수 있다. 매퍼 키프레임 간격을 넓혀 다시 만든다. (오후 구현계획 문서는 흔들림을 "3 Hz 미만"으로 적었지만, I3는 흔들림 2 Hz 이하·깜빡임 3 Hz 미만으로 둔다.)
- 실행한 세트 A는 17개 cue와 7개 `usedFonts`를 냈다. 3~5종 목표를 넘으므로 영상별 폰트 상한이나 폴백 규칙을 정해야 한다.
- `폰트_선별정리.md`는 후보 12종, 현재 브랜치 레지스트리와 기술 정리는 15종이다. 이 초안은 레지스트리 키를 기록했고 12종 문서와 통일은 미결로 남겼다.
- 오늘 카툰 시안은 `hakgyo-dunggeunmiso` 본문 1.2배, `bm-kkubulim` 강조, 검은 외곽선, 효과음 아이콘을 제안한다. 말풍선 상자는 배우 표정과 수어를 가릴 수 있다는 구현계획에 따라 넣지 않았다.
- 15:30 회의에서 표기 방식, STT와 소리 구간 결합, 미디어 ID 연결을 확인한 뒤 건호·상균 승인을 받아 확정한다.
