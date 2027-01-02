"""대사 자막을 소리 없이 봐도 알 수 있게 다듬는다. 두 사람의 말 묶기, 노래 표시, 화면 밖 사람 표시, 외국어 옮기기.

python dialogue.py <영상> <자막.json> <대사.transcribe.json>

settle은 묻지 않으므로 자막을 만들 때 바로 부른다(demo_captions.py). 나머지는 구글에 묻거나 얌넷을 돌려야 해서, 자막이 먼저 나온 뒤에 붙인다.
답이 없거나 실패한 줄은 그대로 둔다. 그래서 요청이 실패해도 말이 빠지지 않는다.

붙이는 칸: turn(줄 앞에 "- "), speaker("남자"처럼 화면 밖에서 말하는 사람, 화면은 [남자]로 보인다), song(가사, 화면은 ♪로 감싼다),
original과 language(옮기기 전의 글과 그 언어, 화면은 언어가 바뀌는 줄 앞에 [영어]를 붙인다)
"""

import base64
import json
import math
import re
import subprocess
import sys
import time
from collections.abc import Callable
from itertools import groupby
from pathlib import Path

import quick_sfx as Q
import transcribe as W
from line_breaks import WIDEST, fit, place, wide
from transcribe import odd

G = Q.G
FAST = 14  # 1초에 읽을 수 있는 너비. 넷플릭스 한국어 청각장애인용 자막 기준의 어른 프로그램 값이다 (2026-12-26 확인)
LEAST, STAY = 1000, 1000  # 줄을 보여 주는 가장 짧은 시간과, 말이 그친 뒤 남겨 두는 가장 긴 시간(ms)
WAIT = 500  # 앞 자막을 마저 읽도록 다음 자막을 늦추는 가장 긴 시간(ms)
AIM, EASY, LATE = 2000, 7, 1500  # 뒤에 자리가 있으면 줄을 남겨 두는 시간(ms), 1초에 편하게 읽는 너비, 말이 그친 뒤 가장 늦게까지 남기는 시간(ms). LEAST와 FAST는 넘으면 안 되는 한계라, 그것만 지키면 절반이 1.5초도 안 보였다 (2026-12-28)
CLOSE = 300  # 앞줄이 사라지고 이 안에 나온 줄은 앞줄에서 이어진 말로 읽힌다(ms)
NEAR = 500  # 앞사람의 말이 그치고 이 안에 다음 사람이 말하면 주고받는 말로 보고 두 줄을 함께 보여 준다(ms)

# 하나씩 끄고 켜며 재려고 나눠 둔 고침들. 재는 프로그램만 바꾼다
ON = {
    "merge",  # 같은 사람의 짧은 대답이 잇달아 나오면 한 자막으로 묶는다
    "split",  # 짧은 대답 뒤의 두 줄짜리 말을 한 줄씩 나눠 제때 보여 준다
    "steady",  # 짧은 "네"가 화면 밖인지는 같은 사람의 다른 답도 함께 보고 정한다
    "person",  # 소리를 나누지 않고 한 번 더 받아 적어 말한 사람을 끝까지 잇는다. 짧은 말의 화면 밖 판정과 조각이 바뀌는 자리의 "- "에 쓴다
    "review",  # 옮긴 글을 원문과 견줘 어긋난 문장만 다시 쓴다
    "machine",  # 안내 음성처럼 기계가 내는 말은 "기계음"이라고 적는다
}


def stops(cues: list[dict], words: list[dict]) -> list[int]:
    """줄마다 마지막 말이 그친 때(ms)"""
    out = []
    for i, c in enumerate(cues):
        after = cues[i + 1]["startMs"] if i + 1 < len(cues) else float("inf")
        mine = [w for w in words if c["startMs"] <= w["startMs"] < after]
        out.append(max((w.get("stopMs") or w["endMs"] for w in mine[-1:]), default=c["endMs"]))
    return out


def settle(cues: list[dict], words: list[dict]) -> None:
    """대사 줄의 끝을 다시 정한다. 빠른 말은 더 오래 두고, 짧게 주고받는 두 사람의 말은 "- " 두 줄로 함께 보여 주고, 한 화면에 두 줄을 넘기지 않는다."""
    end = stops(cues, words)
    for i, c in enumerate(cues):
        most = end[i] + STAY
        c["endMs"] = max(c["endMs"], min(most, c["startMs"] + round(wide(c["text"]) / FAST * 1000)))
        after = cues[i + 1] if i + 1 < len(cues) else None
        if after and after.get("turn") and after["startMs"] - end[i] < NEAR:
            c["endMs"] = max(c["endMs"], min(after["endMs"], most))
        if i + 2 < len(cues):
            c["endMs"] = min(c["endMs"], max(cues[i + 2]["startMs"], c["startMs"] + LEAST))
    cues[:] = ease(cues, words)
    spread(cues)
    for c in cues:
        c.pop("both", None)


SAME = 1500  # 같은 사람의 짧은 대답이 이 안에 시작하면 한 자막으로 묶는다(ms)


def ease(cues: list[dict], words: list[dict] | None = None) -> list[dict]:
    """spread가 다음 자막을 늦추지 않아도 되게 미리 묶고 나눈다. 묶는 것은 말한 사람 번호(words)가 있을 때만 한다."""
    who = {id(c): name for name, run in runs(cues, words or []) for c in run} if words else {}
    out: list[dict] = []
    for c in cues:
        p = out[-1] if out else None
        if "merge" in ON and p and p.get("words") and c.get("words") and who.get(id(c), "None") == who.get(id(p)) != "None":
            if c["startMs"] - p["words"][-1]["startMs"] < SAME and max(wide(p["text"]), wide(c["text"])) <= 5 and wide(p["text"]) + wide(c["text"]) < 13:
                p["text"], p["words"], p["endMs"] = f"{p['text']} {c['text']}", p["words"] + c["words"], max(p["endMs"], c["endMs"])
                continue
        out.append(c)
    if "split" not in ON:
        return out
    cues, out, half = out, [], WIDEST / 2
    size = widths(cues)
    for i, c in enumerate(cues):
        out.append(c)
        if not i or cues[i - 1]["startMs"] + LEAST <= c["startMs"] or size[i - 1] > half or not half < size[i] <= WIDEST:
            continue
        said, extra = c.get("words") or [], size[i] - wide(c["text"])
        if " ".join(w["text"] for w in said) != c["text"]:
            continue
        fits = [k for k in range(1, len(said)) if wide(" ".join(w["text"] for w in said[:k])) + extra <= half and wide(" ".join(w["text"] for w in said[k:])) <= half]
        fits = [k for k in fits if said[k]["startMs"] >= c["startMs"] + 500 and c["endMs"] >= said[k]["startMs"] + 500 and fit(said[k - 1]["text"], said[k]["text"]) >= 0]  # "못 / 쓸"처럼 붙어야 하는 자리밖에 없으면 늦는 쪽을 둔다
        if fits:
            k = max(fits, key=lambda k: fit(said[k - 1]["text"], said[k]["text"]) - abs(k - len(said) / 2) / len(said))
            out.append(cut_at(c, said, k))
    return out


