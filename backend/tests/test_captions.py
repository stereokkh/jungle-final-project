import copy
import json
import os
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.config import settings
from src.db import connect
from src.main import app
from src.modules.sound import load_captions, review
from src.modules.sound.captions import Captions, to_body, to_vtt
from src.modules.sound.review import Edit, change

MODULES = Path(__file__).parents[1] / "src/modules"
VIDEOS = """
INSERT INTO channels (name) VALUES ('집밥');
INSERT INTO videos (video_id, origin, title, channel_id, category, status,
                    published_at, duration_ms, has_audio, thumbnail_url, playback_url)
SELECT id, 'upload', '영상 ' || id, 1, '요리', status, now(), 60000, audio, 't', 'p'
FROM (VALUES ('a', 'published', true), ('b', 'published', true),
             ('hidden', 'review', true), ('silent', 'published', false))
     AS v (id, status, audio);
"""
# 모두 지어낸 글이에요.
TRACK = {
    "cues": [
        {
            "startMs": 4000,
            "endMs": 5500,
            "cueType": "sfx",
            "text": "문이 쾅",
            "words": [
                {"text": "문이", "startMs": 4000, "endMs": 5500},
                {
                    "text": "쾅",
                    "startMs": 4000,
                    "endMs": 5500,
                    "effect": "slam",
                    "fly": {"text": "쾅!", "x": 0.3, "y": 0.5},
                },
            ],
        },
        {
            "startMs": 200,
            "endMs": 3000,
            "cueType": "dialogue",
            "speaker": "진행자",
            "text": "불을 <줄여> 주세요\n\n이제 & 끝",
        },
        {"startMs": 8000, "endMs": 9000, "cueType": "bgm", "text": "잔잔한 음악"},
    ]
}
client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def db(monkeypatch):
    # 표를 지우고 다시 만들기 때문에 진짜 DB 주소(DATABASE_URL)는 쓰지 않아요.
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL이 없어요")
    monkeypatch.setattr(settings, "database_url", url)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "DROP TABLE IF EXISTS caption_tracks, ai_jobs, videos, channels CASCADE"
        )
        # sound는 두 번 실행돼도 괜찮아야 해요.
        for name in ("videos", "jobs", "sound", "sound"):
            path = MODULES / name / "schema.sql"
            conn.execute(path.read_text(encoding="utf-8"))
        conn.execute(VIDEOS)
        yield conn


def load(video_id="a", track=TRACK, *, replace=False):
    with connect() as conn:
        return load_captions.load(conn, video_id, track, replace=replace)


def get(video_id="a", query="", **headers):
    return client.get(f"/api/v1/videos/{video_id}/captions{query}", headers=headers)


def error(res):
    return res.status_code, res.json()["error"]["code"]


def test_json_follows_the_document(db):
    load()
    res = get()
    assert res.status_code == 200
    track = res.json()
    cues = track.pop("cues")
    assert track == {
        "schemaVersion": 1,
        "videoId": "a",
        "trackId": 1,
        "version": 1,
        "aiGenerated": True,
        "reviewed": False,
        "polishing": False,
        "credit": "AI가 만든 자막 (검수 전)",
        "usedFonts": ["pretendard"],
        "styles": {"default": {"fontKey": "pretendard", "fontScale": 0.045}},
    }
    assert [(c["id"], c["cueType"], c["layer"], c["speaker"]) for c in cues] == [
        (1, "dialogue", 0, "진행자"),
        (2, "sfx", 0, None),
        (3, "bgm", 1, None),
    ]
    assert [c["text"] for c in cues[1:]] == ["[문이 쾅]", "[♬ 잔잔한 음악]"]
    assert cues[1]["words"] == TRACK["cues"][0]["words"]
    status = db.execute("SELECT captions_status FROM videos WHERE video_id = 'a'")
    assert status.fetchone() == ("done",)


EFFECTS = """
slam hit ring shatter scream far fear sad laugh clap cheer crowd whistle breath
siren phone alarm doorbell bell beep blow honk knock open shut rattle thud burst
bark meow fire flow
"""


@pytest.mark.parametrize("effect", EFFECTS.split())
def test_every_effect_is_kept(effect):
    track = copy.deepcopy(TRACK)
    track["cues"][0]["words"][1]["effect"] = effect
    assert to_body(track)["cues"][1]["words"][1]["effect"] == effect


# 다듬은 자막에만 있는 칸이에요. 하나라도 조용히 빠지면 안 돼요.
FLY = {
    "text": "쾅!",
    "x": 0.3,
    "y": 0.5,
    "to": {"x": 0.4, "y": 1},
    "path": [[100, 0.3, 0.5], [600, 0.35, 0.5]],
    "startMs": 4000,
    "lastMs": 5400,
}
MUSIC = {"endMs": 20000, "stepMs": 100, "bars": "0123498765", "corner": "rb"}
SPOKEN = {"turn": True, "song": True, "original": "Turn it down", "language": "영어"}


