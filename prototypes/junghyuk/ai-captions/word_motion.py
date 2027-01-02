"""효과음 자막에서 움직일 단어 하나와 움직임을 AI가 고르게 한다. 대사 자막은 움직이지 않으므로 건드리지 않는다.

python word_motion.py <영상> <자막.json>

효과음 줄에 words를 붙이고, 고른 단어 하나에 "effect"를 붙인다. 화면은 붙은 단어만 그 모양으로 움직인다.
소리 나는 것이 화면에 내내 보이면(AI에게 묻는다. 웃음소리는 AWS를 쓸 때 laugh_spot.py가 묻지 않고 찾는다) "fly": {"text", "x", "y", "path"}도 붙인다. 화면은 그 자리에서 글자를 튀어나오게 하고 path를 따라 옮긴다. x와 y는 화면 전체를 1로 본 자리다.
쾅, 쿵처럼 떨어지는 글자에는 "to": {"x", "y"}도 붙인다. 시작 자리(x, y)와 따로 정한 떨어질 자리다. 바닥이 화면에 없으면 y가 1(화면 맨 아래)이다.
움직임의 이름과 뜻은 할 일 정리의 카드(임시 아이디어)를 참고했다. 자막의 폰트와 두께는 그대로 두고 움직임만 더한다. 색은 사이렌, 불, 물, 울음, 비명에만 화면이 입힌다.
답이 없거나 실패한 줄은 가만히 둔다. 그래서 요청이 실패해도 말이 빠지지 않는다.
효과음 만들기, 화면 자막 보기와 같은 모델을 쓰므로 그것들이 끝난 다음에 돌린다. 물을 것이 있고 앞에 보낸 것이 있으면 1분 한도가 비워질 때까지 기다린다.
"""

import base64
import json
import sys
import time
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path

import quick_sfx as Q

# 움직임: 어떤 소리일 때 쓰는지. 할일정리 카드의 설명을 옮긴 것이다
NOISE = {
    "slam": "a door or a hard thing is slammed, struck or thrown open with force",
    "hit": "something bumps, falls, closes or gives a short thud",
    "ring": "a phone, an alarm or a doorbell rings again and again",
    "shatter": "glass or an object breaks into pieces",
    "scream": "a person screams",
    "far": "a sound moves away or fades",
    "fear": "a trembling or frightened breath or voice",
    "sad": "a person cries or sobs",
}

