"""말 속의 시리즈 이름과 회차로 영상을 찾아요. 뜻으로는 21회와 22회를 구별 못 해요."""

import difflib
import re

from src.db import connect

SINO = {c: n for n, c in enumerate("일이삼사오육칠팔구", 1)}
TENS = {"열": 10, "스물": 20, "스무": 20, "서른": 30, "마흔": 40, "쉰": 50}
ONES = {"첫": 1, "한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5}
ONES |= {"여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9}
DIGITS = "".join(SINO) + "십백"
NUMBER = (
    rf"(?<!\d)\d{{1,4}}|(?<![{DIGITS}])[{DIGITS}]+"
    rf"|(?:(?:{'|'.join(TENS)})\s?)?(?:{'|'.join(ONES)})|{'|'.join(TENS)}"
)
# '영화 한 편'은 세는 말이고, '한강'은 1강이 아니에요.
# '애들이 부르는'의 '이 부'처럼 뒤에 조사가 아닌 글자가 붙으면 회차가 아니에요.
EPISODE = re.compile(
    r"(?P<series>.*?\S)\s*(?!(?:한|두|세|네)\s?편|한강)"
    rf"(?P<number>{NUMBER})\s?(?:번째|[회화편부강])차?(?:[를을은는도만]|부터)?(?![가-힣])"
)


def to_int(word: str) -> int | None:
    """'21', '이십일', '스물한'을 모두 21로."""
    word = word.replace(" ", "")
    if word.isdigit():
        return int(word)
    if all(c in DIGITS for c in word):
        total = digit = 0
        for c in word:
            if c in SINO:
                digit = SINO[c]
            else:
                total += (digit or 1) * (10 if c == "십" else 100)
                digit = 0
        return total + digit
    ten = next((t for t in TENS if word.startswith(t)), "")
    return TENS.get(ten, 0) + ONES.get(word.removeprefix(ten), 0) or None


def flat(text: str) -> str:
    return "".join(text.lower().split())


def find_episode(words: str) -> list[tuple[str, float]] | None:
    """(video_id, 1.0) 목록. 회차를 말한 것이 아니거나 모르는 시리즈면 None."""
    said = EPISODE.search(words)
    if not said:
        return None
    with connect() as conn:
        rows = conn.execute(
            """SELECT video_id, series_title, episode FROM videos
               WHERE status = 'published' AND series_title IS NOT NULL"""
        ).fetchall()
    series = flat(said["series"])
    names = {flat(row["series_title"]) for row in rows}
    # 앞에 다른 말이 붙어도 찾아요. 잘못 들은 이름('저택에 비밀')은 비슷한 것을 찾아요.
    known = sorted((n for n in names if series.endswith(n)), key=len)[-1:]
    known = known or difflib.get_close_matches(series, names, 1, 0.7)
    if not known:
        return None
    number = to_int(said["number"])
    return [
        (row["video_id"], 1.0)
        for row in rows
        if flat(row["series_title"]) == known[0] and row["episode"] == number
    ]