def polished():
    track = copy.deepcopy(TRACK)
    track["cues"][0]["words"][1]["fly"] = copy.deepcopy(FLY)
    track["cues"][1] |= SPOKEN
    track["cues"][2]["music"] = dict(MUSIC)
    return track


def test_polished_fields_are_kept():
    body = to_body(polished())
    body = json.loads(json.dumps(body))  # DB에 다녀온 모양
    spoken, sound, music = body["cues"]
    assert {key: spoken[key] for key in SPOKEN} == SPOKEN
    assert sound["words"][1]["fly"] == FLY
    assert music["music"] == MUSIC
    # 검수 화면이 저장할 때도 같은 형식으로 한 번 더 검사해요.
    again = Captions.model_validate(body).model_dump(mode="json", exclude_none=True)
    assert again["cues"][1]["words"][1]["fly"] == FLY


@pytest.mark.parametrize(
    "change",
    [
        {"effect": "explode"},
        {"fly": FLY | {"to": {"x": 0.4, "y": 1.2}}},
        {"fly": FLY | {"path": [[100, 0.3]]}},
        {"fly": FLY | {"path": [[-1, 0.3, 0.5]]}},
    ],
)
def test_wrong_motion_is_refused(change):
    track = polished()
    track["cues"][0]["words"][1] |= change
    with pytest.raises(ValidationError):
        to_body(track)


@pytest.mark.parametrize(
    "change",
    [
        {"endMs": 8000},  # 줄이 시작할 때 이미 끝남
        {"stepMs": 0},
        {"bars": "0123"},  # 다섯 개씩이 아님
        {"bars": "0123x"},
        {"corner": "center"},
    ],
)
def test_wrong_music_is_refused(change):
    track = polished()
    track["cues"][2]["music"] |= change
    with pytest.raises(ValidationError):
        to_body(track)


def test_vtt(db):
    load()
    res = get(query="?format=vtt")
    assert res.headers["content-type"] == "text/vtt; charset=utf-8"
    assert res.text == (
        "WEBVTT\n\n"
        "1\n00:00:00.200 --> 00:00:03.000\n"
        "(진행자) 불을 &lt;줄여&gt; 주세요 이제 &amp; 끝\n\n"
        "2\n00:00:04.000 --> 00:00:05.500\n[문이 쾅]\n\n"
        "3\n00:00:08.000 --> 00:00:09.000\n[♬ 잔잔한 음악]\n"
    )


def test_vtt_time_after_an_hour():
    cue = {"id": 1, "startMs": 3_661_001, "endMs": 3_662_000, "speaker": None}
    text = to_vtt([cue | {"text": "a --> b"}])
    assert "01:01:01.001 --> 01:01:02.000\na --&gt; b\n" in text


def test_not_modified(db):
    load()
    tag = get().headers["etag"]
    assert tag != get(query="?format=vtt").headers["etag"]
    for sent in (tag, f"W/{tag}", f'"old", {tag}', "*"):
        res = get(**{"If-None-Match": sent})
        assert (res.status_code, res.content) == (304, b"")
        assert res.headers["etag"] == tag
    db.execute("UPDATE caption_tracks SET version = 2")
    assert get(**{"If-None-Match": tag}).status_code == 200


@pytest.mark.parametrize("query", ["", "?format=vtt"])
def test_missing(db, query):
    for video_id in ("none", "hidden", "%00"):
        assert error(get(video_id, query)) == (404, "video_not_found")
    res = get("b", query)
    assert error(res) == (404, "captions_not_found")
    assert res.headers["cache-control"] == "no-store"


def test_unknown_format_is_422():
    assert get(query="?format=srt").status_code == 422


def test_no_cues_is_200(db):
    load(track={"cues": []})
    assert get().json()["cues"] == []
    assert get(query="?format=vtt").text == "WEBVTT\n"


def test_loading_again_changes_nothing(db, monkeypatch):
    load()
    before = get()
    assert "그대로" in load(track={"cues": []})
    # 새 방법으로 만든 자막은 따로 저장하고, 보던 자막은 그대로 둬요.
    monkeypatch.setattr(load_captions, "METHOD_VERSION", 2)
    assert "공개하지" in load(track={"cues": []})
    assert get().text == before.text
    rows = db.execute("SELECT method_version, is_public FROM caption_tracks ORDER BY 1")
    assert rows.fetchall() == [(1, True), (2, False)]


def test_replace_updates_unreviewed_and_keeps_reviewed(db):
    load()
    first_tag = get().headers["etag"]
    cue = {"startMs": 500, "endMs": 2000, "cueType": "dialogue", "text": "새 자막"}
    assert load(track={"cues": [cue]}, replace=True) == "바꿨어요"
    res = get()
    assert res.status_code == 200
    assert res.headers["etag"] != first_tag
    assert res.json()["version"] == 2
    assert [c["text"] for c in res.json()["cues"]] == ["새 자막"]

    # 검수를 마쳤거나, 마치기 전이라도 사람이 고쳤으면 지우지 않아요.
    for touched in ("original = body", "original = NULL, reviewed = true"):
        db.execute(f"UPDATE caption_tracks SET {touched} WHERE video_id = 'a'")
        assert "바꾸지 않았어요" in load(track={"cues": []}, replace=True)
        assert [c["text"] for c in get().json()["cues"]] == ["새 자막"]


