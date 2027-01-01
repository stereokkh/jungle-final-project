import logging

from fastapi import FastAPI, HTTPException, Request, Response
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
    def __init__(
        self, status_code: int, code: str, message: str, reason: str | None = None
    ):
        super().__init__(status_code, message)
        self.code = code
        self.reason = reason  # 화면이 그대로 보여 줘도 되는 까닭


def error_reply(status, code, message, fields=None, headers=None, reason=None):
    error = {"code": code, "message": message}
    if fields:
        error["fields"] = fields
    if reason:
        error["reason"] = reason
    headers = {**(headers or {}), "Cache-Control": "no-store"}
    return JSONResponse({"error": error}, status, headers)


async def on_http_error(request: Request, error: StarletteHTTPException):
    status = error.status_code
    if status < 400:  # 304처럼 오류가 아닌 응답에는 본문을 붙이지 않아요
        return Response(status_code=status, headers=error.headers)
    default = "bad_request" if status < 500 else "server_error"
    code = getattr(error, "code", DEFAULT_CODES.get(status, default))
    reason = getattr(error, "reason", None)
    return error_reply(
        status, code, str(error.detail), headers=error.headers, reason=reason
    )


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
