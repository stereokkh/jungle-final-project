"""한 줄에 다 못 넣는 대사를 어디서 끊으면 좋을지 구글에 묻는다. 소리는 보내지 않고 글만 보낸다. vod_captions.py가 부른다.

낱말의 끝 글자만 보는 규칙(line_breaks.py의 fit)은 "바다의 노래 / 쿠키는"처럼 이어진 이름을 자른다. 그래서 끊을 수 있는 자리마다
"여기서 나눠도 자연스러운가"를 묻고, 받은 확률을 그 자리 바로 뒤 단어의 split에 적는다. 줄은 transcribe.py의 to_lines가 나눈다.
처음 보는 영상 세 편에서 긴 문장을 자연스럽게 끊은 자리는 낱말 규칙 76%, 이 방법 88%였다(글만 보고 채점, 2026-12-24).

quick_sfx.py와 같은 모델이라 1분 한도를 나눠 쓴다. 라이브용으로 둔 빠른 방식(demo_captions.py)에서는 부르지 않는다.
"""

import time

import line_breaks as B
import quick_sfx as Q
import transcribe as W

ASKS = 100  # 요청 하나에 묻는 자리 수. 토큰 약 5,500개. 작게 나눠야 남은 1분 한도를 끝까지 쓴다
EACH = 58  # 자리 하나에 쓰는 토큰의 어림값(재 보니 52~56). 1분 한도를 넘지 않게 보내기 전에 센다
LEAD = (
    "Korean speech transcripts. Each sentence is too long for one subtitle line and must be split between words. [n] marks the gap after a word. "
    "A good split keeps phrases together: never separate a modifier from what it modifies, a noun from its particle or counter, a compound noun, a name and title, or a verb and its auxiliary.\n\n"
)


def gaps(said: list[str]) -> list[int]:
    """물을 자리. i는 i번째 낱말 뒤다. 붙는 말(fit이 -1)은 확률이 높아도 끊지 않으므로 묻지 않는다."""
    return [i for i in range(1, len(said)) if B.fit(said[i - 1], said[i]) != -1]


def build(group: list[list[str]]) -> dict:
    """문장 여러 개를 묻는 요청 하나. s0g1은 첫 문장의 첫 낱말 뒤에서 나눠도 되는지다."""
    text = "\n".join(f"S{n}: " + " ".join(f"{t} [{i}]" for i, t in enumerate(said, 1)) for n, said in enumerate(group))
    asks = {f"s{n}g{i}": {"type": "noul", "instructions": f"S{n}: is [{i}] a natural place to split?"} for n, said in enumerate(group) for i in gaps(said)}
    return {"model": Q.SHARP, "input": [{"type": "text", "text": LEAD + text}], "questions": asks}


def pack(sentences: list[list]) -> list[tuple[int, list[list]]]:
    """(물을 자리 수, 문장들). 요청 하나가 ASKS자리를 넘지 않게 묶는다. 한 문장은 나누지 않는다."""
    out: list[tuple[int, list[list]]] = []
    for s in sentences:
        if size := len(gaps([text for text, _ in s])):
            if out and out[-1][0] + size <= ASKS:
                out[-1] = (out[-1][0] + size, [*out[-1][1], s])
            else:
                out.append((size, [s]))
    return out


def add(words: list[dict], key: str, spent: int = 0) -> tuple[list[dict], list[str]]:
    """(split을 적은 단어들, 실패한 까닭들). 답을 못 받은 문장에는 split이 없어서 낱말 규칙으로 나뉜다.

    spent는 같은 1분에 이 모델에 이미 보낸 토큰이다. 자막이 늦어지지 않게, 남은 한도에 드는 만큼만 묻고 기다리지 않는다.
    """
    odds, bad, now, left = {}, [], [], Q.BUDGET - spent
    for size, group in pack(W.long_sentences(words)):
        if size * EACH <= left:
            left -= size * EACH
            now.append(group)
        else:
            bad.append(f"1분 한도가 모자라 문장 {len(group)}개는 낱말 규칙으로 나눔")
    if now:
        Q.note(Q.SHARP, len(now))
    until = time.perf_counter() + Q.TOTAL
    for group, got in zip(now, Q.G.together(lambda g: Q.send(build([[text for text, _ in s] for s in g]), key, until), now)):
        if "error" in got:
            bad.append(got["error"])
            continue
        for name, a in got["reply"]["answers"].items():
            n, i = map(int, name[1:].split("g"))
            odds[group[n][i][1]] = a["noul"]
    return [w | {"split": odds[i]} if i in odds else w for i, w in enumerate(words)], bad
