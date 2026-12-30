import hashlib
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
    monkeypatch.setattr(server.Handler, "library", server.Library(tmp_path, tmp_path / "peek-poc"), raising=False)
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


def test_delete_takes_everything_made_from_the_video(site, tmp_path, monkeypatch):
    """이름이 비슷하거나 같아도 다른 영상에서 나온 것은 남는다."""
    def put(path, data=b""):
        file = tmp_path / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        return str(Path(path))

    def extras(name, copied, video, tag):
        """영상 하나로 여러 실험을 돌린 것처럼 만든다."""
        stem, project = Path(name).stem, hashlib.sha256(video).hexdigest()[:16]
        return [put(f"audio-timeline/videos/{stem} (분리 대사).wav"), put(f"audio-timeline/videos/{stem} (효과음).wav"),
                put(f"audio-timeline/out/{stem} (분리 대사).json", {"file": f"{stem} (분리 대사).wav"}),
                put(f"audio-timeline/out/{stem} (분리 대사).txt"),
                put(f"frame-select/out/{tag}/result.json", {"video": name}), put(f"frame-select/out/{tag}/graph.png"),
                put(f"peek-poc/out/{tag}/result.json", {"name": copied, "video": "video.mp4"}),
                put(f"peek-poc/out/{tag}/video.mp4", video), put(f"peek-poc/out/{tag}/frames/0.jpg"),
                put(f"narration-editor/data/projects/{project}.json", {"name": copied}),
                put(f"narration-editor/data/videos/{project}.mp4", video)]

    samples = "narration-editor/data/samples"
    put(f"{samples}/s.mp4", b"sample"), put(f"{samples}/s.json", [{"start": 0, "text": "해설"}])
    put(f"{samples}/s (2).mp4", b"other!"), put(f"{samples}/s (2).json", [])
    put("vlm-caption/results/final/s.json", {})
    extras("s.mp4", "올리기 전 이름.mp4", b"sample", "one")  # 복사본의 이름이 달라도 내용이 같으면 이 영상의 것이다
    kept = extras("s (2).mp4", "s.mp4", b"other!", "two")  # 이름은 s.mp4지만 내용이 다르다
    ids = [hashlib.sha256(video).hexdigest()[:16] for video in (b"sample", b"other!")]
    rows = [json.dumps({"id": i, "text": "줄\u2028바꿈"}, ensure_ascii=False) + "\n" for i in ids]
    put("narration-editor/data/train.jsonl", "".join(rows).encode())
    before = files(tmp_path)

    # 중간에 막히면 영상이 남고, 다시 지우면 남은 것까지 모두 지운다
    send, project = jobs.recycle, f"{ids[0]}.json"
    monkeypatch.setattr(jobs, "recycle", lambda paths: paths[0].name != project and send(paths))
    assert site("/delete?name=s.mp4", b"")[0] == 500
    assert (tmp_path / samples / "s.mp4").exists()
    monkeypatch.setattr(jobs, "recycle", send)
    assert site("/delete?name=s.mp4", b"")[0] == 200
    left = files(tmp_path)
    assert set(kept) <= set(left)
    assert [f for f in left if Path(f).name in ("s.mp4", "s.json")] == [str(Path("vlm-caption/results/final/s.json"))]
    assert not [f for f in left if "one" in Path(f).parts or Path(f).stem == ids[0] or Path(f).name.startswith("s (분리")]
    assert len(before) - len(left) == 13
    assert (tmp_path / "narration-editor/data/train.jsonl").read_text(encoding="utf-8") == rows[1]

    assert site("/delete?name=" + quote("s (2).mp4"), b"")[0] == 200
    assert not set(kept) & set(files(tmp_path))
    assert (tmp_path / "narration-editor/data/train.jsonl").read_text(encoding="utf-8") == ""


