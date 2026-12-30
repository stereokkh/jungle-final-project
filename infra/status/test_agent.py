"""python -m pytest test_agent.py — 서버 없이 숫자를 읽는 부분만 확인해요."""

import os
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

os.environ.setdefault("SERVER", "main")
import agent


def test_reads_proc_and_events(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "PROC", tmp_path)
    monkeypatch.setattr(agent, "EVENTS", tmp_path / "events")
    (tmp_path / "net").mkdir()
    (tmp_path / "stat").write_text("cpu  10 0 20 60 10 0 0 0 0 0\ncpu0 1 1 1 1\n")
    (tmp_path / "meminfo").write_text("MemTotal: 1000 kB\nMemFree: 1 kB\nMemAvailable: 250 kB\n")
    (tmp_path / "net/route").write_text("Iface\tDestination\nens5\t00000000\ndocker0\t000011AC\n")
    rest = "0 " * 7
    (tmp_path / "net/dev").write_text(f"a\nb\n    lo: 9 {rest}9 0\n  ens5: 70 {rest}80 0\n")
    assert agent.cpu_times() == (30, 100)
    assert (agent.memory(), agent.network()) == (75, (70, 80))

    assert agent.broadcasts(1000) == 0  # 방송을 받은 적이 없어요
    (tmp_path / "events").write_text(
        "start live/a\nseg live/a /rec/live/a/990-5.ts 2\nseg live/a /rec/live/a/992-5.ts 2\n"
        "seg live/b /rec/live/b/991-5.ts 2\nseg live/old /rec/live/old/900-5.ts 2\n"
    )
    assert agent.broadcasts(1000) == 2


def test_live_server_forgets_itself_when_it_stops(monkeypatch):
    said = []
    conn = SimpleNamespace(execute=said.append)
    monkeypatch.setitem(sys.modules, "src.db", SimpleNamespace(connect=lambda: nullcontext(conn)))
    with pytest.raises(SystemExit):
        agent.leave()
    assert "server = 'live'" in said[0]