def cut_at(c: dict, said: list[dict], k: int) -> dict:
    """자막 c를 낱말 k 앞에서 나눈다. c는 앞쪽이 되고, 뒤쪽을 준다. 표시는 앞쪽에만 남는다."""
    rest = {x: v for x, v in c.items() if x not in ("turn", "both", "speaker")} | {"startMs": said[k]["startMs"], "words": said[k:]}
    rest["text"], c["text"] = (" ".join(x["text"] for x in part) for part in (said[k:], said[:k]))
    c["words"], c["endMs"] = said[:k], rest["startMs"]
    return rest


def widths(cues: list[dict]) -> list[float]:
    """줄마다 화면에서 차지하는 너비. 앞뒤에 붙는 "- ", [남자], [영어], ♪까지 센다."""
    out, language = [], None
    for i, c in enumerate(cues):
        pair = c.get("turn") or (i + 1 < len(cues) and cues[i + 1].get("turn"))
        tag = [c.get("speaker"), c.get("language") if c.get("language") != language else None]
        out.append(wide(c["text"]) + bool(pair) + sum(wide(f"[{t}] ") for t in tag if t) + 2 * bool(c.get("song")))
        language = c.get("language")
    return out


def goes_on(before: dict, c: dict) -> bool:
    """앞줄 before가 사라지자마자 나온 줄인지. c가 "- " 없는 줄일 때만 부른다. 그러면 같은 사람이 이어 한 말이라, 뒤 사람 때문에 "- "를 붙이면 딴 사람의 말로 읽힌다.

    예: "이제 가야 돼." 바로 뒤의 "약속을 지켜야지."는 "- " 없이 두고, 다음 사람의 줄에만 붙인다. 13편 983줄에서 31줄이 이랬다 (2026-12-31)
    """
    said = before["words"][-1]["endMs"] if before.get("words") else before["endMs"]
    stays = min(before["startMs"] + max(AIM, round(wide(before["text"]) / EASY * 1000)), said + LATE)  # linger가 앞줄을 이때까지 남긴다
    return c["startMs"] - max(before["endMs"], stays) < CLOSE


def spread(cues: list[dict]) -> None:
    """한 화면의 대사를 두 줄(한 줄은 너비 WIDEST의 절반) 안에 둔다. 넘치면 앞 자막을 일찍 끝내고, 그래도 1초가 안 되면 다음 자막을 조금 늦게 낸다.

    함께 보이는 두 사람의 말에는 두 자막 모두 "- "를 붙인다. 앞줄에서 이어지는 말(goes_on)에는 붙이지 않는다. both는 뒤 자막 때문에 붙인 것이라는 표시이고, 떨어지면 다시 뗀다.
    """
    rows = [math.ceil(w / (WIDEST / 2)) for w in widths(cues)]
    for i, c in enumerate(cues):
        if i > 1 and cues[i - 2]["endMs"] > c["startMs"]:
            c["startMs"] = cues[i - 2]["endMs"]
        if i and cues[i - 1]["endMs"] > c["startMs"] and rows[i - 1] + rows[i] > 2:
            before = cues[i - 1]
            enough = before["startMs"] + max(LEAST, round(wide(before["text"]) / FAST * 1000))  # 앞 자막을 다 읽을 때까지 WAIT 안에서 기다린다
            before["endMs"] = max(c["startMs"], before["startMs"] + LEAST, min(before["endMs"], enough, c["startMs"] + WAIT))
            c["startMs"] = max(c["startMs"], before["endMs"])
        c["endMs"] = max(c["endMs"], c["startMs"] + LEAST)
        if i + 2 < len(cues):
            c["endMs"] = min(c["endMs"], max(cues[i + 2]["startMs"], c["startMs"] + LEAST))
    for i, (c, after) in enumerate(zip(cues, cues[1:])):
        if c.pop("both", False):
            del c["turn"]
        if after.get("turn") and not after.get("both") and not c.get("turn") and c["endMs"] > after["startMs"] and not (i and goes_on(cues[i - 1], c)):
            c["turn"] = c["both"] = True


def linger(cues: list[dict]) -> None:
    """말이 그친 뒤에도 자막을 AIM까지 남긴다. 다음 대사가 나오면 두 줄 안에서 함께 보이고, 세 번째 대사가 나오면 사라진다.

    나오는 때는 바꾸지 않고, 이미 정한 끝보다 일찍 끝내지도 않는다. 이름표와 번역이 줄의 너비를 바꾸므로 내보내기 바로 전에 한 번만 부른다.
    """
    size = widths(cues)
    rows = [math.ceil(w / (WIDEST / 2)) for w in size]
    starts = [c["startMs"] for c in cues] + [math.inf] * 2
    for i, c in enumerate(cues):
        room = starts[i + 2] if i + 1 < len(cues) and rows[i] + rows[i + 1] <= 2 else starts[i + 1]
        said = c["words"][-1]["endMs"] if c.get("words") else c["endMs"]
        c["endMs"] = max(c["endMs"], min(c["startMs"] + max(AIM, round(size[i] / EASY * 1000)), said + LATE, room))
    for i, (c, after) in enumerate(zip(cues, cues[1:])):
        if after.get("turn") and not c.get("turn") and c["endMs"] > after["startMs"] and not (i and goes_on(cues[i - 1], c)):
            c["turn"] = True  # 함께 보이는 두 사람의 말에는 둘 다 "- "를 붙인다


