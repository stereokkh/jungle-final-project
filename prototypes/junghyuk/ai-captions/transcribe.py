"""영상의 대사를 받아써 자막을 만든다. 단어마다 시작과 끝, 말한 사람이 붙는다.
CAPTION_AI가 bedrock이면 Amazon Transcribe에 통째로 보낸다(bedrock.py). 아니면 Gemini Transcribe 1에 보내는데, 빨리 받으려고 소리를 최대 6개로 나눠 같이 보내고 답을 합친다.

python transcribe.py <영상 또는 영상이름.pcm>

서버 램이 작아서 numpy와 모델을 부르지 않는다. 키, 보내도 되는 영상, 답 저장, 다시 보내기는 gemini.py에 있다.
"""

import json
import math
import re
import sys
import time
from collections.abc import Callable, Iterable
from difflib import SequenceMatcher
from itertools import groupby, pairwise
from pathlib import Path

import bedrock as A
import gemini as G
import line_breaks as B

MODEL = "gemini-transcribe-1"  # 무료 등급이 있는 받아쓰기 모델 (요금 페이지 2026-12-22)

PARTS, PART_SEC, NEAR_SEC = 6, 30, 8  # 몇 개로 나눌지, 한 조각의 최소 길이, 나눌 자리에서 앞뒤로 조용한 곳을 찾는 폭
MOST_SEC = 420  # 한 조각의 가장 긴 길이. 42분이 넘는 영상은 PARTS보다 잘게 나눈다. 소리를 요청에 바로 넣으면 20MB(약 7분 40초)까지다
AT_ONCE = 20  # 한 번에 보내는 조각 수. 무료 한도는 1분에 30번이다. 더 많으면 1분씩 쉬며 나눠 보낸다

# 줄 나누기 기준과 split_lines, to_srt는 영상-자막뽑기/extract.py와 같다. 거기서 부르면 numpy까지 따라와서 옮겨 적었다.
# 둘이 달라지면 test_transcribe.py가 알려 준다.
MAX_CHARS, MAX_SEC, GAP_SEC = 40, 6.0, 0.8
REST_SEC = 1.0  # split_stops는 이만큼 쉬면 끊는다. 0.8초보다 어색한 끊김이 적었다(37곳 → 29곳, 2026-12-24)
END_MS, CHAR_MS = 500, 150  # 줄 끝은 마지막 단어의 시작 + 0.5초 + 글자마다 0.15초를 넘지 않는다
LEAST_MS = 1000  # 이보다 짧은 줄은 다음 줄이 나오기 전까지 늘린다. 짧으면 읽을 수 없다
SIR = re.compile("님(들)?(은|이|을|의|도|만|과|하고|께|께서|께서는|에게|한테|한테는|에게는|보다|처럼|까지|부터|이나|이라고|이라는|이랑|이고|이라|입니다|이에요|이요|이네)?요?")  # 띄어 온 "님"과 거기 붙는 조사
# 뒤에 오는 "야", "아"가 부르는 말이 아니라 따로 하는 말일 때가 많은 낱말. "근데 야, 이거"를 "근데야"로 붙이지 않는다
ALONE = {"근데", "그런데", "그래서", "그러니까", "그리고", "그럼", "지금", "그냥", "좀", "어", "아", "야", "자", "네", "예"}
LETTER_MS = 35  # 떨어져 있는 말 덩어리가 한 글자에 이보다 빠르면 사람의 말이 아니다. 개 짖는 소리에 구글이 적은 "개 짖는 소리"는 24ms, 진짜 말 896덩어리는 모두 54ms가 넘었다 (2026-12-25)
GHOST_MS = 100  # 말이 없는 소리에 구글이 지어낸 말은 40~80ms였다 (2026-12-23, 만든 소리 12개)


def build(sound: G.Clip) -> dict:
    return {
        "model": MODEL, "store": False, "input": [{"type": "audio", "data": sound, "mime_type": "audio/wav"}],
        "generation_config": {"transcription_config": {
            "language_codes": ["ko-KR"], "mode": {"type": "verbatim", "diarization_mode": "speaker", "timestamp_granularities": ["word"]},
        }},
    }  # fmt: skip


