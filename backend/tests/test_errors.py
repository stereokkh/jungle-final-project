from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient
from pydantic import BaseModel

from src.errors import ApiError, add_error_handlers
from src.main import app as real_app

ORIGIN = "http://localhost:5173"
app = FastAPI()
add_error_handlers(app)
app.add_middleware(CORSMiddleware, allow_origins=[ORIGIN])
client = TestClient(app, raise_server_exceptions=False, headers={"Origin": ORIGIN})


class Body(BaseModel):
    video_id: str


@app.get("/captions")
def captions():
    raise ApiError(404, "captions_not_found", "자막이 없습니다.")


@app.get("/forbidden")
def forbidden():
    raise HTTPException(403, "권한이 없습니다.")


@app.get("/same")
def same():
    raise HTTPException(304, headers={"ETag": "v1"})


@app.get("/broken")
def broken():
    raise RuntimeError("password=secret")


@app.get("/list")
def items(size: int = Query(20, ge=1)):
    return size


@app.post("/history")
def history(body: Body):
    return body


def check(res, status, code):
    assert (res.status_code, res.json()["error"]["code"]) == (status, code)
    assert res.headers["cache-control"] == "no-store"
    assert res.headers["access-control-allow-origin"] == ORIGIN
    return res.json()["error"]


def test_error_codes():
    check(client.get("/captions"), 404, "captions_not_found")
    check(client.get("/forbidden"), 403, "forbidden")
    check(client.get("/none"), 404, "not_found")
    check(client.post("/captions"), 405, "method_not_allowed")


def test_304_has_no_body():
    res = client.get("/same")
    assert (res.status_code, res.content, res.headers["etag"]) == (304, b"", "v1")
    assert "cache-control" not in res.headers


def test_unexpected_error_hides_details():
    error = check(client.get("/broken"), 500, "server_error")
    assert "secret" not in error["message"]


def test_invalid_request_names_the_field():
    def field(res):
        return check(res, 422, "invalid_request")["fields"][0]["field"]

    assert field(client.get("/list?size=0")) == "size"
    assert field(client.post("/history", json={})) == "video_id"
    assert field(client.post("/history", content="{")) == "body"


def test_real_app_uses_the_format():
    res = TestClient(real_app).get("/api/v1/none")
    assert res.json()["error"]["code"] == "not_found"