@pytest.mark.parametrize("video_id", ["none", "silent"])
def test_videos_that_get_no_captions(db, video_id):
    with pytest.raises(SystemExit):
        load(video_id)
    assert db.execute("SELECT count(*) FROM caption_tracks").fetchone() == (0,)


@pytest.mark.parametrize(
    "change",
    [
        {"endMs": 4000},  # 시작과 끝이 같음
        {"startMs": -1},
        {"startMs": 4000.5},
        {"cueType": "noise"},
        {"endMs": 5000},  # 단어가 줄보다 늦게 끝남
    ],
)
def test_wrong_track_is_refused(change):
    track = copy.deepcopy(TRACK)
    track["cues"][0] |= change
    with pytest.raises((ValidationError, KeyError)):
        to_body(track)


def test_unsure_reaches_review_and_survives_edit():
    """AI가 약하게 들은 줄의 표시가 저장과 고치기를 거쳐 검수 화면까지 가요."""
    line = {"cueType": "sfx", "startMs": 0, "endMs": 1000, "text": "웃음소리"}
    late = line | {"startMs": 5000, "endMs": 6000, "unsure": True}
    body = to_body({"cues": [line, late]})
    assert [cue.get("unsure") for cue in body["cues"]] == [None, True]

    fixed = review.change(
        body["cues"], body["cues"], [review.Edit(id=2, text="웃음")], 1
    )
    row = {"id": 1, "video_id": "a", "title": "", "playback_url": None, "version": 2}
    row |= {"reviewed": False, "original": body, "body": body | {"cues": fixed}}
    shown = review.show(row)["cues"]
    assert [cue["unsure"] for cue in shown] == [False, True]
    assert shown[1]["text"] == "[웃음]"


def test_beats_stay_inside_the_line():
    """박수의 박자가 저장되고, 줄 밖의 박자는 받지 않아요."""
    line = {"cueType": "sfx", "startMs": 1000, "endMs": 3000, "text": "박수 소리"}
    body = to_body({"cues": [line | {"beats": [1000, 1600, 2200]}]})
    assert body["cues"][0]["beats"] == [1000, 1600, 2200]
    with pytest.raises(ValidationError):
        to_body({"cues": [line | {"beats": [3000]}]})


def test_new_text_drops_beats():
    """박수를 다른 글로 고치면 박자도 사라져요. 글이 그대로면 남아요."""
    line = {"cueType": "sfx", "startMs": 1000, "endMs": 3000, "text": "박수 소리"}
    cues = to_body({"cues": [line | {"beats": [1000, 1600]}]})["cues"]
    new = change(cues, cues, [Edit(id=1, text="빗소리")], 1)
    assert new[0]["text"] == "[빗소리]" and "beats" not in new[0]
    assert change(cues, new, [Edit(id=1, text=cues[0]["text"])], 2)[0]["beats"]


TIMING = {
    "beats": [1000, 1600],
    "swell": [[1000, 1300, 0.8], [1500, 1900, 1.0]],
    "spans": [[1000, 1400]],
    "force": 1.4,
}


def test_timing_is_kept_until_the_text_changes():
    """움직임을 소리에 맞추는 칸이 저장되고, 글을 고치면 함께 사라져요."""
    line = {"cueType": "sfx", "startMs": 1000, "endMs": 3000, "text": "웃음소리"}
    cues = json.loads(json.dumps(to_body({"cues": [line | TIMING]})["cues"]))
    assert {key: cues[0][key] for key in TIMING} == TIMING
    new = change(cues, cues, [Edit(id=1, text="빗소리")], 1)
    assert not TIMING.keys() & new[0].keys()


def test_music_beats_are_kept():
    track = polished()
    track["cues"][2]["music"]["beats"] = [9000, 9500]
    assert to_body(track)["cues"][2]["music"]["beats"] == [9000, 9500]


def test_words_are_moved_into_a_delayed_line():
    """줄의 시작을 늦춰 단어가 줄보다 먼저 시작해도, 그 영상의 자막을 버리지 않아요."""
    times = [(100, 500), (600, 1400), (1400, 2000)]
    words = [{"text": "가", "startMs": a, "endMs": b} for a, b in times]
    line = {"cueType": "dialogue", "startMs": 1000, "endMs": 2000, "text": "가 가 가"}
    got = to_body({"cues": [line | {"words": words}]})["cues"][0]["words"]
    fitted = [(w["startMs"], w["endMs"]) for w in got]
    assert fitted == [(1000, 1001), (1000, 1400), (1400, 2000)]