# 빠른 방법(quick_sfx.py)의 자막은 정해 둔 이름으로만 나온다. 이름마다 움직임과 움직일 단어의 순서를 미리 적어 두면 묻지 않아도 된다. 여기 없는 이름은 가만히 둔다
# 66개를 AI에게 한 번씩 물은 답이다. "폭발음"과 "띵동"(가만히라고 답함), "전화 소리"의 단어("소리"라고 답함)만 손으로 고쳤다
FIXED = {t for _, names in Q.NAMES.values() for _, t, _ in names} | {"감탄", "음악", Q.DOOR, "벨 소리"}  # 뒤의 넷은 quick_sfx.py와 live_ear.py가 나중에 붙이는 이름이다
KNOWN = {
    "비명": ("scream", 0), "흐느끼는 소리": ("sad", 0), "아기 울음소리": ("sad", 1), "문 닫히는 소리": ("shut", 0), "문 여는 소리": ("open", 0), "문이 쾅 하는 소리": ("slam", 1),
    "서랍 여닫는 소리": ("open", 0), "쿵 하고 울리는 효과음": ("thud", 0), "쿵 소리": ("thud", 0), "폭발음": ("burst", 0), "노크 소리": ("knock", 0), "깨지는 소리": ("shatter", 0),
    "물건 놓는 소리": ("hit", 1), "쨍그랑 부딪치는 소리": ("shatter", 0), "띵동": ("doorbell", 0), "알람 소리": ("alarm", 0), "전화 소리": ("phone", 0), "벨 소리": ("phone", 0),
    # 웃음, 박수처럼 자주 나오는데 가만히 있던 이름. 듣지 못하는 사람은 움직임으로 소리의 느낌을 안다 (2026-12-26)
    "웃음소리": ("laugh", 0), "박수 소리": ("clap", 0), "환호 소리": ("crowd", 0), "감탄": ("cheer", 0), "휘파람 소리": ("whistle", 0),
    "숨소리": ("breath", 0), "한숨": ("breath", 0), "거친 숨소리": ("breath", 1), "사이렌 소리": ("siren", 0), "띵": ("bell", 0), "경적 소리": ("honk", 0), "개 짖는 소리": ("bark", 0), "고양이 소리": ("meow", 0), "문소리": ("rattle", 0), "불타는 소리": ("fire", 0), "물소리": ("flow", 0), "빗소리": ("flow", 0), "삐 소리": ("beep", 0), "호루라기 소리": ("blow", 0),
}  # fmt: skip
# 이름으로만 붙이는 움직임. laugh: 글자가 차례로 한 번씩 통통 튄다, clap: 손뼉 치는 때마다 커진다, cheer: 부풀어 오른다, whistle: 물결처럼 차례로 솟았다 내려온다, breath: 입김처럼 번졌다 돌아온다, siren: 글자는 가만히 있고 빨강과 파랑이 번갈아 밀려간다 (사용자가 고름, 2026-12-29), phone: 울리는 동안 부르르 떤다, alarm: 자명종처럼 좌우로 흔들린다, doorbell: 딩에 앞 글자들이 높이, 동에 뒤 글자가 낮게 튄다, bell: 한 번 높이 튀고 흔들림이 잦아든다, beep: 울리는 동안 커져 있다, blow: 부는 동안 옆으로 늘어난다, crowd: 글자가 제각각 뛴다, knock: 들었다가 내리꽂는다, open: 문처럼 열렸다 닫힌다(서랍도 같이 쓴다), shut: 열려 있다가 닫힌다, thud: 떨어져 납작 눌리고 천천히 펴진다, burst: 글자가 조각나 터졌다 돌아온다, honk: 경적이 울리는 동안 커져서 떤다, bark: 짖을 때마다 튀어 오른다, meow: 운 길이만큼 늘어났다 돌아온다
GENTLE = {"laugh", "clap", "cheer", "whistle", "breath", "siren", "phone", "alarm", "doorbell", "bell", "beep", "blow", "crowd", "knock", "open", "shut", "thud", "burst", "honk", "bark", "meow", "rattle", "fire", "flow"}  # rattle: 소리 난 때마다 왼쪽을 축으로 덜컥 흔들린다(여는지 닫는지 모르는 문), fire: 불길처럼 일렁이고 튀는 때마다 글자 하나가 솟는다, flow: 물결처럼 출렁인다 (사용자가 고름, 2026-12-29)
SURE = 0.6  # 이 이상이면 움직인다
DROP = {"slam", "hit", "thud", "burst", "open", "shut"}  # 튀어나온 뒤 바닥으로 떨어지는 움직임. 시작 자리와 떨어질 자리를 따로 묻는다
LAND = 0.12  # 떨어질 자리는 시작 자리보다 이만큼은 아래여야 한다. 못 미치면 화면 맨 아래로 떨어진다
ASIDE = 0.12  # 떨어지면서 옆으로 날아가는 거리. 어디로 날아갈지 물어보면 다섯 칸에 고르게 답해서 묻지 않는다 (문 두 곳, 2026-12-26)
FLY = {"slam", "hit", "thud", "burst", "open", "shut", "crowd", "ring", "phone", "alarm", "doorbell", "bell", "beep", "honk", "blow", "scream", "laugh", "clap", "cheer", "whistle", "sad", "flow"}  # 소리 나는 것이 화면에 보이면 거기서 튀어나오는 움직임
VOICE = {"sad", "scream"}  # 말하는 목소리와 헷갈리는 소리. 대사와 겹치면 튀어나오지 않고 자막 줄 안에서만 움직인다
SEEN = 0.75  # 화면마다 이 확률을 넘게 보인다고 해야 한다. 소리를 함께 들려준 답과 화면만 준 답의 평균이다. 화면에 없는 소리는 석 장 중 가장 낮은 값이 0.63까지 나왔다 (27곳, 2026-12-26)
GATHERED = 0.75  # 가로 다섯 칸 가운데 이웃한 두 칸에 모인 확률. 두 사람으로 갈리면 평균 자리가 아무도 없는 가운데가 되므로 튀어나오지 않는다
LOOKS = (100, 600, 1200)  # 소리가 시작되고 화면을 뽑는 때(ms). 자리가 달라지면 글자가 따라간다
WANDER = 0.35  # 화면 사이에 자리가 이보다 많이 뛰면 다른 사람을 짚은 것으로 보고 튀어나오지 않는다
SPAN, READ = 2500, 800  # 떠 있는 가장 긴 시간과, 읽는 데 드는 가장 짧은 시간(ms). 장면이 이보다 빨리 바뀌면 튀어나오지 않는다
CUT = 0.35  # 앞뒤 화면의 차이를 밝기로 나눈 값. 여섯 편 27곳에서 장면이 바뀐 곳은 0.39 이상, 안 바뀐 곳은 0.28 이하였다 (2026-12-26)
ALIKE = 0.6  # 앞 화면과 무늬가 닮은 정도(상관)가 이보다 낮으면 장면이 바뀐 것이다. 바뀐 화면은 0.44 이하, 카메라만 옆으로 움직인 화면은 0.76 이상이었다 (여섯 편, 2026-12-26)
ONE = 1600  # 요청 하나가 쓰는 토큰을 넉넉히 잡은 값. 글만 보내면 평균 443, 사진이 붙으면 1,388이다
COL = {"c1": "far left", "c2": "left of the middle", "c3": "middle", "c4": "right of the middle", "c5": "far right"}
ROW = {"r1": "top", "r2": "upper half", "r3": "middle", "r4": "lower half", "r5": "bottom"}
# 튀어나올 글자. "문이 거칠게 열리는 소리"처럼 흉내말이 없는 줄이 많아 여기서 고르게 한다
SAY = {
    "쾅!": "a door or a hard thing slams or is thrown open with great force",
    "쿵!": "a heavy thing falls or a deep thud",
    "탁!": "a door or a thing closes or is put down with a light, short knock",
    "끼익": "a door or a hinge creaks slowly",
    "덜컹!": "a door or a window rattles or jerks open",
    "철컥!": "a lock or a latch clicks",
    "똑똑": "a knock on a door",
    "따르릉": "a telephone rings",
    "딩동": "a doorbell rings",
    "삐삐삐": "an alarm or a machine beeps",
    "꺄악!": "a high scream",
    "으악!": "a low or startled scream",
}

