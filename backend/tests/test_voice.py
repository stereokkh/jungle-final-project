import io
import json
import os
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from src.config import settings
from src.main import app
from src.modules.search.index import index
from src.modules.voice import router as voice

MODULES = Path(__file__).parents[1] / "src/modules"
ADD = """
INSERT INTO videos (video_id, origin, title, channel_id, category, status, published_at,
                    duration_ms, has_audio, thumbnail_url, playback_url)
VALUES (%s, 'upload', %s, 1, '음악', %s, now(), 1000, true, 't', 'p')
"""
client = TestClient(app, raise_server_exceptions=False)


def ask(text="잠 잘 때 듣기 좋은 거 틀어 줘", **body):
    return client.post("/api/v1/voice/ask", json={"text": text, **body})


def use(name, value):
    arguments = json.dumps(value) if isinstance(value, dict) else value
    return {"id": "1", "function": {"name": name, "arguments": arguments}}


@pytest.fixture
def ai(monkeypatch):
    # 표를 지우고 다시 만들기 때문에 진짜 DB 주소(DATABASE_URL)는 쓰지 않아요.
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL이 없어요")
    monkeypatch.setattr(settings, "database_url", url)
    monkeypatch.setattr(settings, "llm_base_url", "https://ai.test/v1")
    monkeypatch.setattr(settings, "llm_api_key", "test")
    monkeypatch.setattr(index, "search", lambda q: [("rain", 0.9), ("hidden", 0.9)])
    replies, sent = [], []

    def urlopen(request, timeout):  # 진짜 AI는 부르지 않아요
        sent.append(json.loads(request.data))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        usage = {"prompt_tokens": 100, "completion_tokens": 10}
        body = {"choices": [{"message": reply}], "usage": usage}
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr(voice.urllib.request, "urlopen", urlopen)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS ai_calls, videos, channels CASCADE")
        for name in ("cost", "videos"):
            conn.execute((MODULES / name / "schema.sql").read_text(encoding="utf-8"))
        conn.execute("INSERT INTO channels (name) VALUES ('소리공방')")
        conn.execute(ADD, ("rain", "비 소리", "published"))
        conn.execute(ADD, ("hidden", "준비 중", "processing"))
        yield replies, sent, conn


def test_find_and_play(ai):
    replies, sent, conn = ai
    replies += [
        {"tool_calls": [use("search_videos", {"query": "수면 음악"})]},
        {"tool_calls": [use("play_video", {"video_id": "rain"})]},
    ]
    assert ask().json() == {"commands": [], "video_id": "rain", "say": ""}
    found = json.loads(sent[1]["messages"][-1]["content"])["results"]
    assert [v["video_id"] for v in found] == ["rain"]  # 공개 전 영상은 알려 주지 않아요
    rows = conn.execute("SELECT part, input_amount, ok FROM ai_calls").fetchall()
    assert rows == [("voice", 100, True)] * 2


def test_several_commands_then_done(ai):
    replies, sent, _ = ai
    calls = [use("run_command", {"phrase": p}) for p in ("볼륨 크게", "10초 뒤로")]
    replies += [{"tool_calls": calls}, {"content": "했습니다."}]
    body = ask(
        "볼륨 올리고 십 초 뒤로 가 줘", phrases=["볼륨 크게", "10초 뒤로"]
    ).json()
    assert body["commands"] == ["볼륨 크게", "10초 뒤로"]
    assert "볼륨 크게" in sent[0]["messages"][1]["content"]


def test_watched_video_can_be_played_without_search(ai):
    replies, sent, _ = ai
    replies.append({"tool_calls": [use("play_video", {"video_id": "rain"})]})
    assert ask(watched=["gone", "hidden", "rain"]).json()["video_id"] == "rain"
    assert "비 소리" in sent[0]["messages"][1]["content"]


@pytest.mark.parametrize(
    "call",
    [
        use("play_video", {"video_id": "hidden"}),  # 찾은 적 없는 영상
        use("delete_all", {"x": "1"}),
        use("run_command", "깨진 JSON"),
        use("run_command", {"phrase": 3}),
        use("search_videos", {"query": " "}),
        {"id": "1"},
    ],
)
def test_wrong_tool_call_is_told_to_ai(ai, call):
    replies, sent, _ = ai
    replies += [{"tool_calls": [call]}, {"content": "맞는 영상이 없습니다."}]
    body = ask().json()
    assert body == {"commands": [], "video_id": None, "say": "맞는 영상이 없습니다."}
    assert "error" in sent[1]["messages"][-1]["content"]


def test_stops_after_four_calls(ai):
    replies, sent, _ = ai
    replies += [{"tool_calls": [use("search_videos", {"query": "비"})]}] * 9
    assert ask().status_code == 200
    assert len(sent) == 4


def test_ai_failure_is_503_and_logged(ai):
    replies, _, conn = ai
    replies.append(TimeoutError())
    assert ask().status_code == 503
    assert conn.execute("SELECT ok FROM ai_calls").fetchall() == [(False,)]


def test_commands_survive_a_later_ai_failure(ai):
    replies, sent, _ = ai
    call = use("run_command", {"phrase": "볼륨 크게"})
    replies += [{"tool_calls": [call]}, TimeoutError()]
    body = {"commands": ["볼륨 크게"], "video_id": None, "say": ""}
    assert ask(phrases=["볼륨 크게"]).json() == body
    assert len(sent) == 2


def test_daily_limit(ai, monkeypatch):
    replies, sent, _ = ai
    monkeypatch.setattr(voice, "DAILY_LIMIT", 1)
    replies.append({"content": "없습니다."})
    assert ask().status_code == 200
    assert ask().status_code == 429
    assert len(sent) == 1


def test_off_without_key(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    assert ask().status_code == 503
    assert ask("").status_code == 422
