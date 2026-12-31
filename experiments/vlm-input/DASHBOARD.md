# 해설 테스트·분석 대시보드 구조

`server.py`가 여는 화면 세 개(목록, 분석 시작, 결과)와 그 뒤의 데이터 흐름. 분석 규칙은 [README.md](README.md), 묶음 파일의 모양은 [SPEC.md](SPEC.md)에 있다.

## 그대로 쓰는 것과 더한 것

| 요구 | 전에 있던 것 | 더한 것 |
|---|---|---|
| VLM에 넘긴 프레임 | `out/이름/001/bundle.json`, 그림 | 화면에 맞춘 모양(`view.py`) |
| 말·소리 | 묶음 안의 `speech`·`sounds`·`voices` | 소리의 종류(`group`)와 점수, 묶음에서 나뉜 소리 잇기 |
| 화면 글자의 자리 | 파일 분석의 `parts/`에만 있음 | 화면 공유도 읽을 때마다 `ocr.jsonl`에 남김 |
| 원본 영상 | 올린 파일만 있음 | 화면 공유를 `record.py`가 녹화 |
| 해설 목소리 | 방송용 `onair.py`에만 있음 | 분석이 끝난 뒤 `finish.py`가 만들고 자리를 고름(`onair.choose` 그대로) |
| 진행 상태·삭제 | 켜 둔 동안의 상태만 | `state.json`과 `shelf.py` |

묶는 규칙, 자를 곳, 물건·픽셀·글자·소리 모델, Gemini 지시문은 바꾸지 않았다.

## 흐름

```
화면 공유 ─ share.py ─ live.py ─┬─ 묶음(001/, index.json), 해설 답(answer.json)
                                ├─ record.py → video.mkv      (본 그림과 그 시각 그대로)
                                ├─ sound.pcm                  (모델이 들은 소리 그대로)
                                └─ ocr.jsonl                  (읽을 때마다 한 줄)
영상 파일 ─ jobs.py ─ prepare.py ─ build.py ─ 묶음
                 둘 다 끝나면 ↓
shelf.py ─ finish.py ─ video.mp4, ocr.json, voice/001.wav, narration.json
```

**모든 시각은 첫 그림이 들어온 때를 0초로 센 초**다. 녹화도 분석이 쓴 시각을 그대로 적으므로 영상의 12.3초 그림이 `0012.300.jpg`와 같다.

## out/이름/ 에 더해진 파일

| 파일 | 내용 |
|---|---|
| `state.json` | `state`(wait, run, finish, done, fail), `error`, `made`, API 설정(`on`, `model`, `voice`, `tts`). **키는 적지 않는다** |
| `video.mp4` | 화면 공유 녹화. 올린 파일은 `videos/`에 그대로 있다 |
| `ocr.json` | `{"boxes": 좌표가 있나, "rows": [{start, end, text, score, box, area, order}]}`. `box`는 영상을 1로 본 비율 |
| `narration.json` | 묶음마다 `{n, text, state, why, start, end, file, voice_took, behind}` |
| `voice/001.wav` | 해설 목소리(48kHz) |

`narration.json`의 `state`: `placed`(삽입됨), `long`(자리보다 김), `overlap`(앞 해설과 겹침), `empty`(할 말 없음), `failed`(답 실패), `voiceless`(목소리 실패). 앞에서 키나 모델이 틀려 아예 보내지 않은 묶음은 `answer.json`에 `unsent`가 적힌다.

서버가 갑자기 꺼지면 분석 프로그램도 함께 끝난다(윈도우의 Job Object, 도커의 컨테이너). 다음에 켤 때 남은 것으로 마무리한다.

## 주소

| 주소 | 하는 일 |
|---|---|
| `GET /tests.json` | 목록과 진행 상태 |
| `GET /test/{meta,frames,audio,ocr,voice}.json?name=` | 결과 화면의 탭 하나에 필요한 것 |
| `GET /thumb?name=` | 대표 그림(넘긴 프레임 하나) |
| `POST /test/delete?name=` | 이 테스트의 파일을 모두 지움 |
| `GET /video?name=` | 원본 영상(구간 요청 됨) |
| `GET /api.json` | API 설정의 처음 값. 키는 있는지만 알려 준다 |
| `POST /models` | 본문 `{key, model, tts}`. 목록에 둔 모델과 적은 모델마다 못 쓰는 까닭을 준다. 구글의 모델 목록만 받아 보므로 요금이 없다 |
| `POST /live/start?every=` | 본문 `{custom, api}`. 본문이 없으면 저장한 설정(`?custom=`)과 환경변수를 쓴다 |
| `POST /upload?name=&every=` | 영상 파일. 설정은 머리말 `X-Setup`에 같은 모양으로 넣는다 |

## 모델 고르기

`api.py`의 `KNOWN`이 화면에 보이는 목록이다. Interactions API를 쓸 수 있다고 구글 문서에 적힌 모델만 둔다(2026-12-31 확인). 새 모델이 나오면 여기에 더하고, 생각을 `minimal`로 낮출 수 있으면 `vlm.py`의 `QUICK`에도 더한다.

시작하기 전에 `api.ready`가 이 키로 받은 구글의 모델 목록과 견주어, 없는 모델·종류가 다른 모델·틀린 키를 막는다. 목록에 없는 이름을 직접 적었을 때는 있는 모델인지까지만 알 수 있다. 그래서 첫 요청이 거절되면(400) 그 뒤로는 보내지 않는다.

## 화면 (`web/`)

빌드 없이 브라우저가 바로 읽는 모듈이다.

| 파일 | 하는 일 |
|---|---|
| `main.js`, `common.js` | 주소(`#`, `#capture`, `#t/이름/탭`)에 맞는 화면 열기, 함께 쓰는 부품과 색 |
| `list.js` | 목록. 처리 중인 것이 있으면 1초, 없으면 5초마다 묻는다 |
| `capture.js`, `areas.js` | 화면 공유·파일·API 설정, 탐지 범위 편집 |
| `result.js` | 결과의 네 탭. 자료는 탭을 처음 열 때 받고 다시 받지 않는다 |
| `player.js` | 원본 영상. 탭을 바꿔도 하나를 계속 쓴다. 해설은 `mix.py`와 같은 크기로 원본을 줄이며 브라우저에서 섞는다 |
| `rows.js`, `strip.js`, `timeline.js` | 보이는 줄만 만드는 목록, 프레임 줄, 시간 줄 |

## 알아 둘 것

- 목소리 자리는 마무리할 때 정한다. `라이브였다면`은 답과 목소리에 실제로 걸린 시간으로 셈한 값이다.
- 이 화면이 생기기 전의 결과에는 원본 영상, 글자의 좌표, 목소리가 없다. 가장 가까운 프레임을 대신 보여 준다.