# "물소리"에서 튀어나올 글자. 자막은 "물소리" 하나지만 장면마다 느낌이 달라서, 소리와 화면을 함께 주고 고르게 한다
WET = {
    "쪼르륵": "a thin stream of drink or water is poured into a cup, a glass or a bowl",
    "보글보글": "water, soup or a drink is boiling or bubbling",
    "지글지글": "food is frying, grilling or stir-frying in a pan, with little or no liquid",
    "콸콸": "water gushes out hard from a tap, a hose or a pipe",
    "첨벙!": "a person or a thing falls or jumps into water",
    "쏴아": "a shower, a waterfall or a wave pours down widely",
    "졸졸": "a small stream or a brook flows gently",
    "none": "another water sound, or it is not clear which",
}

# 이름마다 튀어나올 글자. "비명"만으로는 누가 어떻게 질렀는지 모르므로 "꺄악!"처럼 지어내지 않는다
WORD = {"비명": "아악!", "문이 쾅 하는 소리": "쾅!", "폭발음": "쾅!", "전화 소리": "따르릉", "띵동": "딩동", "알람 소리": "삐삐삐", "삐 소리": "삐-", "띵": "띵-", "경적 소리": "빵!", "사이렌 소리": "위이잉",
        "호루라기 소리": "삐익!", "웃음소리": "하하", "박수 소리": "짝짝짝", "환호 소리": "와아!", "감탄": "와!", "휘파람 소리": "휘익", "흐느끼는 소리": "흑흑", "아기 울음소리": "응애"}  # fmt: skip


def question(cue: dict) -> dict:
    """줄 하나를 묻는 요청. 여럿 가운데 고르게 하지 않고, 움직임마다 "이 소리가 그런 소리인가"를 따로 묻는다."""
    lead = f'A caption that describes a sound in a Korean video: "{cue["text"]}"'
    return {"model": Q.SHARP, "input": [{"type": "text", "text": lead}], "questions": {k: {"type": "noul", "instructions": f"The sound is this: {v}."} for k, v in NOISE.items()}}


def which(cue: dict) -> dict:
    """움직임이 정해진 줄에서 움직일 단어를 고르게 하는 요청."""
    ask = "One word of it will move on screen like the sound. Which word is or imitates the sound itself?"
    return {"model": Q.SHARP, "input": [{"type": "text", "text": f'A caption that describes a sound in a Korean video: "{cue["text"]}"'}], "questions": {"word": {"type": "choice", "instructions": ask, "criteria": {f"w{i}": w for i, w in enumerate(cue["text"].split())}}}}


def choose(reply: dict) -> str | None:
    """확률이 가장 높은 움직임. 기준에 못 미치면 None이고, 그 줄은 가만히 둔다."""
    best = max(reply, key=lambda k: reply[k]["noul"])
    return best if reply[best]["noul"] >= SURE else None


GROUND = {
    "land": {"type": "choice", "instructions": "Something falls off the exact part that makes the sound. Where from top to bottom does it hit the floor or the ground?", "criteria": ROW | {"out": "the floor or the ground is not in the frame"}},
}  # fmt: skip


