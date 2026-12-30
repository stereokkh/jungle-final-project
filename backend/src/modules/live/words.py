"""채팅 금칙어."""

import re
import unicodedata

BLOCKED = """시발 씨발 시팔 씨팔 ㅅㅂ ㅆㅂ 병신 ㅂㅅ 지랄 ㅈㄹ 개새끼 좆 씹새끼 썅년
썅놈 느금마 니애미 귀머거리 fuck shit bitch""".split()
# 금칙어가 들어 있지만 써도 되는 말. "양념을 다시발라 주세요"처럼 붙여 쓰기도 해요.
ALLOWED = """시발점 시발역 시발표 다시발 또시발 즉시발 동시발 일시발 임시발 표시발
도시발 혹시발 역시발""".split()


def plain(text: str) -> str:
    """시.발, 시1발, 전각 글자처럼 모양만 바꾼 것을 되돌려요.

    띄어쓰기는 남겨요. 지우면 "다시 발라"도 걸려요.
    """
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[^\w\s]|[\d_]", "", text)


def one_of(words: list[str]) -> re.Pattern:
    return re.compile("|".join(map(plain, words)))


BLOCKED_RE, ALLOWED_RE = one_of(BLOCKED), one_of(ALLOWED)


def has_blocked_word(text: str) -> bool:
    return bool(BLOCKED_RE.search(ALLOWED_RE.sub(" ", plain(text))))