def within(cues: list[dict]) -> None:
    """단어의 시각을 줄 안으로 맞춘다. spread가 늦춘 줄에서 이미 말한 단어는 줄이 나올 때 바로 보인다. 자막 형식(I3)의 약속이다.

    runs가 첫 단어의 원래 시각으로 말한 사람을 찾으므로, 다 다듬고 내보내기 바로 전에만 부른다.
    """
    for c in cues:
        for w in c.get("words") or []:
            w["startMs"] = min(max(w["startMs"], c["startMs"]), c["endMs"] - 1)
            w["endMs"] = max(min(w["endMs"], c["endMs"]), w["startMs"] + 1)


def evenly(text: str, start: int, end: int) -> list[dict]:
    """옮긴 글의 낱말에 시각을 붙인다. 원래 말하던 시간에 글자 수대로 편다."""
    at = lambda n: round(start + (end - start) * n / len(text))  # noqa: E731
    return [{"text": m[0], "startMs": at(m.start()), "endMs": at(m.end())} for m in re.finditer(r"\S+", text)]


def fold(cues: list[dict]) -> list[dict]:
    """이름표나 ♪가 붙어 두 줄을 넘게 된 자막을 낱말 사이에서 둘로 나눈다. 뒤쪽은 그 낱말을 말하는 때에 나온다."""
    out = []
    for c, w in zip(cues, widths(cues)):
        said, out = c.get("words") or (evenly(c["text"], c["startMs"], c["endMs"]) if c.get("original") else []), [*out, c]
        if w <= WIDEST or len(said) < 2 or " ".join(x["text"] for x in said) != c["text"]:
            continue
        k = min(range(1, len(said)), key=lambda k: abs(w - 2 * wide(" ".join(x["text"] for x in said[k:]))))
        rest = cut_at(c, said, k)
        if c.get("original"):  # 어림한 시각은 남기지 않는다
            del c["words"], rest["words"]
        out.append(rest)
    return out


# 노래: 얌넷이 음악은 크게, 말은 거의 못 듣는데 받아쓴 글이 있으면 가사다
MUSIC, ALONE = 0.3, 10_000  # 음악 점수의 가장 낮은 평균, 가사 줄이 이 안에 또 있어야 한다(ms). 외마디 한 줄은 노래로 보지 않는다
FAINT, AROUND, EDGE = 0.006, 30_000, 3_000  # 가사로 볼 가장 낮은 노래 점수, 함께 볼 둘레와 첫 소절, 끝 소절을 찾을 거리(ms)


def songs(cues: list[dict], heard: dict[str, list], hop: float) -> int:
    """가사로 보이는 줄에 song을 붙이고 그 수를 준다. heard는 창마다의 점수, hop은 창 사이의 시간(ms)이다.

    배경음악이 깔리면 말소리 점수가 눌려서, 말하는 줄도 가사로 들린다. 그래서 둘레의 줄도 절반은 가사로 들려야 노래로 본다.
    자막 27편 2,356줄에서 말인데 가사로 적은 줄이 28줄에서 0줄, 가사인데 빠진 줄이 8줄에서 3줄이 됐다 (2027-01-01, 규칙을 정할 때 본 영상이고 귀로 듣지 않았다). 안 본 14편 871줄은 그대로다
    """
    raw, tune = set(), set()  # 가사로 들리는 줄, 음악이 흐르는 줄의 번호
    for i, c in enumerate(cues):
        a, b = int(max(0, c["startMs"] / hop - 0.5)), int(c["endMs"] / hop) + 1
        mean = lambda g: sum(x or 0 for x in heard[g][a:b]) / max(1, len(heard[g][a:b]))  # noqa: B023, E731
        if mean("music") >= MUSIC:
            tune.add(i)
            if mean("sing") >= FAINT and mean("sing") > mean("talk"):
                raw.add(i)

    def near(i: int, ms: int) -> list[int]:
        return [j for j, d in enumerate(cues) if d["startMs"] - cues[i]["endMs"] < ms and cues[i]["startMs"] - d["endMs"] < ms]

    sung = sorted(i for i in raw if len(raw & set(near(i, ALONE))) > 1 and 2 * len(raw & set(near(i, AROUND))) >= len(near(i, AROUND)))
    found = set(sung)
    for a, b in zip(sung, sung[1:]):  # 빠른 가사는 말로 들린다. 두 가사 줄 사이에 음악과 줄이 끊기지 않으면 그 사이도 가사다
        if set(range(a + 1, b)) <= tune and all(cues[k + 1]["startMs"] - cues[k]["endMs"] < ALONE for k in range(a, b)):
            found |= set(range(a, b))
    for _ in range(2):  # 노래의 첫 소절과 끝 소절. 뒤에 음악만 이어지고 말을 할 수 있어서 두 줄까지만 넓힌다
        found |= {j for i in found for j in (i - 1, i + 1) if j in tune and j in near(i, EDGE)}
    for i in found:
        cues[i]["song"] = True
    return len(found)


def listen(sound: Path) -> dict[str, list]:
    """노래를 가리는 데 쓰는 얌넷 점수. 다른 프로세스에서 돌려야 끝난 뒤 램이 비워진다."""
    out = subprocess.run([sys.executable, "-B", Path(__file__).with_name("yamnet.py"), sound, "--song", "--keep"], capture_output=True, encoding="utf-8", check=True)
    return json.loads(out.stdout)


# 화면 밖 사람: 한 사람이 이어서 말하기 시작할 때마다 화면과 소리를 함께 묻는다
VOICE = {"man": "a man", "woman": "a woman", "child": "a child", "many": "several people at once", "machine": "a machine or a synthetic voice"}
CALL = {"man": "남자", "woman": "여자", "child": "아이", "many": "여럿"}
LOOKS = (200, 900, 1600)  # 말이 시작되고 화면을 뽑는 때(ms)