def land(replies: list[dict], x: float, y: float, low: float = 1.0) -> dict:
    """떨어질 자리. x와 y는 떨어지기 바로 전의 자리(path의 마지막)다. 바닥이 보이지 않거나 시작 자리보다 낮지 않으면 low(그림의 맨 아래)다. 옆으로는 화면이 더 넓게 남은 쪽으로 ASIDE만큼 날아간다."""
    row = {k: sum(a["land"]["probabilities"].get(k, 0) for a in replies) / len(replies) for k in (*ROW, "out")}
    down = low if row.pop("out") >= 0.5 else sum((int(k[1:]) - 0.5) / 5 * v for k, v in row.items()) / sum(row.values())
    return {"x": round(x + (ASIDE if x < 0.5 else -ASIDE), 3), "y": round(min(low, down) if down >= y + LAND else low, 3)}


def spot(sound: str, photo: bytes, clip: dict | None = None, falls: bool = False) -> dict:
    """소리 나는 것이 화면에 보이는지, 어디에 있는지 묻는 요청. clip은 그때의 소리다. 함께 들려주면 화면 밖에서 난 소리를 보이는 사람에게 붙이지 않는다. falls면 떨어질 바닥의 자리도 묻는다."""
    lead = f'One frame of a video and the sound of that moment. In the sound you hear: "{sound}"' if clip else f'One frame of a video. At this moment this sound is heard: "{sound}"'
    return {
        "model": Q.SHARP,
        "input": [{"type": "text", "text": lead}, {"type": "image", "data": base64.b64encode(photo).decode(), "mime_type": "image/png"}, *([clip] if clip else [])],
        "questions": {
            "see": {"type": "noul", "instructions": "The thing or the person that makes this sound can be seen in the frame. It is false when it is outside the frame or only guessed from the sound."},
            "col": {"type": "choice", "instructions": "Where from left to right is the exact part that makes the sound?", "criteria": COL},
            "row": {"type": "choice", "instructions": "Where from top to bottom is the exact part that makes the sound?", "criteria": ROW},
        } | (GROUND if falls else {}),
    }


def place(answers: dict) -> tuple[float, float, float]:
    """(보일 확률, 가로 자리, 세로 자리). 다섯 칸의 확률로 평균을 내서 칸 사이의 자리도 나온다."""
    mid = lambda p: sum((int(k[1:]) - 0.5) / 5 * v for k, v in p.items()) / sum(p.values())
    return answers["see"]["noul"], mid(answers["col"]["probabilities"]), mid(answers["row"]["probabilities"])


def scene(cue: dict, calm: Callable | None) -> tuple[int, int] | None:
    """글자가 떠 있을 장면의 (시작, 길이). 소리가 나자마자 장면이 바뀌면 바뀐 장면에서 띄운다. 1초 안에 READ만큼 이어지는 장면이 없으면 None이다."""
    at = cue["startMs"]
    while calm and at <= min(cue["startMs"] + 1000, cue["endMs"] - 400):
        if (left := min(SPAN, calm(at))) >= READ:
            return at, left
        at += left + 50  # 바뀐 첫 화면이 겹쳐 보이는 때를 지나서
    return None if calm else (at, SPAN)


def talking(cue: dict, cues: list[dict]) -> bool:
    """소리의 절반 넘게 대사가 겹치는지. 무서운 목소리로 말하는 것을 우는 소리로 잘못 적었을 때 "흑흑"을 그 사람에게 붙이면 틀림이 더 커 보인다."""
    over = [min(cue["endMs"], d["endMs"]) - max(cue["startMs"], d["startMs"]) for d in cues if d["cueType"] == "dialogue"]
    return sum(max(0, ms) for ms in over) * 2 > cue["endMs"] - cue["startMs"]


