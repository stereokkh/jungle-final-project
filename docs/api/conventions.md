# I9. API 공통 규칙

- 상태: **초안** (2026-12-22). 혜성이 승인하면 확정한다.
- 담당: 상균 / 쓰는 사람: 혜성(서버 틀, 영상·사용자 API), 건호·준우·정혁(각자 API), 상균(화면)
- 적용: `/api/v1`로 시작하는 모든 API

모든 API의 주소, 값, 목록, 로그인, 오류를 같은 모양으로 맞춘다. 그래야 화면이 API마다 따로 처리하지 않아도 된다.

## 주소

`/api/v1` 뒤에 영어 소문자로 쓰고, 두 단어는 `-`로 잇는다. 영상에 딸린 것은 영상 주소 아래에 둔다.

| 주소 | 내용 | 정하는 곳 |
| --- | --- | --- |
| `GET /videos` | 영상 목록 | I1, #79 |
| `GET /videos/{video_id}` | 영상 1개 | I1, #79 |
| `GET /videos/{video_id}/description` | 음성 해설 | I2, #76 |
| `POST /videos/{video_id}/description-jobs` | 해설 만들기 시작 | I4, #76 |
| `GET /videos/{video_id}/captions` | 소리 자막 | I3, #77 |
| `GET /search?q=` | 검색 | I6, #78 |
| `POST /voice/stt` | 음성을 글자로 바꾸기 | #78 |
| `GET /history`, `POST /history` | 시청 기록 | I6, #83 |

## 값

주고받는 본문은 JSON이다. 음성처럼 파일을 보내는 API만 예외다.

| 종류 | 규칙 | 예 |
| --- | --- | --- |
| 필드 이름 | 영어 소문자와 밑줄. 자막 JSON 안의 이름만 I3를 따른다 | `video_id` |
| 길이와 위치 | ms 정수. 이름 끝에 `_ms` | `"duration_ms": 754000` |
| 날짜와 시각 | ISO 8601(UTC). 이름 끝에 `_at` | `"published_at": "2026-12-22T03:00:00Z"` |
| 아직 없는 값 | 필드를 빼지 않고 `null` | `"duration_ms": null` |
| 비어 있는 값 | 글은 `""`, 목록은 `[]` | `"tags": []` |

## 목록

`GET /videos?category=드라마&page=2&size=20`처럼 나눠 받는다.

```json
{
  "items": [],
  "next_page": null
}
```

| 이름 | 형식 | 설명 |
| --- | --- | --- |
| `page` | 정수, 1 이상 | 몇 번째 쪽인지. 안 보내면 `1` |
| `size` | 정수, 1~100 | 한 쪽에 몇 개인지. 안 보내면 `20` |
| `items` | 목록 | 이번 쪽의 내용. 없으면 `[]` |
| `next_page` | 정수 | 다음 쪽 번호. 마지막 쪽이면 `null` |

- 목록을 그대로 `[...]`로 보내지 않고 항상 `items`에 담는다. 나중에 값을 더해도 화면을 고치지 않아도 된다.
- `GET /videos`는 항상 최신순으로 보내고, 같은 시각이면 `video_id` 순으로 보낸다. 그래야 쪽마다 순서가 달라지지 않는다. 넘기는 사이에 새 영상이 올라오면 겹칠 수 있으므로, 화면은 같은 `video_id`를 한 번만 보여 준다.
- 범위를 벗어난 `page`와 `size`는 `422`다. 내용이 없는 쪽을 요청하면 오류가 아니라 `200`과 빈 `items`다.

## 로그인

