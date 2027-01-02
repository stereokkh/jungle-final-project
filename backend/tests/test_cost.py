import os
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from src.config import settings
from src.modules.cost import log_ai_call
from src.modules.cost.prices import PRICES, Price, cost_of

SCHEMA = Path(__file__).parents[1] / "src/modules/cost/schema.sql"
VISION = ("example-ai", "example-vision-1", "token")
TTS = ("example-ai", "example-tts-1", "char")
CALL = {
    "part": "description",
    "provider": "example-ai",
    "model": "example-vision-1",
    "unit": "token",
}


@pytest.fixture(autouse=True)
def prices(monkeypatch):
    def price(per_input, cached, output):
        amounts = (Decimal(per_input), Decimal(cached), Decimal(output))
        return Price(1_000_000, *amounts, "2026-12-22", "https://example.com")

    monkeypatch.setitem(PRICES, VISION, price("1", "0.1", "4"))
    monkeypatch.setitem(PRICES, TTS, price("20", "20", "0"))


@pytest.fixture
def rows(monkeypatch):
    # 표를 지우고 다시 만들기 때문에 진짜 DB 주소(DATABASE_URL)는 쓰지 않아요.
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL이 없어요")
    monkeypatch.setattr(settings, "database_url", url)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS ai_calls")
        conn.execute(SCHEMA.read_text(encoding="utf-8"))
        yield lambda columns: conn.execute(
            f"SELECT {columns} FROM ai_calls ORDER BY id"
        ).fetchall()


def test_cost_matches_the_document():
    assert cost_of(*VISION, 61000, 0, 1800) == Decimal("0.0682")
    assert cost_of(*TTS, 640, 0, None) == Decimal("0.0128")
    assert cost_of(*VISION, 1000, 400, 0) == Decimal("0.00064")


def test_caption_models_have_prices():
    # worker.py의 spent()가 적는 이름 그대로예요. 이름이 어긋나면 금액이 비어요
    minute = cost_of("aws", "amazon-transcribe", "audio_ms", 60_000, 0, None)
    assert minute == Decimal("0.006")
    quick = cost_of("aws", "amazon-transcribe-sync", "audio_ms", 60_000, 0, None)
    assert round(quick, 4) == Decimal("0.0070")
    claude = ("aws", "global.anthropic.claude-haiku-5-5", "token")
    assert cost_of(*claude, 1_000_000, 0, 1_000_000) == Decimal("0.60")


def test_unknown_cost_is_none_not_zero():
    assert cost_of("example-ai", "new-model", "token", 10, 0, 10) is None
    assert cost_of(*VISION, None, 0, None) is None
    assert cost_of(*VISION, 10, 0, None) is None
    assert cost_of("self", "whisper", "audio_ms", 5000, 0, None) == 0


def test_one_call_writes_one_row(rows):
    log_ai_call(
        **CALL,
        video_id="v_1",
        job_key="v_1:description:1",
        input_amount=61000,
        output_amount=1800,
    )
    assert rows(
        "part, provider, model, video_id, job_key, unit, input_amount,"
        " cached_input_amount, output_amount, cost_usd, ok"
    ) == [
        ("description", "example-ai", "example-vision-1", "v_1", "v_1:description:1")
        + ("token", 61000, 0, 1800, Decimal("0.0682"), True)
    ]


def test_failed_call_and_given_cost(rows):
    log_ai_call(**CALL, ok=False)
    log_ai_call(**CALL, input_amount=10, output_amount=10, cost_usd=0.00001234)
    assert rows("cost_usd, ok") == [(None, False), (Decimal("0.00001234"), True)]


def test_none_cache_and_float_amounts_are_kept(rows):
    log_ai_call(
        **CALL, input_amount=1000.4, cached_input_amount=None, output_amount=9.6
    )
    assert rows("input_amount, cached_input_amount, output_amount, cost_usd") == [
        (1000, 0, 10, Decimal("0.00104"))
    ]


def test_wrong_values_are_logged_but_do_not_stop(rows, caplog):
    log_ai_call(**CALL | {"part": "typo"})
    log_ai_call(**CALL, input_amount=10, cached_input_amount=20, output_amount=1)
    log_ai_call(**CALL, cost_usd=float("nan"))
    assert rows("id") == []
    assert caplog.text.count("기록하지 못했어요") == 3


@pytest.mark.parametrize(
    "url",
    [
        "",
        "postgresql://u:hidden-pw@127.0.0.1:1/none",
        "postgresql+psycopg://u:hidden-pw@127.0.0.1:1/none",
        "postgresql://u:%zzhidden-pw@127.0.0.1:1/none",
        "postgresql://u:a@hidden-pw@127.0.0.1:1/none",
    ],
)
def test_no_database_does_not_stop_or_leak(monkeypatch, caplog, url):
    monkeypatch.setattr(settings, "database_url", url)
    log_ai_call(**CALL, input_amount=1, output_amount=1)
    assert "기록하지 못했어요" in caplog.text
    assert "hidden-pw" not in caplog.text