def test_delete_leaves_what_may_belong_to_another_video(site, tmp_path):
    folder, copy = tmp_path / "audio-timeline" / "videos", tmp_path / "peek-poc" / "out" / "one"
    (folder / "a.mov").write_bytes(b"0123456789")  # a.mp4와 내용도, 확장자를 뺀 이름도 같다
    (folder / "a (분리 대사).wav").write_bytes(b"")
    copy.mkdir(parents=True)
    (copy / "video.mp4").write_bytes(b"0123456789")
    (copy / "result.json").write_text(json.dumps({"name": "a.mov", "video": "video.mp4"}), encoding="utf-8")
    assert site("/delete?name=a.mp4", b"")[0] == 200
    assert (folder / "a (분리 대사).wav").exists() and copy.exists()
    assert site("/delete?name=a.mov", b"")[0] == 200
    assert not (folder / "a (분리 대사).wav").exists() and not copy.exists()


def test_delete_stops_when_results_may_be_of_another_video(site, tmp_path):
    clips = tmp_path / "vlm-caption" / "out" / "clips"
    clips.mkdir(parents=True)
    (clips / "a.mp4").write_bytes(b"other")  # 이름만 같다
    before = files(tmp_path)
    assert site("/delete?name=a.mp4", b"")[0] == 409
    assert files(tmp_path) == before
    (clips / "a.mp4").write_bytes(b"0123456789")  # 똑같은 영상이면 지운다
    assert site("/delete?name=a.mp4", b"")[0] == 200


def test_delete_waits_for_the_training_file(site, tmp_path):
    data = tmp_path / "narration-editor" / "data"
    (data / "projects").mkdir(parents=True)
    project = hashlib.sha256(b"0123456789").hexdigest()[:16]
    (data / "projects" / f"{project}.json").write_text('{"name": "a.mp4"}', encoding="utf-8")
    (data / "train.jsonl").write_text(json.dumps({"id": project}) + "\n", encoding="utf-8")
    before = files(tmp_path)
    if server.os.name == "nt":
        with (data / "train.jsonl").open("rb"):
            assert site("/delete?name=a.mp4", b"")[0] == 409
        assert files(tmp_path) == before
    assert site("/delete?name=a.mp4", b"")[0] == 200
    assert (data / "train.jsonl").read_text(encoding="utf-8") == ""


def test_prepare_starts(tmp_path, clip, monkeypatch, capsys):
    """처리 전체를 돌리지 않고, 단계마다 부르는 곳까지 간다."""
    monkeypatch.setattr(server, "HERE", tmp_path)
    monkeypatch.setattr(server, "OUT", tmp_path / "out")
    (tmp_path / "videos").mkdir()
    (tmp_path / "videos" / "b.mp4").write_bytes(clip)
    ran = []
    monkeypatch.setattr(prepare.subprocess, "run", lambda command, **_: ran.append(command[1]))
    monkeypatch.setattr(prepare, "pick_frames", lambda video, peek, *_: ran.append(peek.name))
    monkeypatch.setattr(prepare.sys, "argv", ["prepare.py", str(tmp_path / "videos" / "b.mp4"), "--experiments", str(tmp_path)])
    monkeypatch.setattr(prepare.sys.stdout, "reconfigure", lambda **_: None, raising=False)
    prepare.main()
    assert sorted(ran) == ["peek-poc", "screen_text.py"]  # 동시에 돌아서 순서는 정해져 있지 않다


def test_prepare_runs_steps_together(capsys):
    """셋이 함께 돌아야 지나갈 수 있는 문을 둔다. 하나가 실패해도 나머지는 끝까지 간다."""
    door, ended = threading.Barrier(3), []

    def make(step):
        door.wait(5)
        if step == "화면 글자":
            raise ValueError("글자를 못 읽음")
        ended.append(step)

    names = ["소리", "화면 글자", "프레임"]
    assert prepare.run_together("a.mp4", [(n, lambda n=n: make(n)) for n in names]) == ["화면 글자"]
    assert sorted(ended) == ["소리", "프레임"]
    out, err = capsys.readouterr()
    assert out.splitlines()[0] == "a.mp4: 소리, 화면 글자, 프레임"
    assert "글자를 못 읽음" in err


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
