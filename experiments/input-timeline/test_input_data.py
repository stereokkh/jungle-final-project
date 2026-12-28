import io
import json
import shutil
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

import pytest

import input_data
import jobs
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
    assert input_data.section_text(section) == "[0:04.0~0:08.0]\n말(화자 B) 0:04.0~0:05.0: 안녕\n프레임 0:04.0"


def test_long_lasting_text_is_written_once_with_its_time():
    _, fixed = input_data.read_events(AUDIO, OCR)
    assert input_data.fixed_text(fixed) == "오래 떠 있는 글자(로고 등)\n0:00.2~0:10.0: 로고"
    assert input_data.fixed_text([]) == ""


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
    tries = []  # 이름에 "실패"가 든 영상은 처음 한 번만 실패한다
    monkeypatch.setattr(jobs.Jobs, "process", lambda self, job: tries.append(job["name"]) or (
        "까닭" if "실패" in job["name"] and tries.count(job["name"]) == 1 else ""))
    monkeypatch.setattr(server.Handler, "jobs", jobs.Jobs(server.Handler.library, tmp_path / "videos", []), raising=False)
    # 시험하면서 진짜 휴지통을 채우지 않는다
    monkeypatch.setattr(jobs, "recycle", lambda paths: all(
        (shutil.rmtree(p) if p.is_dir() else p.unlink()) is None for p in paths))
    web = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()

    def get(path, body=None, **headers):
        if body is not None:
            headers.setdefault("Origin", f"http://127.0.0.1:{web.server_port}")
        ask = urllib.request.Request(f"http://127.0.0.1:{web.server_port}{path}", data=body, headers=headers)
        try:
            with urllib.request.urlopen(ask, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    yield get
    web.shutdown()
    web.server_close()


def test_server(site):
    assert [(r["name"], r["missing"]) for r in json.loads(site("/manage")[1])] == [("a.mp4", [])]
    view = json.loads(site("/item/a.mp4")[1])
    assert view["sources"]["audio"]["variant"] == "a"
    assert len(view["texts"]) == len(view["sections"]) == 3
    other = json.loads(site("/item/a.mp4?audio=" + quote("a (다른 모델)"))[1])
    assert other["sources"]["audio"]["variant"] == "a (다른 모델)"
    assert "로고" in view["fixed_text"]
    assert site("/frame/a.mp4/000004") == (200, b"jpeg")
    assert site("/video/a.mp4", Range="bytes=2-4") == (206, b"234")


def test_server_refuses(site):
    for path in ("/item/b.mp4", "/frame/a.mp4/..%2Fframes.json", "/frame/a.mp4/999999", "/video/..%2Fa.mp4"):
        assert site(path)[0] == 404
    assert site("/manage", Host="evil.example")[0] == 403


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


@pytest.fixture(scope="module")
def clip():
    """화면이 2장뿐인 진짜 mp4"""
    import av
    import numpy as np

    buffer = io.BytesIO()
    with av.open(buffer, "w", format="mp4") as out:
        stream = out.add_stream("mpeg4", rate=2)
        stream.width, stream.height, stream.pix_fmt = 64, 64, "yuv420p"
        for _ in range(2):
            out.mux(stream.encode(av.VideoFrame.from_ndarray(np.zeros((64, 64, 3), np.uint8))))
        out.mux(stream.encode())
    return buffer.getvalue()


def wait_for(site, name):
    for _ in range(100):
        job = next(j for j in json.loads(site("/manage")[1]) if j["name"] == name)
        if job["state"] in ("done", "fail"):
            return job
        time.sleep(0.02)
    raise AssertionError("끝나지 않음")


def test_upload_saves_and_processes(site, clip, tmp_path):
    status, body = site("/upload?name=" + quote("새 영상?.MP4"), clip)
    assert (status, json.loads(body)) == (200, {"name": "새 영상_.mp4"})
    assert (tmp_path / "videos" / "새 영상_.mp4").read_bytes() == clip
    assert wait_for(site, "새 영상_.mp4")["state"] == "done"
    assert "새 영상_.mp4" in [r["name"] for r in json.loads(site("/manage")[1])]
    # 영상과 다른 결과를 지웠어도 남은 프레임이 새 영상에 붙지 않는다
    (tmp_path / "out" / "frames" / "옛 영상.mp4").mkdir()
    assert json.loads(site("/upload?name=" + quote("옛 영상.mp4"), clip)[1]) == {"name": "옛 영상 (2).mp4"}
    # 확장자가 달라도 결과 이름이 겹치므로 번호를 붙인다
    assert json.loads(site("/upload?name=A.mov", clip)[1]) == {"name": "A (2).mov"}


def test_full_disk_is_told_even_for_a_big_file(site, monkeypatch):
    monkeypatch.setattr(jobs, "SPARE", 1 << 60)
    status, body = site("/upload?name=b.mp4", bytes(5 << 20))
    assert (status, body.decode()) == (507, "디스크에 남은 공간이 모자랍니다.")


def test_failed_job_can_be_tried_again(site, clip):
    name = json.loads(site("/upload?name=" + quote("실패.mp4"), clip)[1])["name"]
    job = wait_for(site, name)
    assert (job["state"], job["error"], job["missing"]) == ("fail", "까닭", ["소리", "화면 글자", "프레임"])
    assert site("/prepare?name=" + quote(name), b"")[0] == 200
    assert wait_for(site, name)["state"] == "done"
    assert [r["name"] for r in json.loads(site("/manage")[1])].count(name) == 1


def results_of(tmp_path, stem):
    """올린 영상에서 결과 세 가지를 뽑은 것처럼 만든다."""
    for folder, key in (("audio-timeline", "file"), ("screen-text", "video")):
        for ext in (".json", ".txt"):
            (tmp_path / folder / "out" / (stem + ext)).write_text(json.dumps({key: stem + ".mp4"}), encoding="utf-8")
    place = tmp_path / "out" / "frames" / (stem + ".mp4")
    place.mkdir(parents=True)
    (place / "frames.json").write_text('{"has_audio": true, "duration": 1, "frames": [{"name": "000000", "time": 0}]}', encoding="utf-8")


def files(folder):
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file())


