import base64
import json
import threading
import urllib.error
import urllib.request
from urllib.parse import quote

import pytest

import input_data
import prepare
import server

AUDIO = {"file": "a.mp4", "duration": 10.0, "timeline": [
    {"type": "sound", "start": 0.0, "end": 9.0, "label": "음악", "group": "음악", "also": ["노래"], "score": 0.9, "during_speech": True},
    {"type": "speech", "start": 4.0, "end": 5.0, "speaker": 2, "text": "안녕"},
    {"type": "speech", "start": 9.9, "end": 10.0, "speaker": None, "text": "끝"}]}
OCR = {"video": "a.mp4", "duration": 10.0, "texts": [
    {"start": 0.2, "end": 10.0, "text": "로고", "score": 1.0, "box": [0, 0, 1, 1], "shots": 20, "fixed": True},
    {"start": 3.9, "end": 6.0, "text": "안녕!", "score": 0.98, "box": [0, 0, 1, 1], "shots": 4, "fixed": False}]}
FRAMES = [{"name": "000004", "time": 0.8}, {"name": "000020", "time": 4.0}, {"name": "000040", "time": 8.0}]


def test_events_are_in_time_order_and_logo_is_apart():
    events, fixed = input_data.read_events(AUDIO, OCR)
    assert [e["text"] for e in events] == ["음악, 노래", "안녕!", "안녕", "끝"]
    assert [(e["text"], e["start"]) for e in fixed] == [("로고", 0.2)]


def test_text_read_from_the_picked_frame_goes_with_it():
    # 같은 프레임의 시각이 글자 결과에는 4.0, 프레임 결과에는 4.004로 적힌다
    event = {"start": 4.0, "end": 5.0, "text": "제목"}
    sections = input_data.make_sections([{"time": 0.0}, {"time": 4.004}], [event], 6.0)
    assert [len(s["events"]) for s in sections] == [0, 1]


def test_every_event_is_in_exactly_one_section():
    events, _ = input_data.read_events(AUDIO, OCR)
    sections = input_data.make_sections(FRAMES, events, 10.0)
    assert [(s["start"], s["end"]) for s in sections] == [(0.0, 4.0), (4.0, 8.0), (8.0, 10.0)]
    assert [[e["text"] for e in s["events"]] for s in sections] == [["음악, 노래", "안녕!"], ["안녕"], ["끝"]]


def test_without_frames_only_sections_with_events_remain():
    events, _ = input_data.read_events(AUDIO, None)
    sections = input_data.make_sections([], events, 10.0)
    assert [(s["start"], s["end"], len(s["events"])) for s in sections] == [(0.0, 5.0, 2), (5.0, 10.0, 1)]
    assert input_data.make_sections([], [], 10.0) == []


@pytest.mark.parametrize(("t", "text"), [(0, "0:00.0"), (59.96, "1:00.0"), (61.25, "1:01.3"), (3.42, "0:03.4")])
def test_clock(t, text):
    assert input_data.clock(t) == text


def test_section_text():
    events, _ = input_data.read_events(AUDIO, OCR)
    section = input_data.make_sections(FRAMES, events, 10.0)[1]
    assert input_data.section_text(section) == "[0:04.0~0:08.0]\n말(화자 B) 0:04.0~0:05.0: 안녕\n화면 0:04.0:"


def test_request_keeps_text_and_image_together(tmp_path):
    for f in FRAMES:
        (tmp_path / f"{f['name']}.jpg").write_bytes(f["name"].encode())
    events, fixed = input_data.read_events(AUDIO, OCR)
    request = input_data.build_request(input_data.make_sections(FRAMES, events, 10.0), 10.0, fixed, tmp_path)
    assert [p["type"] for p in request["input"]] == ["text"] + ["text", "image"] * 3
    assert "0:00.2~0:10.0: 로고" in request["input"][0]["text"]
    assert base64.b64decode(request["input"][4]["data"]) == b"000020"
    short = input_data.shorten(request)
    assert "생략" in short["input"][4]["data"]
    assert "생략" not in request["input"][4]["data"]


