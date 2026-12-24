"""python -m pytest test_live.py — S3 없이 번호, 버퍼, 끊김, 이름 검사를 확인해요."""

import os
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("BUCKET", "test")
import live


class FakeS3:
    def __init__(self, used=(), broken=()):
        self.used, self.broken, self.saved = used, broken, {}

    def get_paginator(self, _):
        return self

    def paginate(self, Bucket, Prefix):
        return [{"Contents": [{"Key": f"{Prefix}{n:06}.ts"} for n in self.used]}]

    def put_object(self, Key, Body, **_):
        if Key.rsplit("/", 1)[1] in self.broken:
            raise OSError
        self.saved[Key] = Body


def run(tmp_path, monkeypatch, s3, count, wait):
    now = [1000.0]
    monkeypatch.setattr(live.time, "time", lambda: now[0])
    with ThreadPoolExecutor(1) as pool:
        app = live.Live(s3, pool)
        app.event("start live/a")
        for i in range(count):
            part = tmp_path / f"{i}"
            part.write_bytes(b"x")
            app.event(f"seg live/a {part} 2.0")
    now[0] += wait
    app.tick()
    return app, s3.saved.get("hls/live/a/index.m3u8", b"").decode()


def test_delay_then_window(tmp_path, monkeypatch):
    _, early = run(tmp_path, monkeypatch, FakeS3(), 20, live.DELAY - 1)
    assert early == ""
    _, text = run(tmp_path, monkeypatch, FakeS3(), 20, live.DELAY)
    assert text.count("#EXTINF") == live.WINDOW and "MEDIA-SEQUENCE:5\n" in text
    assert "ENDLIST" not in text and "#EXT-X-DISCONTINUITY\n" not in text


def test_end_keeps_everything(tmp_path, monkeypatch):
    app, text = run(tmp_path, monkeypatch, FakeS3(), 20, 100)
    assert text.count("#EXTINF") == 20 and text.endswith("#EXT-X-ENDLIST\n") and not app.streams


def test_restart_does_not_overwrite(tmp_path, monkeypatch):
    _, text = run(tmp_path, monkeypatch, FakeS3(used=[0, 1, 2]), 1, live.DELAY)
    assert "000003.ts" in text and "#EXT-X-DISCONTINUITY\n" in text


def test_lost_part_marks_a_break(tmp_path, monkeypatch):
    _, text = run(tmp_path, monkeypatch, FakeS3(broken=["000001.ts"]), 3, live.DELAY)
    assert "000001.ts" not in text and text.count("#EXT-X-DISCONTINUITY\n") == 1


def test_bad_names_are_ignored():
    app = live.Live(FakeS3(), None)
    for line in ("start live/../raw", "start other/a", "start live/a/b", "", "seg", "bye live/a"):
        app.event(line)
    assert not app.streams
