# 소리 자막 트랙 인터페이스 (I3)

- 상태: 초안 · 담당: 정혁 · 검토: 건호, 상균
- 저장 위치: `docs/interfaces/sound-caption.md`
- 목표: 대사, 효과음, 배경음악 구간을 영상 플레이어용 자막 트랙으로 전달한다.

## 데이터 흐름

```text
classify_sound.py → output/prediction.json → agent_style_mapper.py → 트랙 JSON → 플레이어
```

2026-12-19 `prediction.json`에는 구간 시각, 분류 종류, 영어 라벨, 신뢰도가 있다. 대사 원문과 화자는 없다. STT 결과나 사람 입력이 없을 때는 `[음성 대사 구간]`을 임시로 쓰고 `reviewed: false`로 둔다.

## JSON 트랙 응답

초안 경로: `GET /api/v1/tracks/{trackId}/export`. `/api/v1` 접두사는 I9 공통 규칙에 맞춘다. 예시 필드는 현재 저장소의 `prototypes/junghyuk/docs/자막웹_기술정리.md`와 로컬 변환기 출력에 맞췄다.

```json
{
  "schemaVersion": 1, "trackId": 1, "version": 1,
  "aiGenerated": true, "reviewed": false,
  "credit": "시제품 자동 생성 자막 (검수 전)",
  "usedFonts": ["pretendard", "gmarket-sans", "maruburi"],
  "styles": { "default": { "fontKey": "pretendard", "fontScale": 0.045 } },
  "cues": [
    {
      "id": 1, "version": 1, "startMs": 244, "endMs": 3656, "layer": 0,
      "cueType": "dialogue", "speaker": null, "text": "[음성 대사 구간]",
      "style": "default", "styleOverride": { "fontKey": "pretendard" },
      "motionPreset": "calm-bottom", "motion": {
        "anchor": [0.5, 0.5],
        "keyframes": [{ "t": 0, "x": 0.5, "y": 0.88, "scaleX": 1, "scaleY": 1, "opacity": 1, "rotate": 0 }]
      }
    }
  ]
}
```

| 필드 | 규칙 |
|---|---|
| `schemaVersion`, `trackId`, `version` | 정수 식별·버전 값. `version`이 바뀌면 캐시와 `ETag`도 갱신한다. |
| `aiGenerated`, `reviewed`, `credit` | 생성·검수 상태와 미디어 출처. 자동 생성 결과는 검수 전까지 `reviewed: false`. |
| `usedFonts` | 중복 없는 정식 `fontKey` 목록. 영상당 3~5종을 목표로 재생 전 불러온다. |
| `cues` | `startMs` 오름차순 구간 배열. 겹침 순서는 `layer`가 정한다. |
| `startMs`, `endMs` | 0 이상의 밀리초 정수. `endMs > startMs`. 초안은 시작 포함·끝 제외를 제안한다. |
| `cueType` | `dialogue`, `sfx`, `bgm` 중 하나. |
| `text`, `speaker` | 표시 문구는 필수, 화자는 선택. 화자 값이 없으면 이름표를 생략한다. |
| `style`, `styleOverride` | 공통 스타일 이름과 선택 변경값. 미등록 `fontKey`는 `pretendard`로 되돌린다. |
| `motionPreset`, `motion` | 선택 모션 이름과 키프레임 값. 정적 스타일은 모션을 생략할 수 있다. 키프레임 `t`는 cue 길이 기준 0~1 비율(0 = `startMs`, 1 = `endMs`). |
| `kind` | 경량 배열 호환용 값(`dialogue`/`effect`/`music`). 매퍼가 전체 트랙에도 함께 넣는다. 표기 확정 뒤 하나만 남긴다. |
| `words` | 선택 단어 단위 확장값. 필드와 강조 규칙은 병합 전에 정한다. |

허용 `fontKey` 15종: `pretendard`, `gmarket-sans`, `paperlogy-extrabold`, `maruburi`, `nanum-barunpen`, `nanum-square-round`, `bm-kkubulim`, `hakgyo-dunggeunmiso`, `naver-handletter`, `hakgyo-geurimilgi`, `d2coding`, `galmuri14`, `hakgyo-mulgyeol`, `hakgyo-butpen`, `hs-winter-snow`.

모션 검증은 흔들림 2 Hz 이하와 0.5초 이하, 깜빡임 3 Hz 미만을 지킨다. 글자는 적어도 1초 읽을 수 있게 둔다. 본문 대사에는 등급 C 장식 폰트를 쓰지 않는다.

## 건호 파트 공유용 경량 배열

