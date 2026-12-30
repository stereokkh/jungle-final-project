from inspect import iscoroutinefunction

import pytest
from fastapi.testclient import TestClient

from src.api import health
from src.config import Settings
from src.main import app

client = TestClient(app)


def allowed_origin(origin: str) -> str | None:
    res = client.get("/api/v1/health", headers={"Origin": origin})
    return res.headers.get("access-control-allow-origin")


def test_health():
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}
    # DB를 기다리는 요청이 스레드를 다 써도 답해야 해요.
    assert iscoroutinefunction(health)


@pytest.mark.parametrize(
    "method, path",
    [
        ("POST", "/login"),
        ("GET", "/history"),
        ("POST", "/history"),
        ("GET", "/admin/costs"),
        ("GET", "/videos/a/comments"),
        ("PUT", "/videos/a/vote"),
    ],
)
def test_login_apis_are_off_by_default(method, path):
    assert client.request(method, f"/api/v1{path}", json={}).status_code == 404


def test_cors_allows_only_our_origin():
    assert allowed_origin("http://localhost:5173") == "http://localhost:5173"
    assert allowed_origin("https://evil.example") is None


def test_origins_split_by_comma():
    s = Settings(allowed_origins="https://a.example, https://b.example")
    assert s.origins == ["https://a.example", "https://b.example"]