def test_delete_removes_only_that_video_and_its_results(site, clip, tmp_path):
    before = files(tmp_path)
    for name in ("지울 것.mp4", "남길 것.mp4"):
        site("/upload?name=" + quote(name), clip)
        wait_for(site, name)
    results_of(tmp_path, "남길 것")
    kept = files(tmp_path)
    kept.remove(str(Path("videos") / "지울 것.mp4"))
    results_of(tmp_path, "지울 것")
    row = next(r for r in json.loads(site("/manage")[1]) if r["name"] == "지울 것.mp4")
    assert (row["shared"], row["missing"], row["thumb"], row["duration"]) == ("", [], "000000", 1)
    assert site("/delete?name=" + quote("지울 것.mp4"), b"")[0] == 200
    assert files(tmp_path) == kept
    assert site("/delete?name=" + quote("지울 것.mp4"), b"")[0] == 404
    site("/delete?name=" + quote("남길 것.mp4"), b"")
    assert files(tmp_path) == before
    # 다른 실험 폴더의 영상도 관리한다. 이 영상에서 뽑지 않은 결과는 남는다
    assert [(r["name"], r["shared"], r["missing"]) for r in json.loads(site("/manage")[1])] == [("a.mp4", "소리 시간표", [])]
    assert site("/delete?name=a.mp4", b"")[0] == 200
    assert files(tmp_path) == [str(Path("audio-timeline") / "out" / "broken.json")]


def test_delete_refuses(site, clip, tmp_path, monkeypatch):
    before = files(tmp_path)
    # 없는 영상, 바깥 경로, 다른 사이트에서 온 요청
    for name in ("none.mp4", "../a.mp4", "..", ""):
        assert site("/delete?name=" + quote(name, safe=""), b"")[0] == 404
    assert files(tmp_path) == before
    site("/upload?name=b.mp4", clip)
    wait_for(site, "b.mp4")
    assert site("/delete?name=b.mp4", b"", Origin="http://evil.example")[0] == 403
    results_of(tmp_path, "b")
    before = files(tmp_path)
    if server.os.name == "nt":  # 재생하느라 열려 있으면 결과도 지우지 않는다
        with (tmp_path / "videos" / "b.mp4").open("rb"):
            assert site("/delete?name=b.mp4", b"")[0] == 409
        assert files(tmp_path) == before
    monkeypatch.setattr(jobs, "recycle", lambda paths: False)
    assert site("/delete?name=b.mp4", b"")[0] == 500
    assert (tmp_path / "videos" / "b.mp4").exists()  # 다시 지울 수 있게 영상이 남는다


def test_delete_while_processing(site, clip, monkeypatch):
    """처리하는 중이면 막고, 기다리는 중이면 지우고 처리하지 않는다."""
    go, seen = threading.Event(), []
    monkeypatch.setattr(jobs.Jobs, "process", lambda self, job: seen.append(job["name"]) or go.wait(5) and "")
    for name in ("one.mp4", "two.mp4", "three.mp4"):
        site("/upload?name=" + name, clip)
    while not seen:
        time.sleep(0.01)
    assert site("/delete?name=one.mp4", b"")[0] == 409
    assert site("/delete?name=two.mp4", b"")[0] == 200
    go.set()
    wait_for(site, "three.mp4")
    assert seen == ["one.mp4", "three.mp4"]


def test_list_skips_a_video_deleted_meanwhile(tmp_path):
    item = {"path": tmp_path / "gone.mp4", "audio": {}, "ocr": None, "frames": None}
    assert server.managed({"gone.mp4": item}, {tmp_path: ""}, []) == []


def test_pages(site):
    for path in ("/", "/videos", "/common.css", "/common.js"):
        assert site(path)[0] == 200
    assert site("/videos/x")[0] == 404


def test_bad_uploads_leave_no_file(site, clip, tmp_path):
    for path, body, status in (("/upload?name=a.txt", clip, 400), ("/upload?name=b.mp4", b"", 400),
                               ("/upload?name=b.mp4", b"not a video", 400), ("/prepare?name=none.mp4", b"", 404)):
        assert site(path, body)[0] == status
    assert site("/upload?name=b.mp4", clip, Origin="http://evil.example")[0] == 403
    assert not (tmp_path / "videos").exists() or list((tmp_path / "videos").iterdir()) == []
    assert [r["name"] for r in json.loads(site("/manage")[1])] == ["a.mp4"]


@pytest.mark.parametrize(("raw", "name"), [("C:\\x\\a.MP4", ("a", ".mp4")), ("con.mp4", ("_con", ".mp4")), ("t ..mp4", ("t", ".mp4")),
                                           ("../../b.webm", ("b", ".webm"))])
def test_clean_name(raw, name):
    assert jobs.clean_name(raw, server.TYPES) == name