M8 해설 배치에 시간이 필요할 때 변환기가 아래 모양을 낸다. 이 표기는 15:30 회의에서 카멜 표기와 함께 확인한다.

```json
[
  { "start_ms": 244, "end_ms": 3656, "kind": "dialogue", "text": "[음성 대사 구간]" },
  { "start_ms": 4144, "end_ms": 5144, "kind": "effect", "text": "[똑똑 노크 소리]" },
  { "start_ms": 8531, "end_ms": 13406, "kind": "music", "text": "[♬ 배경음악]" }
]
```

`sfx → effect`, `bgm → music`. `speaker`가 있을 때만 함께 넣는다. 글꼴과 모션 필드는 생략한다. 전체 트랙은 `startMs`, `endMs`, `cueType` 표기를 쓴다.

## WebVTT 응답

`GET /api/v1/tracks/{trackId}/export?format=vtt`는 `text/vtt; charset=utf-8`로 반환한다. WebVTT에는 모션과 글꼴 값을 싣지 않는다. 아래 네 구간은 매퍼 실행 결과 `subtitles_setA.vtt`에서 가져왔다.

```vtt
WEBVTT

1
00:00:00.244 --> 00:00:03.656
[음성 대사 구간]

2
00:00:04.144 --> 00:00:05.144
[똑똑 노크 소리]

3
00:00:06.581 --> 00:00:07.581
[낮게 울리는 진동음]

4
00:00:08.531 --> 00:00:13.406
[♬ 배경음악]
```

화자 값이 있는 대사는 `(화자) 문구`, 효과음은 `[문구]`, 음악은 `[♬ 문구]`로 쓴다. 이미 대괄호가 있으면 중복으로 붙이지 않는다.

## 화면해설 빈 구간 계산 기준

1. `cueType: dialogue` 구간을 시각 순으로 정렬하고 서로 겹치거나 맞닿은 구간을 합친다.
2. 영상의 `[0, durationMs)`에서 대사 구간 합집합을 뺀 나머지를 빈 구간으로 계산한다.
3. 현재 로컬 변환기 기본값은 800 ms 이상 틈을 내보낸다. 이 기준은 건호와 병합 전에 맞춘다.

## API와 캐시

- JSON과 WebVTT는 같은 트랙 `version`과 구간 시각을 쓴다.
- 트랙 재요청은 `ETag`와 `304`를 이용하고, AI 작업 결과 캐시는 I4의 `{video_id}:sound:{version}` 키를 따른다.
- 인증, 오류 본문, 페이지 규칙은 I9 `docs/api/conventions.md`에 맞춘다. 이 문서가 들어오면 경로와 응답 오류 모양을 대조한다.
- 자막 렌더링은 DOM 요소를 만들고 `textContent`로 문구를 넣는다.

## 현재 근거와 미결 항목

- `classify_sound.py` 입력 구간은 `startMs`, `endMs`, `cueType`, `detail`, `confidence`를 쓴다.
- 현재 작업 트리의 `agent_style_mapper.py`는 전체 트랙, WebVTT, I3 경량 배열을 출력한다. 해당 파일과 `font_registry.json`에 미커밋 변경이 있어 덮어쓰지 않았다.
- 세트 A의 `shake-short`(13번 사이렌)는 한 번 왕복이 약 0.35초라 2 Hz 규칙을 넘을 수 있다. 매퍼 키프레임 간격을 넓혀 다시 만든다. (오후 구현계획 문서는 흔들림을 "3 Hz 미만"으로 적었지만, I3는 흔들림 2 Hz 이하·깜빡임 3 Hz 미만으로 둔다.)
- 실행한 세트 A는 17개 cue와 7개 `usedFonts`를 냈다. 3~5종 목표를 넘으므로 영상별 폰트 상한이나 폴백 규칙을 정해야 한다.
- `폰트_선별정리.md`는 후보 12종, 현재 브랜치 레지스트리와 기술 정리는 15종이다. 이 초안은 레지스트리 키를 기록했고 12종 문서와 통일은 미결로 남겼다.
- 오늘 카툰 시안은 `hakgyo-dunggeunmiso` 본문 1.2배, `bm-kkubulim` 강조, 검은 외곽선, 효과음 아이콘을 제안한다. 말풍선 상자는 배우 표정과 수어를 가릴 수 있다는 구현계획에 따라 넣지 않았다.
- 15:30 회의에서 표기 방식, STT와 소리 구간 결합, 미디어 ID 연결을 확인한 뒤 건호·상균 승인을 받아 확정한다.

