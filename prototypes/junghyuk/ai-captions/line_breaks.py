"""대사 줄을 어디서 끊을지 정한다. 소리가 그친 때를 찾고, 말이 붙어 있는 곳은 피한다. 표준 도구만 쓴다(서버 램이 작다).

구글은 단어의 끝을 다음 단어가 나올 때까지 늘려 적는다. 그래서 적힌 시각만으로는 쉰 곳을 알 수 없고, 긴 문장을 글자 수로 자르면
"할 / 수 있다"처럼 끊긴다. 처음 보는 영상 세 편에서 자연스럽게 끊은 자리는 글자 수로 자를 때 35%, 이 방법은 75%였다(글만 보고 채점, 2026-12-24).
"""

import math
import re

RATE = 50  # 소리의 세기를 1초에 몇 번 재는지
QUIET_MS = 200  # 이보다 짧게 조용한 것은 쉰 것이 아니라 "ㅂ, ㄱ"처럼 입을 막는 소리다
AROUND, HEAD = 5 * RATE, 5  # 배경 소리를 보는 앞뒤 5초, 다음 단어의 시작에서 더 보는 0.1초
MOST, LONG, SHORT = 40, 6.0, 12  # 한 줄의 가장 많은 글자와 긴 시간(초), 이보다 짧은 줄은 되도록 만들지 않는다
WIDEST = 32  # 한 줄의 가장 큰 너비. 화면에서 16자씩 두 줄이다 (넷플릭스 한국어 자막 기준, 2026-12-26)
FULL = 0.6  # 이만큼(초) 쉬면 쉬는 점수가 가득 찬다
TRUST = 2  # 구글이 준 확률을 낱말 규칙보다 몇 배로 볼지. 영상 열 편에서 1, 2, 4 가운데 골랐다

# 아래 낱말 뒤에서는 끊지 않는다. 뒤의 말을 꾸미거나 가리킨다
TIED = set("그 이 저 한 두 세 네 몇 더 좀 안 못 잘 꼭 제 내 자기 아주 매우 너무 진짜 정말 약 총 각 첫 여러 모든 다른 무슨 이제 막 또 그냥 많이 일단 바로 딱 조금 훨씬 벌써 약간 계속 다시 이렇게 저렇게 그렇게 어떻게 "
           "이런 그런 저런 어떤 같은 뭐 어 아 당장 앞으로 어차피 매달 매일 얼마 현재 지금 최대한".split())  # fmt: skip
# 이렇게 시작하는 짧은 낱말 앞에서는 끊지 않는다. 앞말이 있어야 뜻이 통한다
LEAN = tuple("그런지 수 것 거 게 건 걸 데 때 줄 적 뿐 만큼 정도 중 동안 년 월 일 명 개 번 원 있 없 않 싶 봤 봐 볼 보이 줬 줘 주 버리 버렸 가지고 갖고 같 때문 하 했 할 되 됐 될 보시 보면 보니 보고 준 드리 드릴 말고 안에 만에 밖에 이상 이하 미만 남짓 척 듯 전에 후에 뒤에".split())
# 이름 뒤에 띄어 쓰는 "님, 씨"와 거기 붙는 조사. "씨앗, 씨름"은 걸리지 않게 조사만 적었다
TITLE = re.compile("(님|씨)(들)?(은|는|이|가|을|를|의|도|만|과|와|랑|이랑|하고|께|께서|께서는|에게|한테|한테는|에게는|보다|처럼|까지|부터|이나|이라고|라고|이라는|라는|이고|이라|입니다|이에요|예요|네)?")
CLAUSE = tuple("고 서 면 은데 는데 인데 던데 한데 만 며 니까 도록 다가 거나 든지 려고 는지 자마자 면은".split())  # 여기까지면 말이 한 번 끝난다
NOT_CLAUSE = ("에서", "로서", "부터서")
MODIFIER = tuple("있는 없는 하는 되는 주는 라는 다는 리는 려는 지는 나는 보는 오는 가는 쓰는 이는 같은 많은 좋은 싶은 작은 높은 깊은 받는 않는 맞는".split())
PARTICLE = ("는", "은", "에", "에서", "로", "도", "까지", "부터")

Word = tuple[str, float, float]  # 글, 시작 초, 소리가 그친 초


def _rank(values: list[float], part: float) -> float:
    return sorted(values)[round((len(values) - 1) * part)]


