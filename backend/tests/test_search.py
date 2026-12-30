import math
import os
import time
from pathlib import Path

import numpy as np
import psycopg
import pytest
from fastapi.testclient import TestClient

from src.config import settings
from src.main import app
from src.modules.search.e5_small import _gelu
from src.modules.search.index import index
from src.modules.search.names import EPISODE, find_episode, to_int

MODULES = Path(__file__).parents[1] / "src/modules"
ADD = """
INSERT INTO videos (video_id, origin, title, channel_id, category, status, published_at,
                    duration_ms, has_audio, thumbnail_url, playback_url)
VALUES (%s, 'upload', %s, 1, '음악', %s, now(), 1000, true, 't', 'p')
"""
WORDS = ("비", "김장", "축구")
client = TestClient(app, raise_server_exceptions=False)


def search(q):
    return client.get("/api/v1/search", params={"q": q})


@pytest.fixture
def videos(monkeypatch):
    # 표를 지우고 다시 만들기 때문에 진짜 DB 주소(DATABASE_URL)는 쓰지 않아요.
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL이 없어요")
    monkeypatch.setattr(settings, "database_url", url)
    asked = []

    def embed(text):  # 진짜 모델 대신, 정해 둔 낱말이 있는지로 벡터를 만들어요
        asked.append(text)
        vector = np.zeros(384, np.float32)
        vector[[i for i, word in enumerate(WORDS) if word in text] or [9]] = 1
        return vector / np.linalg.norm(vector)

    monkeypatch.setattr(index, "embed", embed)
    monkeypatch.setattr(index, "model", object())
    monkeypatch.setattr(index, "found", None)
    monkeypatch.setattr(index, "checked", time.monotonic())  # 뒤에서 돌지 않게
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS search_vectors, videos, channels CASCADE")
        for name in ("search", "videos"):  # 배포 때와 같은 순서예요
            conn.execute((MODULES / name / "schema.sql").read_text(encoding="utf-8"))
        conn.execute("INSERT INTO channels (name) VALUES ('소리공방')")
        for row in (
            ("a", "비 오는 날 김장", "published"),
            ("b", "비 소리", "published"),
            ("c", "비 소리 준비 중", "processing"),
        ):
            conn.execute(ADD, row)
        yield conn, asked


def test_not_ready_yet(videos):
    response = search("비")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


def test_best_first_and_only_published(videos):
    index.refresh()
    body = search("비").json()
    # a는 두 낱말이 섞여서 점수가 0.71이라 0.84에 못 미쳐요. c는 공개 전이에요.
    assert [v["video_id"] for v in body["items"]] == ["b"]
    assert body["items"][0]["score"] == 1
    assert body["items"][0]["channel"]["name"] == "소리공방"
    assert set(body) == {"items", "next_page"} and body["next_page"] is None


def test_nothing_found(videos):
    index.refresh()
    response = search("축구")
    assert response.status_code == 200
    assert response.json()["items"] == []


@pytest.mark.parametrize(
    "q", ["김장", "김장 영상 찾아 줘", "비 오는날 김장 틀어 주세요"]
)
def test_words_in_the_title_are_found_whatever_the_score(videos, q):
    conn, _ = videos
    # d는 점수가 1이지만 제목에 없어요. 제목에 있는 a가 앞에 나와요.
    conn.execute(ADD, ("d", "겨울 반찬", "published"))
    conn.execute("UPDATE videos SET description = '김장' WHERE video_id = 'd'")
    index.refresh()
    assert search(q).json()["items"][0]["video_id"] == "a"


def test_words_in_the_channel_name_are_found(videos):
    index.refresh()
    found = {v["video_id"] for v in search("소리 공방").json()["items"]}
    assert found == {"a", "b"}


@pytest.mark.parametrize("q", ["영상 틀어 줘", "소"])
def test_too_short_to_match_a_title(videos, q):
    index.refresh()
    assert search(q).json()["items"] == []


def test_only_changed_videos_are_computed_again(videos):
    conn, asked = videos
    index.refresh()
    assert len(asked) == 2
    index.refresh()
    assert len(asked) == 2
    conn.execute("UPDATE videos SET title = '김장' WHERE video_id = 'b'")
    index.refresh()
    assert asked[2:] == ["passage: 김장 소리공방  "]


