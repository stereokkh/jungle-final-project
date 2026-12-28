import numpy as np
import pytest

import screen_text as st

SUB = [500, 660, 780, 690]


def shots(*rows, step=0.5):
    return [(i * step, [{"text": t, "score": 0.9, "box": b} for t, b in row]) for i, row in enumerate(rows)]


def spans(result):
    return [(n["start"], n["end"], n["text"]) for n in result]


def test_joins_same_text_and_picks_most_common_reading():
    got = st.group(shots([("어쿠스틱으로만", SUB)], [("어루스틱으로만", SUB)], [("어쿠스틱으로만", SUB)]), 0.5, 1.5)
    assert spans(got) == [(0, 1.5, "어쿠스틱으로만")]


def test_short_miss_does_not_split_but_long_one_does():
    a = [("점심때", SUB)]
    assert len(st.group(shots(a, [], a), 0.5, 1.5)) == 1
    assert spans(st.group(shots(a, [], [], [], a), 0.5, 2.5)) == [(0, 0.5, "점심때"), (2, 2.5, "점심때")]


def test_next_subtitle_in_same_place_is_separate():
    got = st.group(shots([("야야 끊지마", [570, 660, 710, 690])], [("끊지 마", [600, 660, 680, 690])]), 0.5, 1)
    assert [n["text"] for n in got] == ["야야 끊지마", "끊지 마"]


def test_same_words_in_two_places_stay_apart():
    got = st.group(shots([("기억나냐", SUB), ("기억나냐", [900, 100, 1180, 130])]), 0.5, 0.5)
    assert len(got) == 2


def test_broken_logo_becomes_one_fixed_line_only_in_long_video():
    logo = [("K-시흥시", [1100, 50, 1220, 100])]
    rows = shots(*([logo, logo, logo, [], [], []] * 10))
    got = st.group(rows, 0.5, 30)
    assert [(n["text"], n["fixed"]) for n in got] == [("K-시흥시", True)]
    assert not any(n["fixed"] for n in st.group(rows[:6], 0.5, 3))


def test_drops_symbols_and_lone_latin_letter_but_keeps_korean():
    got = st.group(shots([("-", SUB), ("G", [0, 0, 20, 20]), ("어?", [0, 300, 30, 330])]), 0.5, 0.5)
    assert [n["text"] for n in got] == ["어?"]


def test_no_text():
    assert st.group(shots([], []), 0.5, 1) == []


def test_decode_collapses_repeats_and_blanks():
    ocr = pytest.importorskip("ocr")
    probs = np.eye(4, dtype=np.float32)[[1, 1, 0, 1, 2, 3]]
    assert ocr.decode(probs, ["", "\u110f", "가", " "]) == ("ㅋㅋ가", 1.0)
