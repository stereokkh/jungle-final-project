# VLM에 보내기 직전의 묶음 만들기 (배틀그라운드) — 부분들의 약속

## 사용자가 정한 것 (바꾸지 않는다)
- 프레임은 2초마다 한 장이 기본이다.
- `yoloe-26n-seg-pf.pt`(단어를 주지 않는 YOLOE-26 n)로 물건을 찾고, 차·헬기·사람 등이 **0.5초 이상** 보이면 프레임을 더한다.
- 사용자가 정한 칸의 그림이 바뀔 때도 프레임을 더한다. 체력바·버프바를 따로 읽지 않는다(2026-12-29 사용자 결정).
- 기존 화면 글자(OCR)와 받아쓰기(STT)를 함께 묶는다.
- 기본은 VLM을 부르지 않고 보낼 재료까지만 만든다. `server.py --vlm`으로 켰을 때만 Gemini를 부른다(나중에 사용자가 정함).
- 글자를 크기·위치 기준으로 **버리지 않는다**(예전에 사용자가 거절함). 종류별로 나눠 담는 것은 된다.
- 라이브에 쓸 것이므로 모든 판단은 지금까지 본 프레임만으로 한다(뒤를 미리 보지 않는다). 확정이 조금 늦는 것은 괜찮다.

## 파이썬 모양
- `objects.Objects()` — `.feed(t, image) -> [event]`, `.found` = 마지막 프레임에서 찾은 것 `[{"id","word","group","score","box"}]`(box는 원본 픽셀 정수)
- `pixels.Pixels(places)` — `.feed(t, image) -> [event]`, `.now` = `{칸 이름: 지금 바뀐 정도(%)}`. 칸이 없으면 아무것도 알리지 않는다
- `objects.Objects().changed` = 방금 넣은 프레임에서 장면이 바뀌었나
- `bundle.Bundler(...)` — 모은 것을 12~15초 묶음으로 나눠 저장
- event 모양은 `common.event`. frame_t는 이미 feed한 프레임의 t와 같은 값이어야 한다.

## 나중에 사용자가 더 정한 것 (바꾸지 않는다)
- 사이트에 영상을 넣으면 글자·말·물건·픽셀 변화를 거쳐 묶음까지 자동으로 만든다. 미리 만든 결과만 보여 주면 안 된다.
- 묶음은 15초에 한 번 VLM에 넘긴다. 15초가 차면 마지막 3초(12~15초)를 돌아보고 가장 덜 끊기는 곳에서 자르고, 남은 부분은 다음 묶음이 된다. 자를 곳이 없으면 15초에서 자르고 끝나지 않은 문장은 통째로 다음 묶음에 넘긴다.
- 앞 묶음의 마지막 프레임을 "이미 보낸 것"으로 겹쳐 준다.
- VLM이 전에 답한 것을 안다: 최근 3번의 답은 그대로, 그 앞은 메모 하나. 답이 안 왔으면 기다리지 않고 안 왔다고 적는다.
- 해설할 자리(말이 없는 2초 이상)가 있는 묶음만 VLM에 요청한다. 건너뛴 묶음의 중요한 것(추가 프레임·마지막 프레임·사건 글자·말)은 다음 요청에 넘긴다. 프레임은 최대 8장.
- 입력은 실시간 화면 공유다. 파일 넣기는 보조로 남긴다.
- 화면은 왼쪽에 영상이 계속 재생되고 아래에 15초 묶음이 쌓인다.

- 사용자가 볼 곳을 화면에 네모로 그려 저장한다. 글자 칸은 `ocr1`, `ocr2`로 생기고 이름을 바꾸거나 지울 수 있다. 추가하지 않으면 기본 방식으로 돈다. 같은 시각의 글은 추가한 순서로 담는다. 체력바 대신 어디에나 쓸 수 있는 픽셀 변화 칸을 둔다.

## 탐지 범위 설정
`{"name", "ocr": [{"name", "box"}], "pixel": [{"name", "box", "percent": 1~100}], "object": box 또는 null}`. box는 화면을 1로 본 `[왼쪽, 위, 오른쪽, 아래]`. 확인은 `custom.check`가 한다.
글자 칸에서 읽은 줄에는 `area`(칸 이름)와 `order`(몇 번째로 추가한 칸)가 붙고 묶음의 `texts["칸"]`에 담긴다. 픽셀 변화는 `kind`가 `pixel`인 event다.

## 라이브 시계
영상 시각 t는 방송 서버에 들어온 시각이다. 묶음은 `sent`(= start + 15가 된 뒤의 첫 프레임, 마지막 묶음은 영상 끝)에 VLM으로 넘어간다. `end`는 12~15초 사이에서 고른 자른 곳이라 `sent`보다 앞설 수 있다. 다음 묶음의 start는 앞 묶음의 end다. 그래서 `end`~`sent` 동안은 두 묶음이 함께 "모으는 중"이다.
시청자는 15초(`delay`) 늦게 본다. 답이 오는 데 5초(`think`, 임시값)가 걸린다고 보고, 해설 자리는 `sent - delay + think`부터 `sent`까지에서 찾는다.

