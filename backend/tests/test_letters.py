import pytest

from src.modules.search.letters import Letters, edits


def test_edits_counts_letters_to_change():
    assert [edits("ㄱㅣㅁ", b) for b in ("ㄱㅣㅁ", "ㅈㅣㅁ", "ㄱㅣ", "ㅁ", "")] == [
        0,
        1,
        1,
        2,
        3,
    ]


def test_similar_letters_score_by_field():
    video = {
        "title": "김장 김치",
        "name": "집밥",
        "tags": ["배추"],
        "description": None,
    }
    letters = Letters([video, video | {"title": "여행", "tags": []}])
    title, tag, none = (letters.scores(q)[0] for q in ("짐장", "배츄", "축구"))
    assert title == pytest.approx(5 / 6) and 0.45 < tag < 0.7 and none == 0
    assert letters.scores("짐장")[1] == 0
    assert len(Letters([]).scores("김장")) == 0  # 공개된 영상이 없을 때