- 로그인이 필요한 API는 `Authorization: Bearer {토큰}` 머리글을 받는다. 토큰을 주는 방법은 #83에서 정한다.
- 영상 목록, 영상 1개, 자막, 해설, 검색, 음성 인식은 로그인하지 않아도 쓸 수 있다. 시청 기록은 로그인이 필요하다.
- 관리자 비용 화면(#83)의 API는 관리자로 로그인해야 쓸 수 있다. 로그인하지 않았으면 `401`, 관리자가 아니면 `403`이다.
- 토큰은 주소에 넣지 않는다. 주소는 서버와 브라우저의 기록에 남는다.
- 접근성 설정은 1차에서 서버로 보내지 않고 기기에만 저장한다.

## 오류 응답

모든 API가 오류를 같은 모양으로 보낸다. 성공한 응답은 감싸지 않고 내용을 바로 보낸다.

```json
{
  "error": {
    "code": "captions_not_found",
    "message": "이 영상에는 아직 자막이 없습니다."
  }
}
```

| 필드 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `error` | 객체 | 예 | 오류 정보. 성공한 응답에는 없다 |
| `error.code` | 글자 | 예 | 오류 코드. 화면은 이 값과 상태 코드로 무엇을 할지 정한다 |
| `error.message` | 글자 | 예 | 개발자가 읽는 설명. 화면에 그대로 보여 주지 않는다 |
| `error.fields` | 목록 | 아니요 | `422`에만 있다. 틀린 값마다 한 줄 |
| `error.fields[].field` | 글자 | 예 | 틀린 값의 이름. 안쪽 값은 `channel.name`처럼 점으로 잇고, 본문 전체가 틀리면 `body` |
| `error.fields[].message` | 글자 | 예 | 무엇이 틀렸는지. FastAPI의 영어 설명을 그대로 쓴다 |

- 오류 본문은 항상 JSON이다. `?format=vtt`처럼 다른 형식을 요청했을 때도 같다.
- 오류 응답에는 `Cache-Control: no-store`를 붙인다. 자막이 생긴 뒤에도 예전 `404`가 남아 있지 않게 하려는 것이다.
- `304`는 오류가 아니다. 본문이 없으므로 이 형식을 쓰지 않는다.
- 서버 안쪽 정보(오류 위치, SQL, 키, 토큰)는 `message`에 넣지 않고 서버 기록에만 남긴다.

## 상태 코드

| 번호 | 기본 `code` | 언제 쓰나 | 예 |
| --- | --- | --- | --- |
| `400` | `bad_request` | 형식은 맞지만 내용 때문에 처리할 수 없다. **우리 코드가 직접** 보낸다 | 읽을 수 없는 음성 파일 |
| `401` | `login_required` | 로그인 토큰이 없거나, 틀리거나, 기간이 끝났다 | 로그인하지 않고 `GET /history` |
| `403` | `forbidden` | 로그인했지만 권한이 없다 | 남의 영상을 고치려 함 |
| `404` | `not_found` | 주소나 대상이 없다. **아직 만들지 않은 자막과 해설도 여기에 넣는다** | 없는 영상, 자막이 없는 영상 |
| `405` | `method_not_allowed` | 주소는 있지만 그 방식(`POST` 등)은 받지 않는다. FastAPI가 보낸다 | |
| `409` | `conflict` | 지금 상태와 부딪혀서 바꿀 수 없다. `POST`, `PUT`, `PATCH`, `DELETE`에만 쓴다 | 다른 채널이 쓰는 핸들로 바꾸려 함 |
| `413` | `too_large` | 파일이 한도보다 크다 | 너무 긴 음성 파일 |
| `415` | `unsupported_type` | 받지 않는 파일 형식이다 | |
| `422` | `invalid_request` | 값이 빠졌거나 형식, 범위가 틀렸다. **FastAPI가 자동으로** 보낸다 | `position_ms`가 음수 |
| `429` | `too_many_requests` | 한 사람이 너무 자주 요청했다 | |
| `500` | `server_error` | 예상하지 못한 오류. 직접 보내지 않는다 | 코드 버그, DB 연결 끊김 |
| `503` | `service_unavailable` | 잠시 쓸 수 없다. 외부 AI가 실패했을 때도 쓴다 | AI 응답 없음, AI 사용 한도 초과 |

- `400`과 `422`는 누가 걸렀는지로 나눈다. FastAPI가 거르면 `422`, 우리 코드가 거르면 `400`이다.
- 공개 전 영상을 다른 사람이 요청하면 `403`이 아니라 `404`다. 영상이 있다는 것도 알리지 않는다.
- 결과가 0개인 목록과 검색은 오류가 아니다. `200`과 빈 목록을 보낸다.

## 아직 만들지 않은 자막과 해설

**`404`로 답한다.** I3의 질문에 대한 답이고, 해설(I2)에도 똑같이 쓴다.

| 상황 | 응답 | 화면이 할 일 |
| --- | --- | --- |
| 자막이 있음 | `200` | 자막을 보여 준다 |
| 자막은 만들었는데 보여 줄 줄이 없음 | `200`, `cues`는 `[]` | 자막 없이 재생한다 |
| 영상은 있는데 자막이 없음: 만드는 중, 실패, 소리가 없는 영상 | `404` `captions_not_found` | 영상은 그대로 재생하고 [자막] 버튼을 끈다. 오류 창은 띄우지 않는다 |
| 영상은 있는데 해설이 없음 | `404` `description_not_found` | 위와 같고 [해설] 버튼을 끈다 |
| 영상이 없거나 공개 전 | `404` `video_not_found` | "영상을 찾을 수 없습니다" 화면을 보여 준다 |

다른 방법을 쓰지 않는 까닭:

- `200`과 빈 자막: 줄이 없는 자막과 아직 없는 자막을 구별할 수 없다.
- `409`: 무언가를 바꾸는 요청이 아니라 읽는 요청이다.
- `code`로 만드는 중과 실패를 나누기: 이미 I1의 `tracks`가 알려 준다. 두 곳에서 알리면 서로 다를 수 있다.

화면은 I1의 `tracks`가 `done`일 때만 자막과 해설을 요청한다. 만들어지기를 기다리는 화면은 자막 주소를 반복해서 부르지 않고, `GET /videos/{video_id}`의 `tracks`를 다시 확인한다.

## FastAPI 검증 오류 (`422`)

**공통 형식으로 감싼다.** FastAPI의 기본 모양인 `{"detail": [...]}`은 내보내지 않는다. 번호는 `422`를 그대로 쓴다.

예: `POST /history`에 `{"position_ms": -1}`을 보냈을 때 (`video_id`를 빠뜨렸다)

```json
{
  "error": {
    "code": "invalid_request",
    "message": "보낸 값이 올바르지 않습니다.",
    "fields": [
      { "field": "video_id", "message": "Field required" },
      { "field": "position_ms", "message": "Input should be greater than or equal to 0" }
    ]
  }
}
```

FastAPI 기본 응답에는 사용자가 보낸 값(`input`)이 그대로 들어 있다. 이 형식에는 넣지 않는다.

## 오류 코드

1. 영어 소문자와 밑줄로 쓴다.
2. 화면이 다르게 움직여야 할 때만 새로 만든다. 나머지는 위 표의 기본 `code`를 쓴다.
3. 새 이름은 `대상_이유`로 짓는다. 예: `video_not_found`, `audio_unreadable`.
4. `code` 하나는 상태 코드 하나에만 쓴다.
5. 새 `code`는 아래 표에 더하고 알린다. 이름을 바꾸거나 빼는 것은 상균이 승인한 뒤에 한다.

| `code` | 번호 | 언제 | 쓰는 API |
| --- | --- | --- | --- |
| `video_not_found` | `404` | 영상이 없거나 공개 전 | 영상에 딸린 모든 API |
| `description_not_found` | `404` | 해설이 아직 없음 | #76 |
| `captions_not_found` | `404` | 자막이 아직 없음 | #77 |
| `audio_unreadable` | `400` | 음성 파일을 읽을 수 없음 | #78 |
| `ai_unavailable` | `503` | 외부 AI가 응답하지 않거나, 시간이 넘었거나, 사용 한도를 넘음 | 요청을 받고 바로 AI를 부르는 API |

## 화면이 할 일

다시 시도할 수 있는지는 상태 코드로, 보여 줄 문구는 `code`로 정한다.

| 오류 | 화면 문구 (초안) | [다시 시도] 버튼 |
| --- | --- | --- |
| 연결 끊김 (응답 없음) | 서버에 연결하지 못했습니다. 인터넷 연결을 확인해 주세요. | 있음 |
| `503` `ai_unavailable` | AI가 잠시 응답하지 않습니다. 잠시 뒤에 다시 시도해 주세요. | 있음 |
| `429`와 나머지 `5xx` | 잠시 문제가 생겼습니다. 잠시 뒤에 다시 시도해 주세요. | 있음 |
| `401` | 로그인이 필요합니다. | 없음. [로그인] 버튼 |
| `403` | 이 작업을 할 권한이 없습니다. | 없음 |
| `404` `video_not_found` | 영상을 찾을 수 없습니다. 삭제되었거나 공개되지 않은 영상입니다. | 없음. [홈으로] 버튼 |
| `404` `captions_not_found`, `description_not_found` | 문구 없음. 버튼만 끈다 | 없음 |
| 나머지 `4xx` | 요청을 처리하지 못했습니다. | 없음 |

- 모르는 `code`를 받으면 상태 코드만 보고 처리한다. 서버가 새 `code`를 더해도 화면은 멈추지 않는다.
- 화면이 자동으로 다시 보내지 않는다. 음성 인식과 검색은 보낼 때마다 AI 비용이 든다.
- 서버 앞에 있는 서비스(예: CloudFront)가 보낸 `502`, `504`는 본문이 이 형식이 아닐 수 있다. 그때도 상태 코드만 본다.
- 오류 문구는 `role="alert"`로 넣어 스크린 리더가 바로 읽게 한다.
- 최종 문구는 `docs/ux-messages.md`(#92)에서 정한다.

```ts
export type ApiErrorBody = {
  error: {
    code: string
    message: string
    fields?: { field: string; message: string }[]
  }
}

// 응답을 받지 못했으면 status는 0
export function canRetry(status: number): boolean {
  return status === 0 || status === 429 || status >= 500
}
```

## 서버에서 쓰는 방법

각 API는 아래처럼 한 줄로 오류를 보낸다. 기본 `code`로 충분하면 `HTTPException(403, "설명")`을 써도 된다.

```python
from src.errors import ApiError

raise ApiError(404, "captions_not_found", "이 영상에는 아직 자막이 없습니다.")
```

`backend/src/main.py`에는 `add_error_handlers`를 더한다. **CORS보다 먼저** 넣어야 `500`에도 CORS 머리글이 붙는다. 순서가 바뀌면 브라우저는 서버 오류를 연결 실패로 본다.

```python
from src.errors import add_error_handlers

app = FastAPI(title="jungle-final-project")
add_error_handlers(app)  # CORS보다 먼저 넣는다
app.add_middleware(CORSMiddleware, ...)
```

`backend/src/errors.py`:

```python
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("uvicorn.error")

# code를 따로 정하지 않았을 때 쓰는 기본 코드
DEFAULT_CODES = {
    400: "bad_request",
    401: "login_required",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "too_large",
    415: "unsupported_type",
    429: "too_many_requests",
    503: "service_unavailable",
}


class ApiError(HTTPException):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(status_code, message)
        self.code = code


def error_reply(status, code, message, fields=None, headers=None):
    error = {"code": code, "message": message}
    if fields:
        error["fields"] = fields
    headers = {**(headers or {}), "Cache-Control": "no-store"}
    return JSONResponse({"error": error}, status, headers)


async def on_http_error(request: Request, error: StarletteHTTPException):
    status = error.status_code
    default = "bad_request" if status < 500 else "server_error"
    code = getattr(error, "code", DEFAULT_CODES.get(status, default))
    return error_reply(status, code, str(error.detail), headers=error.headers)


async def on_invalid_request(request: Request, error: RequestValidationError):
    fields = []
    for e in error.errors():
        # loc은 ("query", "size")처럼 온다. 깨진 JSON은 이름이 없어 "body"로 적는다
        names = [] if e["type"] == "json_invalid" else e["loc"][1:]
        field = ".".join(str(name) for name in names) or e["loc"][0]
        fields.append({"field": field, "message": e["msg"]})
    return error_reply(422, "invalid_request", "보낸 값이 올바르지 않습니다.", fields)


async def catch_unexpected(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception:
        logger.exception("%s %s", request.method, request.url.path)
        return error_reply(500, "server_error", "서버에서 처리하지 못했습니다.")


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, on_http_error)
    app.add_exception_handler(RequestValidationError, on_invalid_request)
    app.middleware("http")(catch_unexpected)
```

2026-12-22에 `dev`(5f82660)의 서버에 넣어 실행했다. 위 표의 상태 코드가 모두 이 형식으로 나왔고, 기존 테스트 3개와 `ruff` 검사도 통과했다. `dev`에는 아직 넣지 않았으므로 지금은 `{"detail": ...}`로 나온다.

## 여기에 없는 것

- 각 API가 주고받는 내용: "주소" 표의 "정하는 곳"에서 정한다.
- 라이브 채팅과 자막의 WebSocket 오류: I5를 정할 때 함께 정한다.
- 해설·자막 작업의 실패 기록: I4에서 정한다. 화면은 I1의 `tracks`로 본다.

## 승인 전에 확인할 것

- [x] 혜성: 목록은 `page`, `size`로 나누고 한 번에 20개씩 받는다.
- [x] 혜성: 시청 기록과 관리자 비용 화면만 로그인이 필요하다.
- [ ] 준우: 검색 결과에 `video_id`만이 아니라 I1의 영상 정보도 함께 담을 수 있는가? 그러지 않으면 화면이 결과 수만큼 요청을 더 보내야 한다.
- [x] 혜성: 위 코드를 `backend/src/errors.py`로 넣는다. 코드는 혜성이 추가한다.
- [ ] 건호: 이미 처리 중인 영상에 처리 시작을 다시 요청하면, `409`가 아니라 하던 작업을 돌려주는 것이 I4와 맞는가?
- [ ] 준우: 음성 파일은 몇 초, 몇 MB를 넘으면 `413`인가? (확정 필요)

## 근거

- FastAPI 오류 처리: https://fastapi.tiangolo.com/tutorial/handling-errors/