def cut(sound: Path, parts: int = PARTS) -> list[tuple[int, int]]:
    """조각마다 (시작, 끝) ms. 똑같은 길이로 나눈 자리 가까이에서 0.5초가 가장 조용한 곳을 고른다."""
    loud = G.loudness(sound)
    n = max(1, min(parts, len(loud) // (PART_SEC * 20)), math.ceil(len(loud) / (MOST_SEC * 20)))
    middle = (i * len(loud) // n for i in range(1, n))
    at = [min(range(m - NEAR_SEC * 20, m + NEAR_SEC * 20), key=lambda b: sum(loud[b - 5 : b + 5])) * 50 for m in middle]
    return list(zip([0, *at], [*at, sound.stat().st_size // 2 * 1000 // G.SR]))


def _ms(offset) -> int:
    return round(float(str(offset).rstrip("s")) * 1000)


STRAY = re.compile("(?<=[가-힣])[a-z](?=[가-힣])|[ㅏ-ㅣ](?=[가-힣])")  # 한글 낱말 가운데에 낀 로마자 한 글자. "친구들a아."를 "친구들아."로 적는다. 135,912낱말에서 두 낱말이 이랬다. "ㅓ어"처럼 글자 앞에 낀 홀소리도 뺀다 (2026-12-31)


def read_words(reply: dict) -> list[dict]:
    try:
        assert reply["status"] == "completed"
        if "steps" not in reply:  # 말이 없는 소리에는 이렇게 답한다
            return []
        notes = [a for s in reply["steps"] for c in s.get("content") or [] for a in c.get("annotations") or [] if a.get("type") == "word_info"]
        words = [{"text": STRAY.sub("", a["text"].strip()), "startMs": _ms(a["start_offset"]), "endMs": _ms(a["end_offset"]), "speaker": a.get("speaker")} for a in notes]
        assert words and all(w["text"] and w["startMs"] <= w["endMs"] for w in words)
        return words
    except (AttributeError, KeyError, TypeError, ValueError, AssertionError):
        raise G.GeminiError(f"답을 읽을 수 없음 (상태 {reply.get('status') if isinstance(reply, dict) else '?'})") from None


def is_ghost(words: list[dict], i: int) -> bool:
    """지어낸 말로 볼지. 앞뒤 GAP_SEC초 안에 다른 말이 없는 덩어리가 아주 짧거나, 말할 수 없이 빠를 때만 그렇다. 진짜 "어", "응?"도 짧아서 길이만 보면 안 된다."""
    a, b, gap = i, i, GAP_SEC * 1000
    while a and words[a]["startMs"] - words[a - 1]["endMs"] < gap:
        a -= 1
        if words[i]["endMs"] - words[a]["startMs"] > 2000:
            return False
    while b + 1 < len(words) and words[b + 1]["startMs"] - words[b]["endMs"] < gap:
        b += 1
        if words[b]["endMs"] - words[a]["startMs"] > 2000:  # 끝까지 훑지 않는다. 지어낸 말은 이렇게 길지 않다
            return False
    long = words[b]["endMs"] - words[a]["startMs"]
    if a == b:
        return long <= GHOST_MS
    return long < LETTER_MS * sum(c.isalnum() for w in words[a : b + 1] for c in w["text"])


def smooth(words: list[dict]) -> list[dict]:
    """한 사람이 이어 말하는 도중에 낀 "어", "음"을 뺀다. 대답이나 놀람일 수 있는 것은 남긴다: 혼자 나온 "어", "어?"나 "어."처럼 끝난 말, 묻는 말 바로 뒤, 그 사람이 앞뒤로 쉰 말.

    예: ["오늘", "어", "이겨서"] → ["오늘", "이겨서"]. 인터뷰 한 편은 화면 자막과 맞는 글자가 84.4%에서 89.6%로 올랐고, 대본이 있는 말은 거의 그대로다 (2026-12-30)
    """

    def between(i: int) -> bool:
        a, w, b = words[i - 1 : i + 2]
        return a.get("speaker") == w.get("speaker") == b.get("speaker") and not a["text"].endswith("?") and w["startMs"] - a["startMs"] < 3000 and b["startMs"] - w["startMs"] < 1500

    return [w for i, w in enumerate(words) if not (0 < i < len(words) - 1 and w["text"].rstrip(",…") in ("어", "음") and between(i))]


# 한국어 말 사이에 튀어나온 외국어 낱말("어서 ocean"). 구글이 한국어로 받아쓰라고 해도 가끔 이렇게 적는다. 30편 10,790낱말에 9개였다 (2026-12-30)
ODD = re.compile("[a-zß-ɏ]{2}|[Ͱ-\u10ff\u3040-\u30ff\u3400-\u9fffḀ-ỿ]")  # 소문자 로마자 두 글자나 한자, 가나 같은 다른 글자. LED 같은 줄임말은 그대로 둔다
AROUND = (4000, 7000)  # 다시 물을 때 앞뒤로 들려주는 길이(ms). 짧은 것부터 묻고, 안 되면 길게 한 번 더 묻는다
MOST = 8  # 한 영상에서 다시 묻는 가장 많은 횟수. 1분 한도 30번 가운데 조각이 쓰고 남는 만큼이다


def odd(text: str) -> bool:
    return bool(ODD.search(text)) and not text[0].isdigit()  # 2kg, 600ml은 단위다


def strays(words: list[dict]) -> list[tuple[int, int]]:
    """한국어 말 사이에 낀 외국어 낱말들의 [첫 번호, 끝 다음 번호). 앞뒤 네 낱말의 60%가 한글이 아니거나 네 낱말 이상 이어지면 외국어로 한 말이라 뺀다."""
    out, i = [], 0
    while i < len(words):
        j = i
        while j < len(words) and odd(words[j]["text"]):
            j += 1
        near = [w["text"] for w in words[max(0, i - 4) : i] + words[j : j + 4]]
        if i < j <= i + 3 and near and sum(bool(re.search("[가-힣]", t)) and not odd(t) for t in near) >= 0.6 * len(near):
            out.append((i, j))
        i = max(j, i + 1)
    return out


def swap(old: list[str], fresh: list[str], i: int, j: int) -> tuple[int, int, list[str]] | None:
    """old의 외국어 낱말 [i, j)를 다시 받아쓴 fresh의 어느 말로 바꿀지: (첫 번호, 끝 다음 번호, 새 낱말들). 앞뒤 말이 맞지 않거나 새 말도 한글이 아니면 None.

    예: ["박수", "also", "한", "입."], ["박수내도", "한", "입."] → (0, 2, ["박수내도"])
    """
    bare = lambda row: [re.sub(r"\W", "", t) for t in row]  # noqa: E731
    for tag, a, b, c, d in SequenceMatcher(None, bare(old), bare(fresh), autojunk=False).get_opcodes():
        if tag == "replace" and a <= i and j <= b:
            new = fresh[c:d]
            if len(new) == b - a:  # 낱말 수가 같으면 외국어 자리만 바꾼다. 멀쩡한 옆말까지 바꾸면 "구불구불"이 "구부지"가 된다
                a, b, new = i, j, new[i - a : j - a]
            fits = b - a <= j - i + 2 and len(new) <= b - a + 1 and (a or b < len(old))
            return (a, b, new) if fits and all(re.search("[가-힣]", t) and not odd(t) and not re.search("[a-z]", t) for t in new) else None
    return None


def mend(words: list[dict], hear: Callable[[int, int], list[dict]]) -> tuple[list[dict], list[tuple[str, str]]]:
    """외국어 낱말이 낀 자리만 짧게 다시 받아써서 한국어로 돌아오면 바꾼다: (새 단어들, [(전, 후), ...]). hear는 시작과 끝(ms)을 받아 단어들을 준다.

    다시 물어도 같은 외국어면 정말 그렇게 말한 것이다. 그런 낱말과 못 바꾼 낱말은 dialogue.py가 한국어로 옮긴다.
    """
    left, asked, found = strays(words), 0, []
    for around in AROUND:
        now, left = left[: MOST - asked], []
        asked += len(now)

        def one(span: tuple[int, int], around: int = around) -> tuple | None:
            i, j = span
            a, b = max(0, words[i]["startMs"] - around), words[j - 1]["startMs"] + 500 + around
            try:
                fresh = [w["text"] for w in hear(a, b)]
            except G.GeminiError:
                return None
            first = next(k for k, w in enumerate(words) if w["startMs"] >= a)
            last = next((k for k, w in enumerate(words) if w["startMs"] >= b), len(words))
            got = swap([w["text"] for w in words[first:last]], fresh, i - first, j - first)
            return (got[0] + first, got[1] + first, got[2]) if got else ("same",) if words[i]["text"] in fresh else None

        for span, got in zip(now, G.together(one, now) if now else []):
            if got is None:
                left.append(span)
            elif len(got) == 3:
                found.append(got)
    out, done, at = [], [], 0
    for a, b, new in sorted(found):
        if a < at:  # 앞에서 바꾼 자리와 겹친다
            continue
        start, end = words[a]["startMs"], max(words[a]["startMs"] + len(new), min(words[b - 1]["endMs"], words[b - 1]["startMs"] + 1000))
        size, seen = sum(map(len, new)), 0
        out += words[at:a]
        for t in new:  # 새 말의 시각은 원래 낱말들이 나던 동안에 글자 수대로 편다
            out.append(words[a] | {"text": t, "startMs": start + (end - start) * seen // size, "endMs": start + (end - start) * (seen + len(t)) // size})
            seen += len(t)
        done.append((" ".join(w["text"] for w in words[a:b]), " ".join(new)))
        at = b
    return out + words[at:], done


def split_lines(words: list[tuple[str, float, float]]) -> list[tuple[int, int, str]]:
    """단어 (글, 시작 초, 끝 초) 목록 → 자막 줄 (시작 ms, 끝 ms, 글). 문장마다 끊고, 긴 문장은 비슷한 길이로 나눈다."""
    sentences: list[list] = [[]]
    for w in words:
        last = sentences[-1]
        if last and (last[-1][0].rstrip().endswith((".", "?", "!")) or w[1] - last[-1][2] >= GAP_SEC):
            sentences.append([])
        sentences[-1].append(w)
    lines = []
    for sentence in filter(None, sentences):
        size = sum(len(w[0]) for w in sentence)
        count = max(1, math.ceil(size / MAX_CHARS), math.ceil((sentence[-1][2] - sentence[0][1]) / MAX_SEC))
        groups: list[list] = [[] for _ in range(count)]
        seen = 0
        for w in sentence:
            groups[min(count - 1, int((seen + len(w[0]) / 2) * count / size))].append(w)
            seen += len(w[0])
        for g in filter(None, groups):
            text, start, end = "".join(w[0] for w in g).strip(), round(g[0][1] * 1000), round(g[-1][2] * 1000)
            if text and end > start:
                lines.append((start, end, text))
    for i in range(len(lines) - 1):
        start, end, text = lines[i]
        lines[i] = (start, max(start + 1, min(end, lines[i + 1][0])), text)
    return lines


def to_srt(lines: list[tuple[int, int, str]]) -> str:
    def stamp(ms: int) -> str:
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"

    return "\n".join(f"{i}\n{stamp(s)} --> {stamp(e)}\n{t}\n" for i, (s, e, t) in enumerate(lines, 1))


def calls(before: str, word: str) -> bool:
    """word가 앞말에 붙여 쓰는 "님"이나 "야", "아"인지. "님"은 사용자가 붙이기로 정했다(하늘 님 → 하늘님, 2026-12-25). 구글은 "민아야"를 "민아"와 "야"로 나눠 보낸다. 앞말에 받침이 있으면 "아"(길동아), 없으면 "야"다."""
    bare, last = word.rstrip(".,!?~…"), before.strip()[-1:]
    if "가" <= last <= "힣" and SIR.fullmatch(bare):
        return True
    return bare in ("야", "아") and "가" <= last <= "힣" and before.strip() not in ALONE and ((ord(last) - ord("가")) % 28 > 0) == (bare == "아")


def join(turn: Iterable[dict]) -> list[tuple[str, float, float]]:
    """한 사람이 이어 한 단어들을 split_lines에 넣을 모양으로 바꾼다. 단어 앞마다 빈칸을 넣되, 앞말에 붙는 "야", "아"는 앞 단어와 합친다."""
    out: list[tuple[str, float, float]] = []
    for w in turn:
        if out and calls(out[-1][0], w["text"]):
            out[-1] = (out[-1][0] + w["text"], out[-1][1], w["endMs"] / 1000)
        else:
            out.append((" " + w["text"], w["startMs"] / 1000, w["endMs"] / 1000))
    return out


def sentences(turn: list[dict]) -> tuple[list, list, list[int]]:
    """한 사람이 이어 한 말을 문장으로 나눈다: (적힌 시각의 낱말, 소리가 그친 때의 낱말, 문장이 시작하는 번호들과 맨 끝).

    문장마다, 그리고 REST_SEC 넘게 쉰 곳에서 끊는다. 다만 붙는 말 사이에서는 쉬어도 잇는다.
    """
    said, real = join(turn), join(w | {"endMs": w["stopMs"]} for w in turn)
    at = [0]
    for b in range(1, len(said)):
        done = said[b - 1][0].rstrip().endswith((".", "?", "!")) or said[b][1] - said[b - 1][2] >= REST_SEC
        if done or (real[b][1] - real[b - 1][2] >= REST_SEC and B.fit(said[b - 1][0], said[b][0]) != -1):
            at.append(b)
    return said, real, [*at, len(said)]


def firsts(turn: list[dict]) -> list[int]:
    """join이 만든 낱말마다 첫 단어가 turn의 몇 번째인지. "민아"와 "야"는 한 낱말이라 "야"의 번호는 없다."""
    out, last = [], ""
    for i, w in enumerate(turn):
        if last and calls(last, w["text"]):
            last += w["text"]
        else:
            out.append(i)
            last = w["text"]
    return out


def split_stops(turn: list[dict]) -> list[tuple[int, int, str]]:
    """split_lines와 같은 일을 소리가 그친 때로 한다. 긴 문장은 단어의 split(line_odds.py가 적은 확률)이 있으면 그것으로 나눈다."""
    said, real, at = sentences(turn)  # 끊을 곳은 real로 고르고, 줄의 끝은 지금처럼 said로 정한다
    odds = [turn[i].get("split") for i in firsts(turn)]
    lines = []
    for a, b in pairwise(at):
        for i, j in pairwise([a, *(a + k for k in B.place(real[a:b], odds[a:b])), b]):
            lines.append((round(said[i][1] * 1000), round(said[j - 1][2] * 1000), "".join(w[0] for w in said[i:j]).strip()))
    ends = [start for start, *_ in lines[1:]] + [math.inf]
    return [(start, max(start + 1, min(end, after)), text) for (start, end, text), after in zip(lines, ends)]


def long_sentences(words: list[dict]) -> list[list[tuple[str, int]]]:
    """한 줄에 다 들어가지 않는 문장마다 (낱말, 그 첫 단어가 words의 몇 번째인지). 끊을 자리를 물을 문장이다."""
    out, begin = [], 0
    for _, turn in groupby(words, key=lambda w: w["speaker"]):
        turn = list(turn)
        _, real, at = sentences(turn)
        where = [begin + i for i in firsts(turn)]
        out += [[(real[i][0].strip(), where[i]) for i in range(a, b)] for a, b in pairwise(at) if B.place(real[a:b])]
        begin += len(turn)
    return out


def to_lines(words: list[dict]) -> list[tuple[int, int, str]]:
    """말하는 사람이 바뀌면 줄도 바꾼다.

    구글은 단어의 끝을 다음 단어가 나올 때까지 늘려 적는다. "그런가?" 한마디가 18.2초로 온 적이 있어서 줄 끝을 다시 정한다.
    """
    lines, out = [], []
    for _, turn in groupby(words, key=lambda w: w["speaker"]):
        turn = list(turn)
        lines += split_stops(turn) if "stopMs" in turn[0] else split_lines(join(turn))  # 전에 저장한 대사에는 stopMs가 없다
    for (start, end, text), after in zip(lines, [*(s for s, _, _ in lines[1:]), math.inf]):
        last = max((w for w in words if start <= w["startMs"] < end), key=lambda w: w["startMs"])
        end = min(end, last["startMs"] + END_MS + CHAR_MS * len(last["text"]))
        out.append((start, max(end, min(start + LEAST_MS, after)), text))
    return out


def turns(words: list[dict], lines: list[tuple[int, int, str]]) -> list[bool]:
    """줄마다 앞줄과 다른 사람이 말하는지. 소리를 듣지 못하면 목소리로 가릴 수 없어서 화면이 줄 앞에 "- "를 붙인다.

    말한 사람 번호는 조각마다 새로 매겨진다("2-spk:0"). 조각이 바뀌는 자리와 번호가 없는 말은 알 수 없어서 표시하지 않는다.
    """
    who = {}
    for w in words:
        who.setdefault(w["startMs"], str(w.get("speaker")))
    said = [who.get(start, "None").split("-", 1) for start, *_ in lines]
    return [False, *(a[0] == b[0] and a[1:] != b[1:] and "None" not in (a[-1], b[-1]) for a, b in pairwise(said))][: len(lines)]


def gather(parts: list[tuple[int, int]], answers: list[dict]) -> list[dict]:
    """조각마다 받은 단어를 영상의 시각으로 잇는다."""
    words = []
    for n, ((start, _), answer) in enumerate(zip(parts, answers), 1):
        for w in read_words(answer["reply"]):  # 말한 사람 번호는 조각마다 새로 매겨져서 조각 번호를 앞에 붙인다
            words.append(w | {"startMs": w["startMs"] + start, "endMs": w["endMs"] + start, "speaker": f"{n}-{w['speaker']}"})
    return words


SOON = None  # caption_job.py가 바꾼다. AWS의 빠른 답이 먼저 왔을 때 그 단어들로 할 일


def main(video: Path) -> None:
    if video.stem not in G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    key = G.read_key()
    begin = time.perf_counter()
    with G.sound_file(video) as sound:
        mended: list = []

        def one(part: tuple[int, int]) -> dict:
            try:
                return G.ask(build(G.Clip(sound, *(ms * G.SR // 1000 for ms in part))), key, read_words, limit=30 + (part[1] - part[0]) // 10_000, again=1)
            except G.GeminiError as e:
                return {"error": str(e)}

        parts, answers = [] if A.ON else cut(sound), []
        for i in range(0, len(parts), AT_ONCE):
            if i:
                time.sleep(61)
            answers += G.together(one, parts[i : i + AT_ONCE])
        loud = G.loudness(sound, B.RATE)  # 소리 파일은 이 안에서만 있다
        bad = [a["error"] for a in answers if "error" in a]
        early = SOON and (lambda words, give=SOON: give(B.find_stops(loud, [w for i, w in enumerate(words) if not is_ghost(words, i)])))  # 아래와 같은 손질
        words = A.words(sound, early) if A.ON else [] if bad else gather(parts, answers)
        ghosts = [w for i, w in enumerate(words) if is_ghost(words, i)]
        words = [w for w in words if w not in ghosts]
        if not A.ON:
            words, mended = mend(words, lambda a, b: read_words(G.ask(build(G.Clip(sound, a * G.SR // 1000, min(b * G.SR // 1000, sound.stat().st_size // 2))), key, read_words)["reply"]))
    if bad:  # 대사가 군데군데 빠진 자막은 만들지 않는다
        raise G.stop_for(f"조각 {len(parts)}개 중 {len(bad)}개 실패, 자막을 만들지 않음. 다시 실행하면 실패한 조각만 다시 보냄 - {bad[0]}", bad)
    words = B.find_stops(loud, words)
    out = G.DATA / f"{video.stem}.transcribe.srt"
    out.with_suffix(".json").write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
    out.write_text(to_srt(to_lines(words)), encoding="utf-8")
    print(f"{time.perf_counter() - begin:.1f}초, 조각 {len(parts)}개(저장된 답 {sum('cached' in a for a in answers)}개), 단어 {len(words)}개 -> {out}")
    if mended:
        print("외국어로 튄 말을 고친 것:", ", ".join(f"{a} → {b}" for a, b in mended))
    if ghosts:  # 진짜 말일 수도 있어서 무엇을 뺐는지 알린다
        print("지어낸 말로 보고 뺀 것:", ", ".join(f"{w['startMs'] / 1000:.1f}초 {w['text']}" for w in ghosts))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