## 결과 모양  out/<이름>/
화면을 위해 더 남기는 `state.json`, `video.mp4`, `ocr.json`, `narration.json`, `voice/`는 [DASHBOARD.md](DASHBOARD.md)에 있다.
- `index.json`: `{"video": 절대경로, "duration", "every": 2.0, "delay": 15.0, "think": 5.0, "asked": 요청한 묶음 수, "timing": {...}, "buffers": [{"n","start","end","sent","cut","asked","skip","slots","frames","extra","carried","dropped","chars","chars_before"}]}`
  화면 공유는 `video`가 null이고 `live`(공유하는 중인가)와 묶음마다 `late`(15초가 찬 뒤 나오기까지 걸린 초)가 더 있다. 묶음이 끝날 때마다 새로 쓴다.
  (여기의 frames·extra·carried·dropped는 **개수**. frames에는 extra가 들어 있고 carried와 겹친 프레임은 들어 있지 않다. chars는 요청하지 않으면 0)
- `001/bundle.json`:
  `{"n","start","end","sent",
    "cut": 어디서 왜 잘랐는지 한국어 한 줄,
    "asked": true|false, "skip": 요청하지 않은 까닭(요청했으면 ""), "slots": [{"start","end"}],
    "frames":[{"t","file","base":true|false,"why":[event...],"found":[...]}],
    "texts":{"사건":[{"start","end","text","score","what"}],"채팅":[...],"화면":[...],"칸":[{"start","end","text","score","what","area","order"}]},"speech":[{"start","end","who","text"}],"sounds":[{"start","end","text"}],
    "voices":[{"start","end"}],                        목소리는 들렸지만 받아쓴 글이 없는 곳
    "dropped":[{"why":event,"reason"}],
    "earlier":[{"n","t","file","why":[event...]}],   앞에서 이미 보낸 그림에 늦게 붙은 이유
    "continued": 이미 보내서 다시 안 보낸 글 수,
    "before": {"t","file"} 또는 null,                  겹쳐 주는 앞 묶음의 마지막 프레임
    "facts":[{"start","text"}],                        화면 글자로 확인한 지난 사건
    "carried": null 또는 {"from":[묶음 번호...],"frames":[frames와 같은 모양],"earlier":[...],"texts":[{"start","text"}],"speech":[...],"lost": 넘치거나 오래돼 뺀 수},
    "history": {"memo": 글, "recent":[{"n","start","end","say": 글 또는 null(아직 답이 없음)}]}}`
- `001/send.txt`: VLM에 글로 들어갈 내용 그대로. 그림 자리는 정확히 `[프레임 12.0초]`인 줄이다(겹친 것과 넘어온 것도 같은 꼴). **요청하지 않은 묶음에는 이 파일이 없다.**
- `001/answer.json`: `{"say": 이은 글, "lines": [{"at": 말하려는 시각, "text", "heard": 소리만으로 알 수 있어 뺄 것인가}], "memo","took": 걸린 초}`, 실패하면 `{"error","took"}`. 답이 온 묶음에만 있다.
- `001/0012.000.jpg`: 가로 1280. 그 묶음에 들어가는 그림은 겹친 것·넘어온 것까지 모두 그 폴더에 있다.
- 프레임 시각이 묶음의 start보다 조금 앞설 수 있다(늦게 확정된 일).

## 서버
- `POST /upload?name=<파일 이름>&every=2` 본문은 영상 그대로 → `{"name": 결과 이름}`, 거절하면 4xx/5xx `{"error": 한국어}`. `jobs.Jobs.save`를 쓴다.
- `POST /live/start?every=2` → `{"name"}`. 이미 공유 중이거나 파일을 처리하는 중이면 409
- `POST /live/frame?name=` 본문은 JPEG, `/live/sound?name=` 본문은 16kHz 한 채널 int16, `/live/alive?name=` 본문 없음(화면이 멈춰 있을 때 2초마다), `/live/stop?name=`. 끝난 공유면 410
- `GET /live.json` → `{"name","state":"none|loading|ready|on|ending|done|fail","error","t","bundles",...}`
- `GET /custom.json` → `{"customs": [설정...]}`. `POST /custom?was=<고치기 전 이름>` 본문은 설정 하나 → `{"customs", "saved": 저장된 이름}`. `POST /custom/delete?name=`
- `/upload`와 `/live/start`에 `&custom=<설정 이름>`을 붙이면 그 설정으로 돈다. `POST /live/custom?name=<공유 이름>&custom=<설정 이름>`은 공유 중에 바꾼다. 비우면 기본 방식
- `GET /jobs.json` → `{"jobs": [{"name","state":"wait|run|done|fail","step","error","seconds"}]}`

## 환경
- 파이썬: `../yolo-world/.venv/Scripts/python` (torch cu126, ultralytics 8.4.265, opencv, numpy, lap). 만드는 방법은 [README](README.md#처음-설치)에 있다.
- 그래픽카드 MX450 2GB. 절반 정밀도(`half`)는 느리고 NaN이 나니 쓰지 않는다.
- 코드·주석·화면 글은 한국어, 주석은 이유가 필요한 곳에만 짧게. 사용자 글은 쉬운 말로 쓴다.
