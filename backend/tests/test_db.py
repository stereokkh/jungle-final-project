import os
import time
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from src.config import settings
from src.db import connect


@pytest.fixture
def db(monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL이 없어요")
    monkeypatch.setattr(settings, "database_url", url)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS pool_test")
        conn.execute("CREATE TABLE pool_test (n integer)")
        yield conn
        conn.execute("DROP TABLE pool_test")


def pid() -> int:
    with connect() as conn:
        return conn.execute("SELECT pg_backend_pid() AS pid").fetchone()["pid"]


def test_connections_are_reused(db):
    with ThreadPoolExecutor(40) as many:
        pids = list(many.map(lambda _: pid(), range(400)))
    assert len(set(pids)) <= 10


def test_saves_and_rolls_back(db):
    with connect() as conn:
        conn.execute("INSERT INTO pool_test VALUES (1)")
    with pytest.raises(ZeroDivisionError):
        with connect() as conn:
            conn.execute("INSERT INTO pool_test VALUES (2)")
            1 / 0
    assert db.execute("SELECT n FROM pool_test").fetchall() == [(1,)]


def test_survives_closed_connections(db):
    # DB가 다시 켜지면 열어 둔 연결이 모두 끊겨요.
    with ThreadPoolExecutor(40) as many:
        list(many.map(lambda _: pid(), range(400)))
    db.execute(
        """SELECT pg_terminate_backend(pid) FROM pg_stat_activity
           WHERE pid <> pg_backend_pid() AND datname = current_database()"""
    )
    begin = time.perf_counter()
    with ThreadPoolExecutor(40) as many:
        assert all(many.map(lambda _: pid(), range(80)))
    assert time.perf_counter() - begin < 2


def test_survives_changed_table(db):
    db.execute("INSERT INTO pool_test VALUES (1)")
    for _ in range(100):
        with connect() as conn:
            conn.execute("SELECT * FROM pool_test").fetchone()
    db.execute("ALTER TABLE pool_test ADD COLUMN m integer")
    for _ in range(20):
        with connect() as conn:
            row = conn.execute("SELECT * FROM pool_test").fetchone()
        assert row == {"n": 1, "m": None}


def test_error_hides_the_address(monkeypatch, caplog):
    url = "postgresql://me:secret-pw@127.0.0.1:1/none"
    monkeypatch.setattr(settings, "database_url", url)
    with pytest.raises(RuntimeError) as error:
        with connect():
            pass
    assert "secret-pw" not in str(error.value) + caplog.text
    assert "127.0.0.1" not in str(error.value) + caplog.text