@pytest.mark.parametrize("q", ["", "   ", "가" * 201, "\0"])
def test_wrong_words(q):
    assert search(q).status_code == 422


@pytest.mark.parametrize("q", ["짐장", "겨울철반찬", "겨울철 반챤 찾아 줘"])
def test_misspelled_words_are_found(videos, q):
    conn, _ = videos
    conn.execute(ADD, ("d", "겨울철 반찬", "published"))
    # 뜻 점수가 0이 되게 해서 글자로만 찾는지 봐요.
    conn.execute("UPDATE videos SET description = '축구' WHERE video_id = 'd'")
    index.refresh()
    found = [v["video_id"] for v in search(q).json()["items"]]
    assert found == ["a" if q == "짐장" else "d"]


def test_gelu_matches_the_exact_formula():
    x = np.linspace(-8, 8, 401, dtype=np.float32)
    exact = [v * (1 + math.erf(v / math.sqrt(2))) / 2 for v in x.tolist()]
    with np.errstate(over="ignore"):
        assert np.allclose(_gelu(x.copy()), exact, atol=2e-6)


@pytest.fixture
def series(videos):
    conn, _ = videos
    for video_id, episode in (("a", 21), ("b", 22), ("c", 23)):
        conn.execute(
            """UPDATE videos SET series_title = '저택의 비밀', episode = %s
               WHERE video_id = %s""",
            (episode, video_id),
        )
    index.refresh()


@pytest.mark.parametrize(
    "q",
    [
        "저택의 비밀 21회",
        "저택의 비밀 이십일 회 틀어 줘",
        "저택의비밀 21화",
        "저택의 비밀 스물한 번째",
        "음 저택의 비밀 21회 찾아 줘",
        "저택에 비밀 21회",
        "저택의 비밀 21회를 틀어 줘",
        "저택의 비밀 21화부터 보여 줘",
        "저택의 비밀 21강",
        "저태계 비밀 21회",
    ],
)
def test_same_episode_however_it_is_said(series, q):
    assert [v["video_id"] for v in search(q).json()["items"]] == ["a"]


@pytest.mark.parametrize("q", ["저택의 비밀 마지막 회 틀어 줘", "저택의 비밀 최신화"])
def test_last_published_episode(series, q):
    assert [v["video_id"] for v in search(q).json()["items"]] == ["b"]


def test_short_series_name_must_be_exact(videos, series):
    conn, _ = videos
    conn.execute("UPDATE videos SET series_title = '과학' WHERE video_id = 'a'")
    assert find_episode("과학 21강") == [("a", 1.0)]
    assert find_episode("화학 21강") is None


def test_missing_or_unpublished_episode_is_empty(series):
    assert search("저택의 비밀 99회").json()["items"] == []
    assert search("저택의 비밀 23회").json()["items"] == []


def test_unknown_series_falls_back_to_meaning(series):
    assert [v["video_id"] for v in search("비 3회").json()["items"]] == ["b"]


@pytest.mark.parametrize(
    "q",
    [
        "영화 한 편 틀어 줘",
        "애들이 부르는 노래",
        "두 번째 거 틀어 줘",
        "21회",
        "밤에 한강 산책",
    ],
)
def test_not_an_episode(q):
    assert not EPISODE.search(q)


@pytest.mark.parametrize(
    "word, number",
    [("21", 21), ("이십일", 21), ("스물한", 21), ("백이", 102), ("첫", 1)],
)
def test_numbers(word, number):
    assert to_int(word) == number


@pytest.mark.parametrize(
    "q", ["소리공방 채널", "소리 공방 채널 틀어 줘", "소리공방 채널 영상 보여 줘"]
)
def test_channel_newest_first(videos, q):
    conn, _ = videos
    conn.execute(
        """UPDATE videos SET published_at = now() + interval '1 hour'
           WHERE video_id = 'b'"""
    )
    index.refresh()
    assert [v["video_id"] for v in search(q).json()["items"]] == ["b", "a"]


@pytest.mark.parametrize("q", ["소리공방 채널에서 비 찾아 줘", "없는 채널 비 틀어 줘"])
def test_topic_or_unknown_channel_uses_meaning(videos, q):
    index.refresh()
    assert [v["video_id"] for v in search(q).json()["items"]] == ["b"]