def find_stops(loud: list[float], words: list[dict]) -> list[dict]:
    """단어마다 소리가 그친 때(stopMs)를 더한다. loud는 1초에 RATE번 잰 세기다.

    그 단어의 가장 큰 소리와 앞뒤 배경의 한가운데보다 작은 곳을 조용하다고 본다. 배경음악이 있어도 기준이 따라 올라간다.
    """
    db = [10 * math.log10((a + b) / 2 + 1) for a, b in zip(loud, loud[1:])]
    db = [sum(db[max(0, i - 1) : i + 2]) / len(db[max(0, i - 1) : i + 2]) for i in range(len(db))]
    step, out = 1000 // RATE, []
    for w, after in zip(words, words[1:]):
        a, b = w["startMs"] // step, after["startMs"] // step + HEAD
        stop, near = w["endMs"], db[a:b]
        if len(near) >= 4:
            top = _rank(db[a : min(b, (w["startMs"] + 150 * len(w["text"]) + 100) // step)], 0.9)
            low = top - max(4, (top - _rank(db[max(0, a - AROUND) : b + AROUND], 0.1)) / 2)
            best = since = 0
            for i, x in enumerate([*near, math.inf]):
                if x >= low:
                    if (i - since) * step >= max(QUIET_MS, best + 1):
                        best, stop = (i - since) * step, (a + since) * step
                    since = i + 1
        out.append(w | {"stopMs": min(w["endMs"], max(w["startMs"], stop))})
    return out + [w | {"stopMs": w["endMs"]} for w in words[-1:]]


def letters(word: dict) -> list[int]:
    """글자마다 나오는 때(ms). 소리가 그친 때까지 똑같이 나눈다. 소리의 크기나 변화로 나눈 것보다 단어의 시작을 잘 맞혔다(가운데 오차 0.04초와 0.06초)."""
    text, start = word["text"], word["startMs"]
    long = min(word.get("stopMs", word["endMs"]) - start, 500 + 150 * len(text))  # 쉰 곳을 못 찾아 끝이 늘어나 있으면 말한 만큼만 쓴다
    return [start + long * i // len(text) for i in range(len(text))]


def timed(lines: list[tuple[int, int, str]], words: list[dict]) -> list[list[dict]]:
    """줄마다 화면의 단어와 그 시각. 화면이 이것으로 한 글자씩 보여 준다. 띄어쓰기는 구글의 단어와 달라서 글자를 차례로 맞춘다."""
    every = []
    for w in words:
        at = letters(w)
        long = (at[-1] - at[0]) // (len(at) - 1) if len(at) > 1 else 200
        every += zip(w["text"], at, [*at[1:], at[-1] + long])
    left, out = iter([x for x in every if not x[0].isspace()]), []
    for start, end, text in lines:
        row = []
        for token in text.split():
            got = [next(left, None) for _ in token]
            if None in got or "".join(g[0] for g in got) != token:
                raise ValueError(f"글자가 단어와 맞지 않음: {token}")
            a = min(max(got[0][1], start), end - 1)
            row.append({"text": token, "startMs": a, "endMs": max(a + 1, min(got[-1][2], end))})
        out.append(row)
    return out


def fit(before: str, after: str) -> float:
    """두 낱말 사이에서 줄을 바꾸기 좋은 정도. 1은 말이 한 번 끝난 곳, 0은 보통, -1은 붙어야 하는 곳"""
    bare, final, after = before.strip().rstrip(".,!?~…"), after.strip()[-1:] in tuple(".?!"), after.strip().rstrip(".,!?~…")
    last = bare[-1:]
    tail = (ord(last) - ord("가")) % 28 if "가" <= last <= "힣" else 0

    def ends(word: str, whole: str) -> bool:
        return whole.strip()[-1:] in tuple(".?!,") or (len(word) > 1 and word.endswith(CLAUSE) and not word.endswith(NOT_CLAUSE))

    if after.startswith(LEAN) and len(after) <= 5 or TITLE.fullmatch(after):
        return -1
    if last in tuple("0123456789만억조천백") and any(c.isdigit() for c in bare):
        return 1 if before.strip().endswith(",") else -1
    if ends(bare, before):
        return 1
    if bare in TIED or last in tuple("의히게를을") or bare.endswith(MODIFIER) or (tail in (4, 8) and last not in tuple("은는")) or ends(after, after):  # 받침 ㄴ, ㄹ은 "예쁜, 갈"처럼 뒤를 꾸민다
        return -1
    if final:  # 문장의 마지막 낱말만 다음 줄에 남기지 않는다: "항아리가 / 유리잖아요."
        return -1
    return 0.3 if bare.endswith(PARTICLE) else 0


def wide(text: str) -> float:
    """화면에서 차지하는 너비. 한글은 1, 빈칸과 로마자, 숫자, 부호는 0.5다. 넷플릭스 한국어 자막 기준의 세는 법이다."""
    return sum(1 if "가" <= ch <= "힣" else 0.5 for ch in text)


def place(words: list[Word], odds: list[float | None] | None = None) -> list[int]:
    """긴 문장을 끊을 자리(낱말 번호)들. 한 줄에 들어가면 끊지 않는다. 가능한 모든 나눔 가운데 벌점이 가장 적은 것을 고른다.

    odds는 낱말마다 그 앞에서 끊어도 자연스러울 확률이다(line_odds.py). 없는 자리는 낱말 규칙(fit)으로 정한다.
    """

    def size(i: int, j: int) -> int:
        return len("".join(w[0] for w in words[i:j]).strip())

    def fits(i: int, j: int) -> bool:
        text, start, stop = words[j - 1]
        text_all = "".join(w[0] for w in words[i:j]).strip()
        return len(text_all) <= MOST and wide(text_all) <= WIDEST and min(stop, start + 0.5 + 0.15 * len(text.strip())) - words[i][1] <= LONG

    n = len(words)
    if n < 2 or fits(0, n):
        return []
    best: list[tuple[float, list[int]]] = [(0, [])]  # best[j]는 앞의 낱말 j개를 나눈 가장 좋은 방법
    for j in range(1, n + 1):
        ways = []
        for i in range(j - 1, -1, -1):
            if j - i > 1 and not fits(i, j):
                break
            cost, cuts = best[i]
            cost += max(0, SHORT - size(i, j)) / SHORT
            if i:
                good = fit(words[i - 1][0], words[i][0])
                tied = good == -1
                if odds and odds[i] is not None:
                    good = TRUST * (odds[i] * 2 - 1)  # 확률 0.5는 0점, 1은 +2점, 0은 -2점
                rest = max(0, words[i][1] - words[i - 1][2])
                cost += 1 - min(rest, FULL) / FULL - good / 2 + (10 if tied else 0)  # 붙는 말은 길이를 지킬 수 없을 때만 끊는다
                cuts = [*cuts, i]
            ways.append((cost, cuts))
        best.append(min(ways, key=lambda way: way[0]))
    return best[n][1]