def runs(cues: list[dict], words: list[dict]) -> list[tuple[str, list[dict]]]:
    """한 사람이 이어서 말한 줄끼리 묶는다: (구글이 준 번호, 줄들). 번호는 조각마다 새로 매겨져서 조각이 바뀌면 새로 묶는다."""
    who = {}
    for w in words:
        who.setdefault(w["startMs"], str(w.get("speaker")))
    out: list[tuple[str, list[dict]]] = []
    for c in cues:
        name = who.get(c["words"][0]["startMs"] if c.get("words") else c["startMs"], "None")  # spread가 줄을 늦췄으면 첫 단어의 시각으로 찾는다
        if out and out[-1][0] == name:
            out[-1][1].append(c)
        else:
            out.append((name, [c]))
    return out


def whole(sound: Path, key: str) -> list[dict]:
    """소리를 나누지 않고 받아 적은 단어들. 말한 사람 번호만 쓴다. 7분이 넘는 영상은 둘 넘게 나뉘고, 번호는 나눈 조각 안에서만 같다."""
    out = []
    for n, (a, b) in enumerate(W.cut(sound, 1), 1):
        reply = G.ask(W.build(G.Clip(sound, a * G.SR // 1000, b * G.SR // 1000)), key, W.read_words, limit=150, again=1)["reply"]
        out += [w | {"startMs": w["startMs"] + a, "endMs": w["endMs"] + a, "speaker": f"{n}-{w['speaker']}"} for w in W.read_words(reply)]
    return out


def persons(groups: list[tuple[str, list[dict]]], heard: list[dict]) -> list[str | None]:
    """묶음마다 whole이 준 사람 번호. 가장 오래 겹치는 사람이다."""
    out = []
    for _, run in groups:
        a, b, sums = run[0]["startMs"] - 200, run[-1]["endMs"] + 200, {}
        for w in heard:
            both = min(w["endMs"], w["startMs"] + 600, b) - max(w["startMs"], a)  # 구글은 단어의 끝을 다음 말까지 늘려 적는다
            if both > 0 and w["startMs"] > a + 50:  # 앞사람의 말끝이 걸친 것은 세지 않는다. "주세요." 바로 뒤의 짧은 "네."가 앞사람의 말이 됐다
                sums[w["speaker"]] = sums.get(w["speaker"], 0) + both
        out.append(max(sums, key=sums.get, default=None))
    return out


def bridge(groups: list[tuple[str, list[dict]]], who: list[str | None]) -> int:
    """조각이 바뀌는 자리에서 사람도 바뀌었으면 "- "를 붙이고 그 수를 준다. 조각마다 번호가 새로 매겨져 대사만으로는 알 수 없던 자리다."""
    count = 0
    for (a, _), (b, run), x, y in zip(groups, groups[1:], who, who[1:]):
        if a.split("-")[0] != b.split("-")[0] and x and y and x.split("-")[0] == y.split("-")[0] and x != y:
            run[0]["turn"] = True
            count += 1
    return count


def borrowed(groups: list[tuple[str, list[dict]]]) -> None:
    """settle이 뒤 자막 때문에 "- "를 붙인 줄을 다시 찾아 both로 표시한다. 말하는 사람이 바뀐 첫 줄이 아닌데 "- "가 있으면 그것이다."""
    chunk = None
    for who, run in groups:
        for c in run if who.split("-")[0] != chunk else run[1:]:
            if c.get("turn"):
                c["both"] = True
        chunk = who.split("-")[0]


def looks(run: list[dict]) -> list[int]:
    """화면을 뽑을 때들. 말이 이어지는 동안만 본다."""
    a, b = run[0]["startMs"], run[-1]["endMs"]
    return [a + t for t in LOOKS if a + t < b] or [a]


def speaking(photo: bytes, clip: dict, text: str) -> dict:
    """말하는 사람이 화면에 보이는지와 어떤 목소리인지 묻는 요청"""
    lead = f'Frames from one moment of a Korean video, in time order, and the sound of that moment. The voice in the sound starts by saying: "{text}"'
    return {
        "model": Q.SHARP,
        "input": [{"type": "text", "text": lead}, {"type": "image", "data": base64.b64encode(photo).decode(), "mime_type": "image/png"}, clip],
        "questions": {
            "see": {"type": "noul", "instructions": "The person who says these words can be seen in the frames. It is true even if the face is turned away. It is false for a narrator, a voice-over, a voice on a phone or a person outside the frame."},
            "voice": {"type": "choice", "instructions": "Whose voice says these words?", "criteria": VOICE},
        },
    }


UNSEEN = 0.3  # 보일 확률이 이보다 낮으면 화면 밖 사람으로 본다. 0.5로 올리면 빠진 곳이 하나 줄지만, 손이나 등만 보이는 사람과 보이는 진행자 등 가르기 어려운 자리 35곳 중 붙는 곳이 10곳에서 15곳으로 는다 (열한 편, 2026-12-26)
BRIEF = 1200  # 이보다 짧은 말(ms)만 같은 사람의 다른 답을 따라간다. 긴 말까지 따라가면 뉴스에서 화면에 보이는 두 사람에게 잘못 붙었다
MOSTLY, SHORT = 0.45, 1600  # 같은 사람의 답 평균이 MOSTLY보다 낮으면 SHORT(ms)보다 짧은 말은 화면 밖으로 본다. 0.4~0.5에서 결과가 같았다 (2026-12-26)
SURE = 0.6  # 목소리의 종류를 이만큼 믿을 수 있어야 "남자", "여자"로 적는다. 못 미치면 "목소리"로 적는다
CLEAR = 0.8  # 이 말만 듣고 낸 답이 이만큼 세면 모은 답과 견준다
ROBOT = 0.5  # 기계가 내는 소리일 확률이 이 이상이면 "기계음"으로 적는다. 또렷한 해설자에게는 0.3까지 나왔다
AGAIN = 60_000  # 같은 이름표는 이만큼 지나야 다시 붙인다(ms)
JOINED = 2000  # 조각이 바뀌는 자리에서 이 안에 같은 목소리가 이어지면 앞사람이 계속 말하는 것으로 본다(ms)


def name_voices(groups: list[tuple[str, list[dict]]], replies: list[dict | None], people: list[str | None] | None = None) -> int:
    """화면 밖에서 말하기 시작하는 줄에 speaker를 붙이고 그 수를 준다. 같은 사람의 목소리는 답을 모아서 정한다.

    people는 persons가 준 번호다. 없으면 조각 안의 번호만 쓴다.
    같은 이름표를 잇달아 붙이지 않는다. 화면에 보이는 사람이 말하거나 AGAIN이 지나면 다시 붙인다.
    """
    votes: dict[str, dict[str, float]] = {}
    for (who, _), a in zip(groups, replies):
        for k, p in (a["voice"]["probabilities"] if a else {}).items():
            if k in CALL:  # 기계 소리라는 답은 뺀다. 또렷한 해설자에게 조금씩 붙는다
                mine = votes.setdefault(who, {})
                mine[k] = mine.get(k, 0) + p

    def call(who: str) -> str:
        mine = votes.get(who, {})
        best = max(mine, key=mine.get, default=None)
        return CALL[best] if best and mine[best] >= SURE * sum(mine.values()) else "목소리"

    seen: dict[str, list[float]] = {}
    for (who, _), a in zip(groups, replies):
        if a:
            seen.setdefault(who, []).append(a["see"]["noul"])

    people = people or [None] * len(groups)
    alike: dict[str, list[float]] = {}
    for x, a in zip(people, replies):
        if x and a:
            alike.setdefault(x, []).append(a["see"]["noul"])

    def shown(who: str, see: float, long: int, person: str | None) -> bool:
        """화면에 보이는지. 짧은 "네"는 화면 속 사람의 말로 잘못 보기 쉬워서 같은 사람의 답을 평균 낸 것이 더 낮으면 그것을 쓴다."""
        mine = alike.get(person, [])
        if "person" in ON and long < SHORT and len(mine) > 2 and sum(mine) / len(mine) < MOSTLY:
            return False
        return min(see, sum(seen[who]) / len(seen[who]) if "steady" in ON and long < BRIEF and not who.endswith("None") else 1) >= UNSEEN

    count, last, at, before = 0, None, 0, None
    for (who, run), a, person in zip(groups, replies, people):
        joined = before and before[0].split("-")[0] != who.split("-")[0] and call(before[0]) == call(who) and run[0]["startMs"] - before[1][-1]["endMs"] < JOINED
        before = who, run
        if not a or joined:
            continue
        if shown(who, a["see"]["noul"], run[-1]["endMs"] - run[0]["startMs"], person):
            last = None
            continue
        name, heard = call(who), a["voice"]["probabilities"]
        if any(p >= CLEAR and CALL.get(k, name) != name for k, p in heard.items()):
            name = "목소리"  # 이 말만 들은 답과 어긋나면 한 번호에 두 사람이 섞인 것이라 남녀를 적지 않는다
        if "machine" in ON and heard.get("machine", 0) >= ROBOT:
            name = "기계음"
        if (name != last or run[0]["startMs"] - at > AGAIN) and not run[0].get("song"):
            run[0]["speaker"] = name
            count += 1
            at = run[0]["startMs"]
        last = name
    return count


# 외국어: 글자로 가려서 묶음마다 옮긴다
WRITER = "gemini-3.5-flash-lite"  # 글을 쓰는 무료 모델. 1분에 15번이다
CROWDED = 30  # 옮기지 못한 묶음을 다시 묻기 전에 쉬는 시간(초)
ROOM, PACE = 40, 4.5  # 한 번에 옮기는 줄 수와 요청 사이의 시간(초)


def foreign(text: str) -> bool:
    """한글보다 다른 글자가 많은 줄인지. "VR 테스트라서"처럼 섞인 말은 옮기지 않는다.
    로마자 같은 풀어 쓰는 글자는 셋을 한글 하나로 친다. 하나로 세면 "LED 있죠."가 외국어가 되어 "LED 아시죠?"로 바뀐다."""
    other = [ch for ch in text if ch.isalpha() and not "가" <= ch <= "힣" and not "ㄱ" <= ch <= "ㅣ"]
    return len(other) > 1 and sum(1 / 3 if ch < "\u2000" else 1 for ch in other) > sum("가" <= ch <= "힣" for ch in text)


def blocks(cues: list[dict]) -> list[list[dict]]:
    """이어진 외국어 줄끼리 묶는다. ROOM줄이 넘으면 나눈다."""
    out: list[list[dict]] = [[]]
    for c in cues:
        if foreign(c["text"]) and not c.get("original"):
            if len(out[-1]) == ROOM:
                out.append([])
            out[-1].append(c)
        elif out[-1]:
            out.append([])
    return [b for b in out if b]


def translation(block: list[dict]) -> dict:
    lead = (
        "영상의 외국어 대사를 청각장애인이 볼 한국어 자막으로 옮깁니다. 줄마다 번호가 있고, 문장 하나가 여러 줄에 걸치기도 합니다. "
        "문장 하나를 이루는 줄들을 묶어, 첫 줄 번호(from)와 끝 줄 번호(to), 그 문장의 한국어(korean)를 적으세요. 모든 줄이 순서대로 꼭 한 묶음에 들어가야 합니다. "
        "한 줄에 두 문장이 걸치면 두 문장을 한 묶음에 넣습니다. [다른 사람]이라고 적힌 줄에서는 반드시 새 묶음을 시작합니다. 네 줄이 넘는 긴 문장은 쉼표나 접속사 자리에서 나눠도 됩니다. "
        "한국 사람이 말하듯 자연스러운 어순으로 옮기되, 누가 무엇을 했는지와 아니라는 말을 바꾸지 않습니다. 앞뒤 이야기를 보고 뜻을 정하고, 없는 말을 더하지 않고, 욕도 순화하지 않습니다. "
        "보는 사람이나 묻는 사람에게 하는 말은 모두 높임말(~습니다, ~요)로 통일하고, 서로 편한 사이의 대화만 반말로 적습니다. "
        "묶음의 한국어는 그 줄들의 괄호 안 글자 수를 더한 것보다 짧게 적습니다. language에는 그 문장의 원래 언어 이름을 한국어로 적습니다(예: 영어).\n\n"
    )
    size = lambda c: max(6, int((c["endMs"] - c["startMs"]) / 1000 * FAST))  # noqa: E731
    text = "\n".join(f"{i} ({size(c)}자){' [다른 사람]' if i > 1 and c.get('turn') and not c.get('both') else ''}: {c['text']}" for i, c in enumerate(block, 1))
    one = {"type": "object", "properties": {"from": {"type": "integer"}, "to": {"type": "integer"}, "language": {"type": "string"}, "korean": {"type": "string"}}, "required": ["from", "to", "language", "korean"]}
    shape = {"type": "object", "properties": {"sentences": {"type": "array", "items": one}}, "required": ["sentences"]}
    return {"model": WRITER, "store": False, "input": [{"type": "text", "text": lead + text}], "generation_config": {"thinking_level": "low"},
            "response_format": {"type": "text", "mime_type": "application/json", "schema": shape}}  # fmt: skip


def read(reply: dict, count: int) -> list[tuple[int, int, str, str]]:
    """[(첫 줄, 끝 줄 다음, 한국어, 언어), ...]. 언어는 문장마다 받는다. 두 외국어가 이어지면 하나로 적을 수 없다. 빠지거나 겹친 줄이 있거나 한글이 없는 문장이 있으면 쓰지 않는다."""
    try:
        got = json.loads(Q.N._text(reply))
        parts = [(x["from"] - 1, x["to"], " ".join(x["korean"].split()), x["language"]) for x in got["sentences"]]
        assert [a for a, *_ in parts] == [0, *(b for _, b, *_ in parts[:-1])] and parts[-1][1] == count and all(a < b for a, b, *_ in parts)
        assert all(re.search("[가-힣0-9]", t) and re.fullmatch("[가-힣]{2,8}", name) for _, _, t, name in parts)
        return parts
    except (AssertionError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        raise G.GeminiError("옮긴 글을 읽을 수 없음") from None


# 옮긴 글 다시 보기: 문장마다 어긋난 확률을 묻고(DOUBT), 의심스러운 문장만 다시 쓰게 하고, 다시 물어 나아졌을 때만 바꾼다
DOUBT = 0.7  # 다섯 가운데 가장 높은 확률이 이 이상이면 의심한다. 뉴스 번역 세 벌 108문장의 틀린 9개 중 8개가 이 위였다 (2026-12-26)
TRIES = 3  # 다시 쓰는 가장 많은 횟수
DOUBTS = {
    "lost": ("The Korean leaves out a piece of information that the original states, such as a place, a reason, a comparison or a degree.", "원문에 있는 정보(장소, 까닭, 견줌, 정도)가 빠짐"),
    "flip": ("The Korean changes who did what, a cause, a contrast, a condition or a negation of the original.", "누가 무엇을 했는지, 까닭, 반대, 조건, 아니라는 말이 바뀜"),
    "word": ("The Korean uses a wrong word for a name, a group or a key term of the original.", "이름, 집단, 중요한 낱말을 잘못 옮김"),
    "fact": ("The Korean turns something that would have happened or was wanted into something else, for example an intention into a wish.", "일어난 일, 일어났을 일, 하려던 일, 바라던 일이 서로 바뀜(예: would have killed는 '죽이고 싶었다'가 아니라 '죽였을 것이다'나 '죽이려 들었을 것이다')"),
    "typo": ("The Korean contains a misspelled word or a word that does not exist in Korean.", "없는 낱말이나 잘못 쓴 낱말이 있음"),
}  # fmt: skip


def doubt(original: str, korean: str, before: str) -> dict:
    text = (f"Previous line for context: {before}\n\n" if before else "") + f"Original speech:\n{original}\n\nKorean subtitle:\n{korean}"
    return {"model": Q.SHARP, "input": [{"type": "text", "text": text}], "questions": {k: {"type": "noul", "instructions": q} for k, (q, _) in DOUBTS.items()}}


def rewrite(rows: list[tuple[str, str, int]], wrong: dict[int, list[str]]) -> dict:
    """rows는 문장마다 (원문, 한국어, 글자 수). 앞뒤 문장도 함께 보여 준다."""
    lead = (
        "영상의 외국어 대사와 그것을 옮긴 한국어 자막입니다. 의심이라고 적힌 번호만 원문과 견줘 다시 옮기세요. 의심이 틀렸으면 지금 한국어를 그대로 적습니다. "
        "원문의 뜻을 하나도 빠뜨리지 않고, 없는 말을 더하지 않고, 앞뒤 자막과 같은 말투로 자연스럽게 적습니다. 원문이 문장 중간에서 끝나면 한국어도 이어지게 둡니다. "
        "집단, 종교, 지역의 이름은 한국 언론이 쓰는 말로 적습니다. 괄호 안 글자 수를 되도록 넘지 않습니다.\n\n"
    )
    near = [i for i in range(len(rows)) if any(abs(i - j) <= 1 for j in wrong)]
    text = "\n".join(f"{i + 1} ({rows[i][2]}자)\n원문: {rows[i][0]}\n한국어: {rows[i][1]}" + (f"\n의심: {', '.join(wrong[i])}" if i in wrong else "") for i in near)
    one = {"type": "object", "properties": {"number": {"type": "integer"}, "korean": {"type": "string"}}, "required": ["number", "korean"]}
    shape = {"type": "object", "properties": {"fixes": {"type": "array", "items": one}}, "required": ["fixes"]}
    return {"model": WRITER, "store": False, "input": [{"type": "text", "text": lead + text}], "generation_config": {"thinking_level": "low"},
            "response_format": {"type": "text", "mime_type": "application/json", "schema": shape}}  # fmt: skip


def rewritten(reply: dict) -> dict[int, str]:
    try:
        return {x["number"] - 1: " ".join(x["korean"].split()) for x in json.loads(Q.N._text(reply))["fixes"]}
    except (AttributeError, KeyError, TypeError, ValueError):
        raise G.GeminiError("다시 쓴 글을 읽을 수 없음") from None


def review(rows: list[tuple[str, str, int]], ask: Callable, judge: Callable) -> list[str]:
    """어긋난 문장을 고친 한국어들. judge는 요청 여럿을 받아 답을 준다. 실패하면 그 문장은 그대로 둔다."""
    rows = list(rows)

    def score(which: list[int], texts: dict[int, str]) -> dict[int, dict[str, float]]:
        replies = judge([doubt(rows[i][0], texts[i], rows[i - 1][0] if i else "") for i in which])
        return {i: {k: a[k]["noul"] for k in DOUBTS} for i, a in zip(which, replies) if a}

    left = {i: s for i, s in score(list(range(len(rows))), {i: r[1] for i, r in enumerate(rows)}).items() if max(s.values()) >= DOUBT}
    for _ in range(TRIES):
        if not left:
            break
        wrong = {i: [DOUBTS[k][1] for k, p in s.items() if p >= DOUBT] for i, s in left.items()}
        try:
            texts = {i: t for i, t in rewritten(ask(rewrite(rows, wrong), rewritten, 1)).items() if i in left and re.search("[가-힣0-9]", t)}
        except G.GeminiError:
            break
        for i, s in score(list(texts), texts).items():
            if max(s.values()) < DOUBT:  # 다시 쓴 글도 의심스러우면 받지 않는다. 같은 말이 겹치는 것처럼 더 나빠질 때가 있다
                rows[i] = rows[i][0], texts[i], rows[i][2]
                del left[i]
    return [r[1] for r in rows]


def lay(text: str, start: int, end: int) -> list[tuple[int, int, str]]:
    """옮긴 문장을 원래 말하던 시간에 글자 수대로 펴고, 대사 줄을 끊는 규칙(line_breaks.place)으로 나눈다."""
    said = evenly(text, start, end)
    cuts = [0, *place([(" " * bool(i) + w["text"], w["startMs"] / 1000, w["endMs"] / 1000) for i, w in enumerate(said)]), len(said)]
    return [(said[a]["startMs"], said[b]["startMs"] if b < len(said) else end, " ".join(w["text"] for w in said[a:b])) for a, b in zip(cuts, cuts[1:])]


def translate(cues: list[dict], ask: Callable, judge: Callable | None = None) -> tuple[list[dict], int, list[str]]:
    """외국어 줄을 한국어로 바꾼다: (새 줄들, 옮긴 외국어 줄 수, 실패한 까닭들). 실패한 묶음은 원래 글로 남는다. ask는 요청과 읽는 함수를 받아 답을 준다. judge가 있으면 옮긴 글을 원문과 견줘 고친다."""
    out, done, bad = list(cues), 0, []
    for i, block in enumerate(blocks(cues)):
        at = next(n for n, c in enumerate(out) if c is block[0])
        try:
            parts = read(ask(translation(block), lambda r, n=len(block): read(r, n), i), len(block))
        except G.GeminiError as e:
            bad.append(str(e))
            continue
        if judge and "review" in ON:
            size = lambda run: max(6, int((run[-1]["endMs"] - run[0]["startMs"]) / 1000 * FAST))  # noqa: E731
            better = review([(" ".join(c["text"] for c in block[a:b]), text, size(block[a:b])) for a, b, text, _ in parts], ask, judge)
            parts = [(a, b, text, language) for (a, b, _, language), text in zip(parts, better)]
        new = []
        for a, b, text, language in parts:
            mine = block[a:b]
            end = min(mine[-1]["endMs"], block[b]["startMs"]) if b < len(block) else mine[-1]["endMs"]
            more = {"original": " ".join(c["text"] for c in mine), "language": language}
            for k, (start, stop, piece) in enumerate(lay(text, mine[0]["startMs"], end)):
                # 단어의 시각은 원래 말의 것이라 옮긴 글에 쓸 수 없다. 이름표와 "- "는 문장의 첫 자막에만 둔다
                keep = {x: v for x, v in mine[0].items() if x != "words" and (not k or x not in ("turn", "both", "speaker"))}
                new.append(keep | more | {"startMs": start, "endMs": stop, "text": piece})
        out[at : at + len(block)] = new
        done += len(block)
    return out, done, bad


def leftover(cues: list[dict]) -> list[tuple[dict, str]]:
    """한국어 줄에 남은 외국어 부분: [(줄, 그 부분), ...]. transcribe.py가 다시 듣고도 한국어로 바꾸지 못한 말이다. 줄 전체가 외국어면 translate가 옮긴다."""
    out = []
    for c in cues:
        if not c.get("original") and not foreign(c["text"]):
            out += [(c, " ".join(run)) for is_odd, run in groupby(c["text"].split(), odd) if is_odd]
    return out


def bits(found: list[tuple[dict, str]], cues: list[dict]) -> dict:
    lead = (
        "청각장애인이 보는 한국어 자막에 외국어 낱말이 섞여 있습니다. 번호마다 [ ] 안의 외국어만 한국어로 바꿔 korean에 적으세요. "
        "[ ] 자리에 그대로 끼워 넣어 읽습니다. 이름을 나타내는 말은 이름을 나타내는 말로 옮기고, 새 문장으로 바꾸거나 없는 말을 더하지 않습니다. 받아쓴 외국어가 조금 틀렸을 수 있으니, 끼워 넣은 문장 전체를 읽어 보고 말이 되는 뜻을 고릅니다. 붙어 있는 조사와 문장 부호는 남기고, 밖에 있는 말은 적지 않습니다. "
        "예: 제 [best friend]입니다 → 가장 친한 친구, 이건 [really] 맛있어요 → 정말. "
        "사람이나 상표, 프로그램, 파일의 이름은 뜻을 옮기지 말고 [ ] 안의 글자 그대로 적습니다.\n\n"
    )
    at = {id(c): n for n, c in enumerate(cues)}
    near = lambda c, step: cues[at[id(c)] + step]["text"] if 0 <= at[id(c)] + step < len(cues) else "없음"  # noqa: E731
    text = "\n".join(f"{i}: {c['text'].replace(part, f'[{part}]', 1)} (앞줄: {near(c, -1)} / 뒷줄: {near(c, 1)})" for i, (c, part) in enumerate(found, 1))
    one = {"type": "object", "properties": {"number": {"type": "integer"}, "korean": {"type": "string"}}, "required": ["number", "korean"]}
    shape = {"type": "object", "properties": {"parts": {"type": "array", "items": one}}, "required": ["parts"]}
    return {"model": WRITER, "store": False, "input": [{"type": "text", "text": lead + text}], "generation_config": {"thinking_level": "low"},
            "response_format": {"type": "text", "mime_type": "application/json", "schema": shape}}  # fmt: skip


def read_bits(reply: dict, count: int) -> list[str]:
    try:
        got = {x["number"]: " ".join(x["korean"].split()).strip("[]") for x in json.loads(Q.N._text(reply))["parts"]}
        assert set(got) == set(range(1, count + 1)) and all(got.values())
        return [got[i] for i in range(1, count + 1)]
    except (AssertionError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        raise G.GeminiError("옮긴 낱말을 읽을 수 없음") from None


def patch(cues: list[dict], ask: Callable) -> tuple[list[tuple[str, str]], list[str]]:
    """한국어 줄에 남은 외국어 부분만 한국어로 바꾼다: ([(전, 후), ...], 실패한 까닭들). 이름이라 그대로 온 것과 너무 긴 답은 바꾸지 않는다."""
    done, found = [], leftover(cues)
    if not found:
        return [], []
    try:
        parts = read_bits(ask(bits(found, cues), lambda r: read_bits(r, len(found)), 0), len(found))
    except G.GeminiError as e:
        return [], [str(e)]
    for (c, part), korean in zip(found, parts):
        if odd(korean) or not re.search("[가-힣]", korean) or len(korean) > len(part) + 10:
            continue
        if part[-1] in ".,!?" and korean[-1] not in ".,!?":
            korean += part[-1]
        said, n = c.get("words") or [], len(part.split())
        k = next((k for k in range(len(said)) if " ".join(w["text"] for w in said[k : k + n]) == part), None)
        if k is not None:
            c["words"] = said[:k] + [said[k] | w for w in evenly(korean, said[k]["startMs"], max(said[k + n - 1]["endMs"], said[k]["startMs"] + len(korean)))] + said[k + n :]
        c["text"] = c["text"].replace(part, korean, 1)
        done.append((part, korean))
    return done, []


def main() -> None:
    import word_motion as M

    video, path, said = map(Path, sys.argv[1:4])
    if video.stem not in G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    track, words, key = json.loads(path.read_text(encoding="utf-8")), W.smooth(json.loads(said.read_text(encoding="utf-8"))), G.read_key()
    cues, begin, got = [c for c in track["cues"] if c["cueType"] == "dialogue"], time.perf_counter(), {"asked": 0, "tokens": 0, "errors": []}
    with G.sound_file(video) as sound:
        try:
            sung = songs(cues, listen(sound), 487.5)
        except (OSError, ValueError, subprocess.SubprocessError) as e:  # 노래 표시만 빠진다
            sung = 0
            got["errors"].append(f"얌넷이 멈춤: {type(e).__name__}")
        borrowed(runs(cues, words))
        try:
            heard = whole(sound, key) if "person" in ON and not Q.A.ON else []  # Transcribe는 소리를 나누지 않아 사람 번호가 이미 이어진다
        except G.GeminiError as e:  # 조각 안의 번호만 쓴다
            heard = []
            got["errors"].append(f"말한 사람을 잇지 못함: {e}")
        everyone = runs(cues, words)
        bridge(everyone, persons(everyone, heard))
        groups = [g for g in runs(cues, words) if not g[1][0].get("song")]  # 가사에는 이름표를 붙이지 않으니 묻지 않는다
        time.sleep(Q.rest())
        ask = M.sender(key, got)
        replies = ask(M.Later(groups, lambda _, run: speaking(M.strip(video, looks(run)), Q._clip(sound, max(0, run[0]["startMs"] - 100), min(run[-1]["endMs"], run[0]["startMs"] + 4000)), run[0]["text"])))
        named = name_voices(groups, replies, persons(groups, heard))

    def write(body: dict, check: Callable, i: int) -> dict:
        if i and not Q.A.ON:  # AWS에는 1분마다 비는 무료 한도가 없다
            time.sleep(PACE)
        return G.ask(body, key, check, limit=60, again=1)["reply"]

    count = len(cues)
    cues, turned, bad = translate(cues, write, ask)
    if bad and not Q.A.late() and not Q.A.shut():  # 서버가 붐벼 원래 글로 남은 묶음만 한 번 더 묻는다. 자막은 이미 나온 뒤라 더 기다려도 된다
        time.sleep(CROWDED)
        cues, more, bad = translate(cues, write, ask)
        turned += more
    mixed, failed = patch(cues, write)
    bad += failed
    cues = ease(fold(cues))
    spread(cues)
    within(cues)
    for c in cues:
        c.pop("both", None)
    every = sorted([c for c in track["cues"] if c["cueType"] != "dialogue"] + cues, key=lambda c: c["startMs"])
    track["cues"] = [c | {"id": i} for i, c in enumerate(every, 1)]
    temp = path.with_name(path.name + ".tmp")  # 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다
    temp.write_text(json.dumps(track, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)
    print(f"대사 {count}줄: 화면 밖 사람 {named}, 노래 {sung}, 옮긴 줄 {turned}. 요청 {got['asked']}번, 토큰 {got['tokens']}, {time.perf_counter() - begin:.0f}초")
    if mixed:
        print("  섞인 외국어를 옮김:", ", ".join(f"{a} → {b}" for a, b in mixed))
    for e in dict.fromkeys(got["errors"] + bad):
        print("  실패", e)


if __name__ == "__main__":
    main()