@pytest.fixture
def site(tmp_path, monkeypatch):
    for folder, name, data in (("audio-timeline", "a.json", AUDIO), ("audio-timeline", "a (다른 모델).json", AUDIO), ("screen-text", "a.json", OCR)):
        (tmp_path / folder / "out").mkdir(parents=True, exist_ok=True)
        (tmp_path / folder / "out" / name).write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "audio-timeline" / "out" / "broken.json").write_text("{", encoding="utf-8")
    (tmp_path / "audio-timeline" / "videos").mkdir()
    (tmp_path / "audio-timeline" / "videos" / "a.mp4").write_bytes(b"0123456789")
    place = tmp_path / "out" / "frames" / "a.mp4"
    place.mkdir(parents=True)
    for f in FRAMES:
        (place / f"{f['name']}.jpg").write_bytes(b"jpeg")
    (place / "frames.json").write_text(json.dumps({"video": "a.mp4", "method": "peek", "interval": 2, "has_audio": True,
                                                   "duration": 10.0, "frames": FRAMES}), encoding="utf-8")
    monkeypatch.setattr(server, "OUT", tmp_path / "out")
    monkeypatch.setattr(server, "HERE", tmp_path)
    monkeypatch.setattr(server.Handler, "library", server.Library(tmp_path), raising=False)
    web = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()

    def get(path, **headers):
        ask = urllib.request.Request(f"http://127.0.0.1:{web.server_port}{path}", headers=headers)
        try:
            with urllib.request.urlopen(ask, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    yield get
    web.shutdown()
    web.server_close()


def test_server(site):
    assert json.loads(site("/list")[1]) == [{"name": "a.mp4", "ready": 3}]
    view = json.loads(site("/item/a.mp4")[1])
    assert view["sources"]["audio"]["variant"] == "a"
    assert view["size"]["images"] == 3
    assert len(view["texts"]) == len(view["sections"]) == 3
    other = json.loads(site("/item/a.mp4?audio=" + quote("a (다른 모델)"))[1])
    assert other["sources"]["audio"]["variant"] == "a (다른 모델)"
    assert "생략" not in site("/request/a.mp4")[1].decode()
    assert site("/frame/a.mp4/000004") == (200, b"jpeg")
    assert site("/video/a.mp4", Range="bytes=2-4") == (206, b"234")


def test_server_refuses(site):
    for path in ("/item/b.mp4", "/frame/a.mp4/..%2Fframes.json", "/frame/a.mp4/999999", "/video/..%2Fa.mp4"):
        assert site(path)[0] == 404
    assert site("/list", Host="evil.example")[0] == 403


def test_missing_frame_file_is_explained(site, tmp_path):
    (tmp_path / "out" / "frames" / "a.mp4" / "000020.jpg").unlink()
    status, body = site("/item/a.mp4")
    assert status == 500
    assert "--redo-frames" in body.decode()


def test_prepare_refuses_to_overwrite_another_video(site, tmp_path):
    library = server.Handler.library
    assert prepare.clash(tmp_path / "a.mp4", library) is None
    assert prepare.clash(tmp_path / "A.mov", library) == "a.mp4"
    assert prepare.clash(tmp_path / "b.mp4", library) is None
    (tmp_path / "audio-timeline" / "out" / "b.json").write_text('{"file": "b.wav"}', encoding="utf-8")
    assert prepare.clash(tmp_path / "b.mp4", library) == "b.wav"


def test_failed_redo_keeps_old_frames(tmp_path, monkeypatch):
    """옛 프레임을 옮긴 뒤 새 폴더를 못 놓으면 옛 것을 되돌린다."""
    monkeypatch.setattr(server, "OUT", tmp_path)
    monkeypatch.setattr(prepare, "OUT", tmp_path)
    (tmp_path / "peek").mkdir()
    (tmp_path / "peek" / "extract.py").write_text(
        "Peek = None\ndef extract(video, out, interval, scorer):\n"
        "    return {'duration': 1.0, 'frames': []}\n", encoding="utf-8")
    old = tmp_path / "frames" / "a.mp4"
    old.mkdir(parents=True)
    (old / "000000.jpg").write_bytes(b"old")
    rename = prepare.Path.rename

    def fail_new(self, target):
        if target == old and not self.name.endswith("-old"):
            raise PermissionError("사용 중")
        return rename(self, target)

    monkeypatch.setattr(prepare.Path, "rename", fail_new)
    monkeypatch.delitem(prepare.sys.modules, "extract", raising=False)
    with pytest.raises(PermissionError):
        prepare.pick_frames(tmp_path / "a.mp4", tmp_path / "peek", tmp_path, 2, "even", True)
    assert (old / "000000.jpg").read_bytes() == b"old"
    monkeypatch.setattr(prepare.Path, "rename", rename)
    prepare.pick_frames(tmp_path / "a.mp4", tmp_path / "peek", tmp_path, 2, "even", True)
    assert [p.name for p in old.iterdir()] == ["frames.json"]
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".work")] == []