def path(looks: list[int], replies: list[dict | None]) -> list[list] | None:
    """화면마다의 자리. 하나라도 답이 없거나, 보이지 않거나, 자리가 두 곳으로 갈리거나 크게 뛰면 None이다. replies에는 화면마다 같은 수의 답이 차례로 있다."""
    if any(a is None for a in replies):
        return None
    at = []
    for k in range(0, len(replies), len(replies) // len(looks)):  # 한 화면에 물은 답들
        same = replies[k : k + len(replies) // len(looks)]
        col = [sum(a["col"]["probabilities"].get(c, 0) for a in same) / len(same) for c in COL]
        if max(x + y for x, y in pairwise(col)) < GATHERED * sum(col):
            return None
        at.append(tuple(sum(v) / len(same) for v in zip(*map(place, same))))
    if min(p[0] for p in at) < SEEN or any(max(abs(a[1] - b[1]), abs(a[2] - b[2])) > WANDER for a, b in pairwise(at)):
        return None
    return [[t, round(x, 3), round(y, 3)] for t, (_, x, y) in zip(looks, at)]


def say(sound: str, clip: dict | None = None) -> dict:
    """튀어나올 글자를 고르게 한다. 소리를 함께 들려줘야 살살 닫힌 문에 "쾅!"을 붙이지 않는다."""
    return {"model": Q.SHARP, "input": [{"type": "text", "text": f'A caption that describes a sound in a Korean video: "{sound}"'}, *([clip] if clip else [])], "questions": {"word": {"type": "choice", "instructions": "Which Korean sound word fits this sound best?", "criteria": SAY}}}


def wet(photo: bytes, clip: dict | None = None) -> dict:
    """물소리에서 튀어나올 글자를 고르게 한다. 끓는 소리와 따르는 소리는 귀로만 가리기 어려워 화면도 준다."""
    lead = {"type": "text", "text": "One frame of a Korean video. At this moment the sound of water is heard."}
    return {"model": Q.SHARP, "input": [lead, {"type": "image", "data": base64.b64encode(photo).decode(), "mime_type": "image/png"}, *([clip] if clip else [])], "questions": {"word": {"type": "choice", "instructions": "What is the water doing?", "criteria": WET}}}


def splash(answers: dict | None) -> str | None:
    """고른 글자. 확률이 SURE에 못 미치거나 none이면 None이고, 글자 없이 자막만 남는다. 끓지 않는데 "보글보글"이 뜨면 듣지 못하는 사람은 틀린 줄 알 수 없다."""
    word = top(answers)
    return word if word and word != "none" and answers["word"]["probabilities"][word] >= SURE else None


def top(answers: dict | None) -> str | None:
    p = (answers or {}).get("word", {}).get("probabilities")
    return max(p, key=p.get) if p else None


def early(cues: list[dict]) -> None:
    """문 닫히는 줄을 0.5초 먼저 띄운다. 열려 있던 글자가 0.85초 뒤에 닫히므로, 소리와 같이 띄우면 덜컥하는 때가 그만큼 늦는다. 자막은 소리보다 0.5초 넘게 먼저 뜨지 않는다(sure_sfx.EARLY)"""
    for c in cues:
        at = next((w for w in c.get("words", []) if w.get("effect") == "shut"), None)
        if at and not at.get("fly"):
            c["startMs"] = max(0, c["startMs"] - 500)
            for w in c["words"]:
                w["startMs"] = c["startMs"]


def split(text: str) -> list[str]:
    """낱말로 나눈다. "개 짖는"은 함께 움직이므로 떨어지지 않는 빈칸으로 이어 한 낱말로 둔다"""
    return text.replace("개 짖는", "개\u00a0짖는").split(" ")


def dress(row: dict) -> dict:
    """정해 둔 이름의 줄에 단어와 움직임을 붙인 새 줄. 묻지 않으므로 라이브에서도 늦어지지 않는다."""
    words = [{"text": w, "startMs": row["startMs"], "endMs": row["endMs"]} for w in split(row["text"])]
    if row["text"] in KNOWN:
        effect, at = KNOWN[row["text"]]
        words[at]["effect"] = effect
    return row | {"words": words}


def flying(text: str, start: int, left: int, looks: list[int], at: list[tuple[float, float]]) -> dict:
    """튀어나올 글자 하나. at은 looks(start 뒤 ms)마다의 자리, left는 장면이 바뀔 때까지의 시간이다. path는 [startMs 뒤 ms, x, y], lastMs는 장면이 바뀌어 사라져야 하는 때다"""
    return {"text": text, "x": at[0][0], "y": at[0][1], "path": [[t, x, y] for t, (x, y) in zip(looks, at)], "startMs": start} | ({"lastMs": start + left} if left < SPAN else {})


def add_motion(track: dict, ask: Callable, shot: Callable | None = None, calm: Callable | None = None, hear: Callable | None = None, low: Callable | None = None, laugh: Callable | None = None) -> int:
    """효과음 줄에서 움직일 단어에 effect를, 화면에서 튀어나올 줄에 fly를 붙이고 움직이는 줄 수를 돌려준다.

    정해 둔 이름(FIXED)은 묻지 않고 KNOWN대로 한다. ask는 요청 여러 개를 받아 답을 같은 순서로 돌려준다(실패하면 None). shot은 시각(ms)을 받아 그때의 화면을 PNG로, calm은 그때부터 장면이 바뀔 때까지의 시간(ms)을, hear는 그때의 소리를, low는 그때 그림의 맨 아래 자리(0~1)를 준다.
    laugh는 (장면의 시작, 장면의 길이, 줄의 끝)을 받아 웃는 얼굴에 띄울 fly를 준다(laugh_spot.py). 이것이 있으면 웃음소리의 자리는 ask로 묻지 않는다.
    """
    cues = [c for c in track["cues"] if c["cueType"] == "sfx"]
    for c in cues:  # 효과음은 단어마다의 시각을 모른다. 줄의 시각을 그대로 쓴다
        c["words"] = [{"text": w, "startMs": c["startMs"], "endMs": c["endMs"]} for w in split(c["text"])]
    free = [c for c in cues if c["text"] not in FIXED]
    how = {id(c): e for c, a in zip(free, ask([question(c) for c in free])) if a and (e := choose(a))} | {id(c): KNOWN[c["text"]][0] for c in cues if c["text"] in KNOWN}
    moved = [(c, how[id(c)]) for c in cues if id(c) in how]
    many = [c for c, _ in moved if len(c["words"]) > 1 and c["text"] not in KNOWN]
    word = {id(c): top(a) for c, a in zip(many, ask([which(c) for c in many]))} | {id(c): f"w{KNOWN[c['text']][1]}" for c, _ in moved if c["text"] in KNOWN}
    done = []
    for c, e in moved:
        if at := word.get(id(c), "w0"):  # 어느 단어인지 답이 없으면 가만히 둔다
            c["words"][int(at[1:])]["effect"] = e
            done.append((c, e, c["words"][int(at[1:])]))
    fall = {id(c) for c, e, _ in done if e in DROP}
    fly = [(c, w, *when) for c, e, w in done if shot and e in FLY and c["text"] != "빗소리" and not (e in VOICE and talking(c, track["cues"])) and (when := scene(c, calm))]
    fly = [(c, w, start, left, [t for t in LOOKS[: 2 if id(c) in fall else None] if t < left]) for c, w, start, left in fly]  # 떨어지는 글자는 0.5초 뒤에 그 자리를 떠난다
    for c, w, start, left, _ in fly if laugh else []:
        if c["text"] == "웃음소리" and (got := laugh(start, left, c["endMs"])):
            w["fly"] = got
    fly = [f for f in fly if not (laugh and f[0]["text"] == "웃음소리")]
    clips = lambda c: [hear(c["startMs"]), None] if hear else [None]  # noqa: E731  소리를 함께 들려주고 한 번, 화면만 주고 한 번 묻는다
    replies = iter(ask(Later(((c, start + t, clip) for c, _, start, _, looks in fly for t in looks for clip in clips(c)), lambda c, at, clip: spot(c["text"], shot(at), clip, id(c) in fall))))
    seen, floor = [], {}
    for c, w, start, left, looks in fly:
        got = [next(replies) for _ in looks for _ in clips(c)]
        if p := path(looks, got):
            seen.append((c, w, start, left, p))
            if id(c) in fall:
                floor[id(c)] = land(got, p[-1][1], p[-1][2], low(start) if low else 1.0)
    said = {id(c): WORD.get(c["text"]) for c, *_ in seen}
    water = [(c, start) for c, _, start, *_ in seen if c["text"] == "물소리"]
    said |= {id(c): splash(a) for (c, _), a in zip(water, ask(Later(water, lambda c, at: wet(shot(at + LOOKS[0]), hear(c["startMs"]) if hear else None))))}
    free = [c for c, *_ in seen if not said[id(c)] and c["text"] != "물소리"]
    said |= {id(c): top(a) for c, a in zip(free, ask([say(c["text"], hear(c["startMs"]) if hear else None) for c in free]))}
    for c, w, start, left, p in seen:
        if text := said[id(c)]:
            w["fly"] = flying(text, start, left, [t for t, *_ in p], [tuple(at) for _, *at in p]) | ({"to": floor[id(c)]} if id(c) in floor else {})
    early(cues)
    return len(done)


def add_force(track: dict, loud: list[float]) -> int:
    """효과음 줄마다 force(0.5~1.4)를 붙이고 그 수를 준다. 화면은 이 값만큼 크게 또는 작게 움직인다. 큰 웃음과 작은 웃음은 글이 같아서 듣지 못하면 가릴 수 없다.

    loud는 0.05초마다 잰 소리의 세기(gemini.loudness)다. 영상에서 큰 편인 소리(위에서 4분의 1)와 견준다. 말이 겹친 때는 말의 크기라서 빼고 잰다. 말이 없는 때가 0.3초도 안 되면 붙이지 않는다.
    """
    import numpy as np

    size = 10 * np.log10(np.array(loud) + 1)
    heard = size[size > 30]
    if not len(heard):
        return 0
    usual, count, free = np.percentile(heard, 75), 0, np.ones(len(size), bool)
    for c in track["cues"]:
        if c["cueType"] == "dialogue":
            for w in c.get("words") or [c]:
                free[w["startMs"] // 50 : w["endMs"] // 50 + 1] = False
    for c in track["cues"]:
        c.pop("force", None)
        a, b = c["startMs"] // 50, c["endMs"] // 50
        part = size[a:b][free[a:b]]
        if c["cueType"] == "sfx" and len(part) >= 6:
            c["force"], count = round(float(np.clip(1 + (np.percentile(part, 80) - usual - 3) * 0.05, 0.5, 1.4)), 2), count + 1  # 23줄의 가운데가 3데시벨이라 그때를 1로 본다
    return count


def strip(video: Path, times: list[int]) -> bytes:
    """여러 때의 화면을 한 그림으로 이어 붙인 PNG. 시각은 앞선 것부터 준다."""
    import av

    import screen_text as S

    got = []
    with av.open(str(video)) as box:
        track = box.streams.video[0]
        track.codec_context.thread_count, track.codec_context.thread_type = 2, "AUTO"
        zero = (box.start_time or 0) / av.time_base  # 0초가 아니라 1.4초부터 시작하는 파일이 있다. 자막의 시각은 0초부터 센 것이라 더해 준다
        box.seek(int((zero + max(0, times[0] / 1000 - 1)) / track.time_base), stream=track)
        last = None
        for f in box.decode(track):
            last = f
            while len(got) < len(times) and f.time - zero >= times[len(got)] / 1000:
                got.append(S.photo(f, 640))
            if len(got) == len(times):
                break
        if not got and last is not None:
            got.append(S.photo(last, 640))
    return S.png(got + [got[0] * 0] * (len(got) > 1 and len(got) % 2))  # 두 칸씩 붙이므로 홀수면 검은 칸을 채운다


def frame(video: Path, ms: int) -> bytes:
    """그때의 화면 한 장(PNG). 너비는 960으로 줄인다."""
    import av

    import screen_text as S

    with av.open(str(video)) as box:
        track = box.streams.video[0]
        track.codec_context.thread_count, track.codec_context.thread_type = 2, "AUTO"  # 그냥 두면 코어 수만큼 켜서 램을 더 쓴다
        zero = (box.start_time or 0) / av.time_base
        box.seek(int((zero + max(0, ms / 1000 - 1)) / track.time_base), stream=track)
        for f in box.decode(track):
            if f.time - zero >= ms / 1000:
                break
        return S.png([S.photo(f, 960)])


def bottom(video: Path, ms: int) -> float:
    """그림의 맨 아래 자리. 영화처럼 위아래에 검은 띠가 있으면 띠를 뺀다. 어두운 장면을 띠로 보지 않도록 3초 안의 여섯 장에서 모두 검은 줄만 뺀다."""
    import av
    import numpy as np

    light = None
    with av.open(str(video)) as box:
        track = box.streams.video[0]
        track.codec_context.thread_count, track.codec_context.thread_type = 2, "AUTO"
        zero = (box.start_time or 0) / av.time_base
        box.seek(int((zero + max(0, ms / 1000 - 1)) / track.time_base), stream=track)
        at = ms / 1000 - 1
        for f in box.decode(track):
            if f.time - zero >= at:
                row = f.reformat(160, 180, "gray").to_ndarray().max(axis=1)
                light, at = row if light is None else np.maximum(light, row), at + 0.6
            if f.time - zero >= ms / 1000 + 2:
                break
    seen = np.nonzero(light > 24)[0] if light is not None else []
    return round((int(seen[-1]) + 1) / 180, 3) if len(seen) and seen[-1] > 126 else 1.0  # 아래 30%보다 두꺼운 띠는 없다고 본다


def changed(a, b) -> bool:
    """두 작은 흑백 그림이 다른 장면인지. 밝기가 크게 다르거나 무늬가 닮지 않으면 다른 장면이다. 어두운 영화는 두 장면의 밝기가 비슷해서 무늬도 본다."""
    import numpy as np

    if abs(a - b).mean() / (min(a.mean(), b.mean()) + 12) > CUT:
        return True
    lit = np.maximum(a, b) > 24  # 화면 둘레의 검은 띠는 뺀다. 띠는 늘 똑같아서 다른 장면도 닮아 보이게 한다
    a, b = (x[lit.any(1)][:, lit.any(0)] for x in (a, b))
    return a.size > 60 and a.std() > 1 and b.std() > 1 and np.corrcoef(a.ravel(), b.ravel())[0, 1] < ALIKE


def calm_ms(video: Path, ms: int) -> int:
    """ms부터 장면이 바뀔 때까지의 시간. SPAN 안에 바뀌지 않으면 SPAN이다. 작은 흑백 그림끼리 견준다."""
    import av

    with av.open(str(video)) as box:
        track, last = box.streams.video[0], None
        track.codec_context.thread_count, track.codec_context.thread_type = 2, "AUTO"
        zero = (box.start_time or 0) / av.time_base
        box.seek(int((zero + max(0, ms / 1000 - 1)) / track.time_base), stream=track)
        for f in box.decode(track):
            at = (f.time - zero) * 1000 - ms
            if at >= SPAN:
                break
            if at < 0:
                continue
            now = f.reformat(32, 18, "gray").to_ndarray().astype("int16")
            if last is not None and changed(last, now):
                return int(at)
            last = now
    return SPAN


class Later:
    """물을 때 하나씩 만드는 요청들. 막혀서 묻지 않을 것의 화면까지 영상에서 꺼내지 않고, 화면을 모두 램에 쌓지도 않는다"""

    def __init__(self, rows, make: Callable) -> None:
        self.rows, self.make = list(rows), make

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, i: int) -> dict:
        return self.make(*self.rows[i])


def sender(key: str, got: dict) -> Callable:
    """요청을 차례로 보내는 ask. 1분 토큰 한도를 넘지 않게 쉬고, 보낸 수와 토큰과 실패를 got에 적는다."""
    used = []

    def ask(bodies: list[dict]) -> list[dict | None]:
        out = []
        if bodies:
            Q.note(Q.SHARP, len(bodies))  # 보내기 전에 적는다. 중간에 꺼져도 오늘 쓴 횟수가 장부에 남는다
        for i in range(len(bodies)):
            if Q.A.shut():
                got["errors"].append(Q.A.SHUT)
                out.append(None)
                continue
            body = bodies[i]
            while not Q.A.ON and sum(n for at, n in used if at > time.monotonic() - 60) > Q.BUDGET - ONE:
                time.sleep(0.5)
            at = time.monotonic()
            d = Q.send(body, key, time.perf_counter() + 2 * Q.WAIT)
            reply = d.get("reply", {})
            used.append((at, reply.get("usage", {}).get("total_tokens", ONE)))
            got["asked"] += 1 + d.get("again", 0)
            got["tokens"] += used[-1][1]
            if "error" in d:
                got["errors"].append(d["error"])
            out.append(reply.get("answers"))
        return out

    return ask


def main() -> None:
    import laugh_spot as F  # 이 파일을 쓰는 모듈이라 여기서 부른다

    video, path = map(Path, sys.argv[1:3])
    if video.stem not in Q.G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    track = json.loads(path.read_text(encoding="utf-8"))
    got = {"asked": 0, "tokens": 0, "errors": []}
    send = sender(Q.G.read_key(), got)

    def ask(bodies: list[dict]) -> list:
        if bodies and not got["asked"] and (left := Q.rest()):  # 정해 둔 이름만 있으면 물을 것이 없어서 기다리지 않는다
            print(f"1분 한도 때문에 {left:.0f}초 기다림", flush=True)
            time.sleep(left)
        return send(bodies)

    begin = time.perf_counter()
    with Q.G.sound_file(video) as sound:
        # AWS를 쓸 때(CAPTION_AI=bedrock)는 웃음소리의 자리를 이 컴퓨터에서 찾는다. Claude는 소리를 듣지 못하고, 열려 있지 않아도 글자가 뜬다
        read = Q.A.ON and any(c["text"] == "웃음소리" for c in track["cues"]) and F.reader()
        # 소리도 넘기지 않는다. 넘기면 화면마다 소리를 들려주고 한 번, 화면만 주고 한 번 묻는데, 듣지 못하는 Claude에게는 같은 그림을 두 번 보내는 것이다
        hear = None if Q.A.ON else lambda ms: Q._clip(sound, max(0, ms - 300), ms + 1700)
        moved = add_motion(track, ask, lambda ms: frame(video, ms), lambda ms: calm_ms(video, ms), hear, lambda ms: bottom(video, ms), F.of_video(video, read) if read else None)
        add_force(track, Q.G.loudness(sound))
    temp = path.with_name(path.name + ".tmp")  # 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다
    temp.write_text(json.dumps(track, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)
    print(f"효과음 {sum(c['cueType'] == 'sfx' for c in track['cues'])}줄 중 {moved}줄이 움직임. 요청 {got['asked']}번, 토큰 {got['tokens']}, {time.perf_counter() - begin:.0f}초")
    for e in dict.fromkeys(got["errors"]):
        print("  실패", got["errors"].count(e), e)


if __name__ == "__main__":
    main()
