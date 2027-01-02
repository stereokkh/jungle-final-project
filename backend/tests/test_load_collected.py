import pytest

from src.modules.videos.load_collected import to_row

ITEM = {
    "source_id": "abcdefghijk",
    "url": "https://www.youtube.com/watch?v=abcdefghijk",
    "genre": "cooking",
    "collected_at": "2026-12-21T14:54:58+00:00",
    "youtube": {
        "title": "김밥 만들기",
        "description": None,
        "channel": "집밥",
        "channel_id": "UC1",
        "tags": None,
        "duration": 200.5,
        "license": "Creative Commons Attribution license (reuse allowed)",
    },
}


def test_to_row():
    channel, video = to_row(ITEM)
    assert channel == {"source_id": "UC1", "handle": None, "name": "집밥"}
    assert (video["category"], video["duration_ms"], video["license"]) == (
        "요리",
        200500,
        "CC BY",
    )
    assert (video["description"], video["tags"], video["flags"]) == ("", [], [])
    assert (
        video["credit"]
        == "김밥 만들기 / 집밥 / CC BY / https://www.youtube.com/watch?v=abcdefghijk"
    )


def test_narration_folder():
    _, video = to_row(ITEM | {"genre": "나레이션"})
    assert (video["category"], video["raw_key"]) == (
        "나레이션",
        "raw/youtube/narration/abcdefghijk.mp4",
    )


def test_vtuber():
    _, video = to_row(ITEM | {"genre": "vtuber"})
    assert (video["category"], video["raw_key"]) == (
        "버튜버",
        "raw/youtube/vtuber/abcdefghijk.mp4",
    )


def test_unknown_license_stops():
    with pytest.raises(KeyError):
        to_row(
            ITEM
            | {"youtube": ITEM["youtube"] | {"license": "Standard YouTube License"}}
        )
