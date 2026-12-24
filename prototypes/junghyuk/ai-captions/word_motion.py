"""자막의 단어마다 시각을 붙이고, 움직일 단어 하나와 움직임을 AI가 고르게 한다.

python word_motion.py <영상> <자막.json> <단어.json>

대사와 효과음 줄에 words를 붙이고, 고른 단어 하나에 "effect"를 붙인다. 화면은 붙은 단어만 그 모양으로 움직인다.
소리 나는 것이 화면에 보이면 "fly": {"text", "x", "y"}도 붙인다. 화면은 그 자리에서 글자를 튀어나오게 한다. x와 y는 화면 전체를 1로 본 자리다.
움직임의 이름과 뜻은 임시로 모아 둔 아이디어를 참고했다. 자막의 폰트, 두께, 색은 그대로 두고 움직임만 더한다. 대부분의 줄은 가만히 둔다. 다 움직이면 읽기 어렵다.
답이 없거나 실패한 줄은 가만히 둔다. 그래서 요청이 실패해도 말이 빠지지 않는다.
효과음 만들기, 화면 자막 보기와 같은 모델을 쓰므로 그것들이 끝난 다음에 돌린다. 같이 돌리면 1분 토큰 한도를 넘는다.
"""

import base64
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

import quick_sfx as Q

# 움직임: 그 줄이 어떤 줄일 때 쓰는지. 임시 아이디어의 설명을 옮긴 것이다
TALK = {
    "strong": "an order, a refusal or a strong emphasis that is pressed hard on one word",
    "urgent": "a warning or a call to act right now, said in a hurry",
    "fear": "said by someone frightened of a danger or of something eerie",
    "far": "a long drawn-out call to someone who is leaving, or an echo",
    "sad": "said while holding back tears, in grief or in deep sorrow",
    "vanish": "it says that a person or a thing has suddenly disappeared",
    "shrink": "it says that a sound or strength is fading away little by little",
    "split": "it announces the end of a relationship or a shocking loss",
    "scream": "nothing but a long scream, written as a sound",
    "holo": "spoken by a machine: an AI, a robot or a system announcement",
    "glitch": "speech that is breaking up on a radio or a bad signal",
}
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


SURE = 0.6  # 이 이상이면 움직인다. 두 번 물어 낮은 쪽으로 본다. 고르는 줄 145개에서 9줄이 움직이고 1줄이 틀렸다
GONE, GONE_SURE = {"vanish", "shrink", "split", "scream"}, 0.8  # 말이 화면에서 사라지는 움직임은 더 확실할 때만 쓴다. 엉뚱한 줄에 쓰면 말을 못 읽는다
FLY = {"slam", "ring", "scream"}  # 소리 나는 것이 화면에 보이면 거기서 튀어나오는 움직임
SEEN, LOOK = 0.5, 300  # 보인다고 볼 확률, 소리가 시작되고 화면을 뽑는 때(ms)
ONE = 1600  # 요청 하나가 쓰는 토큰을 넉넉히 잡은 값. 글만 보내면 평균 697, 사진이 붙으면 1,388이다
COL = {"c1": "far left", "c2": "left of the middle", "c3": "middle", "c4": "right of the middle", "c5": "far right"}
ROW = {"r1": "top", "r2": "upper half", "r3": "middle", "r4": "lower half", "r5": "bottom"}
# 튀어나올 글자. "문이 거칠게 열리는 소리"처럼 흉내말이 없는 줄이 많아 여기서 고르게 한다
SAY = {
    "쾅!": "a door or a hard thing slams or is thrown open with great force",
    "쿵!": "a heavy thing falls or a deep thud",
    "덜컹!": "a door or a window rattles or jerks open",
    "철컥!": "a lock or a latch clicks",
    "똑똑": "a knock on a door",
    "따르릉": "a telephone rings",
    "딩동": "a doorbell rings",
    "삐삐삐": "an alarm or a machine beeps",
    "꺄악!": "a high scream",
    "으악!": "a low or startled scream",
}


def question(cue: dict, before: list[str], after: list[str]) -> dict:
    """줄 하나를 묻는 요청. 여럿 가운데 고르게 하지 않고, 움직임마다 "이 줄이 그런 줄인가"를 따로 묻는다."""
    near = "".join(f"\nLines {k} it: " + " / ".join(v) for k, v in (("before", before), ("after", after)) if v)
    if cue["cueType"] == "dialogue":
        lead = f'One line of speech in a Korean video, written down by speech recognition: "{cue["text"]}"{near}\nJudge this one line by itself. The other lines only show the situation. Ordinary talk, questions, explanations, thanks and short replies fit nothing.'
        asks = {k: f"{'In the line' if k in GONE - {'scream'} else 'The line is'}{',' if k in GONE - {'scream'} else ''} {v}." for k, v in TALK.items()}
    else:
        lead, asks = f'A caption that describes a sound in a Korean video: "{cue["text"]}"', {k: f"The sound is this: {v}." for k, v in NOISE.items()}
    return {"model": Q.SHARP, "input": [{"type": "text", "text": lead}], "questions": {k: {"type": "noul", "instructions": v} for k, v in asks.items()}}


def which(cue: dict, effect: str) -> dict:
    """움직임이 정해진 줄에서 움직일 단어를 고르게 하는 요청."""
    talk = cue["cueType"] == "dialogue"
    ask = f"One word of it will move on screen, because the line is {TALK[effect]}. Which word shows that the most?" if talk else "One word of it will move on screen like the sound. Which word is or imitates the sound itself?"
    kind = "One line of speech in a Korean video" if talk else "A caption that describes a sound in a Korean video"
    return {"model": Q.SHARP, "input": [{"type": "text", "text": f'{kind}: "{cue["text"]}"'}], "questions": {"word": {"type": "choice", "instructions": ask, "criteria": {f"w{i}": w for i, w in enumerate(cue["text"].split())}}}}


def choose(cue: dict, *replies: dict) -> str | None:
    """확률이 가장 높은 움직임. 답이 여럿이면 움직임마다 낮은 쪽을 쓴다. 기준에 못 미치면 None이고, 그 줄은 가만히 둔다."""
    sure = {k: min(r[k]["noul"] for r in replies) for k in replies[0]}
    best = max(sure, key=sure.get)
    return best if sure[best] >= (GONE_SURE if best in GONE and cue["cueType"] == "dialogue" else SURE) else None


def spot(sound: str, photo: bytes) -> dict:
    """소리 나는 것이 화면에 보이는지, 어디에 있는지 묻는 요청."""
    return {
        "model": Q.SHARP,
        "input": [{"type": "text", "text": f'One frame of a video. At this moment this sound is heard: "{sound}"'}, {"type": "image", "data": base64.b64encode(photo).decode(), "mime_type": "image/png"}],
        "questions": {
            "see": {"type": "noul", "instructions": "The thing or the person that makes this sound can be seen in the frame. It is false when it is outside the frame or only guessed from the sound."},
            "col": {"type": "choice", "instructions": "Where from left to right is the exact part that makes the sound?", "criteria": COL},
            "row": {"type": "choice", "instructions": "Where from top to bottom is the exact part that makes the sound?", "criteria": ROW},
        },
    }


def place(answers: dict) -> tuple[float, float, float]:
    """(보일 확률, 가로 자리, 세로 자리). 다섯 칸의 확률로 평균을 내서 칸 사이의 자리도 나온다."""
    mid = lambda p: sum((int(k[1:]) - 0.5) / 5 * v for k, v in p.items()) / sum(p.values())
    return answers["see"]["noul"], mid(answers["col"]["probabilities"]), mid(answers["row"]["probabilities"])


def say(sound: str) -> dict:
    return {"model": Q.SHARP, "input": [{"type": "text", "text": f'A caption that describes a sound in a Korean video: "{sound}"'}], "questions": {"word": {"type": "choice", "instructions": "Which Korean sound word fits this sound best?", "criteria": SAY}}}


def top(answers: dict | None) -> str | None:
    p = (answers or {}).get("word", {}).get("probabilities")
    return max(p, key=p.get) if p else None


def add_motion(track: dict, ask: Callable, shot: Callable | None = None) -> int:
    """움직일 단어에 effect를, 화면에서 튀어나올 줄에 fly를 붙이고 움직이는 줄 수를 돌려준다. add_words 다음에 부른다.

    ask는 요청 여러 개를 받아 답을 같은 순서로 돌려준다(실패하면 None). shot은 시각(ms)을 받아 그때의 화면을 PNG로 준다.
    """
    talk = [c for c in track["cues"] if c["cueType"] == "dialogue"]
    cues = [c for c in track["cues"] if c.get("words") or c["cueType"] == "sfx"]
    asks = []
    for c in cues:
        if c["cueType"] == "sfx":  # 효과음은 단어마다의 시각을 모른다. 줄의 시각을 그대로 쓴다
            c["words"] = [{"text": w, "startMs": c["startMs"], "endMs": c["endMs"]} for w in c["text"].split()]
        for w in c["words"]:
            w.pop("effect", None)
            w.pop("fly", None)
        near = [x for x in talk if x is not c]
        asks.append(question(c, [x["text"] for x in near if x["startMs"] <= c["startMs"]][-2:], [x["text"] for x in near if x["startMs"] > c["startMs"]][:1]))
    got = [(c, a) for c, a in zip(cues, ask(asks)) if a and max(x["noul"] for x in a.values()) >= SURE]
    # 앞뒤 줄을 붙이면 그 줄의 느낌이 아니라 장면의 느낌으로 답하는 줄이 있다. 움직이기로 한 대사만 그 줄 하나로 한 번 더 묻는다
    again = [(c, a) for c, a in got if c["cueType"] == "dialogue"]
    alone = {id(c): b for (c, _), b in zip(again, ask([question(c, [], []) for c, _ in again]))}
    moved = [(c, e) for c, a in got if (b := alone.get(id(c), a)) and (e := choose(c, a, b))]
    many = [(c, e) for c, e in moved if len(c["words"]) > 1]
    word = {id(c): top(a) for (c, _), a in zip(many, ask([which(c, e) for c, e in many]))}
    done = []
    for c, e in moved:
        if at := word.get(id(c), "w0"):  # 어느 단어인지 답이 없으면 가만히 둔다
            c["words"][int(at[1:])]["effect"] = e
            done.append((c, e, c["words"][int(at[1:])]))
    fly = [(c, w) for c, e, w in done if shot and c["cueType"] == "sfx" and e in FLY]
    seen = [(c, w, place(a)) for (c, w), a in zip(fly, ask([spot(c["text"], shot(c["startMs"] + LOOK)) for c, _ in fly])) if a]
    seen = [x for x in seen if x[2][0] >= SEEN]
    for (c, w, (_, x, y)), a in zip(seen, ask([say(c["text"]) for c, _, _ in seen])):
        if text := top(a):
            w["fly"] = {"text": text, "x": round(x, 3), "y": round(y, 3)}
    return len(done)


def add_words(track: dict, spoken: list[dict]) -> int:
    """대사 줄마다 words를 붙이고, 못 붙인 줄 수를 돌려준다. spoken은 transcribe.py가 저장한 단어들이다.

    줄의 시작은 첫 단어의 시작과 같다. 시작이 같고 글자가 이어지는 단어 묶음을 찾는다. 두 사람이 겹쳐 말하면 시각만으로는 섞인다.
    """
    missed = 0
    for c in track["cues"]:
        if c["cueType"] != "dialogue":
            continue
        c.pop("words", None)
        for i in (i for i, w in enumerate(spoken) if w["startMs"] == c["startMs"]):
            if words := _follow(c, spoken[i:]):
                c["words"] = words
                break
        else:
            missed += 1
    return missed


def _follow(cue: dict, spoken: list[dict]) -> list[dict] | None:
    """줄의 글을 띄어쓰기로 나눈 것마다 단어를 이어 붙여 맞춘다. "민아야"는 단어 두 개("민아", "야")다. 글자가 다르면 None"""
    out, n = [], 0
    for text in cue["text"].split():
        got, first = "", n
        while len(got) < len(text) and n < len(spoken):
            got += spoken[n]["text"].replace(" ", "")
            n += 1
        if got != text:
            return None
        # 단어의 끝은 다음 단어까지 늘어나 있거나 줄 밖으로 나간다. I3는 단어가 줄 안에 있어야 한다
        a = min(max(spoken[first]["startMs"], cue["startMs"]), cue["endMs"] - 1)
        out.append({"text": text, "startMs": a, "endMs": min(max(spoken[n - 1]["endMs"], a + 1), cue["endMs"])})
    return out


def frame(video: Path, ms: int) -> bytes:
    """그때의 화면 한 장(PNG). 너비는 960으로 줄인다."""
    import av

    import screen_text as S

    with av.open(str(video)) as box:
        track = box.streams.video[0]
        track.codec_context.thread_count, track.codec_context.thread_type = 2, "AUTO"  # 그냥 두면 코어 수만큼 켜서 램을 더 쓴다
        box.seek(int(max(0, ms / 1000 - 1) / track.time_base), stream=track)
        for f in box.decode(track):
            if f.time >= ms / 1000:
                break
        return S.png([f.reformat(960, 960 * f.height // f.width // 2 * 2, "rgb24").to_ndarray()])


def sender(key: str, got: dict) -> Callable:
    """요청을 차례로 보내는 ask. 1분 토큰 한도를 넘지 않게 쉬고, 보낸 수와 토큰과 실패를 got에 적는다."""
    used = []

    def ask(bodies: list[dict]) -> list[dict | None]:
        out = []
        if bodies:
            Q.note(Q.SHARP, len(bodies))  # 보내기 전에 적는다. 중간에 꺼져도 오늘 쓴 횟수가 장부에 남는다
        for body in bodies:
            while sum(n for at, n in used if at > time.monotonic() - 60) > Q.BUDGET - ONE:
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
    video, path, spoken = map(Path, sys.argv[1:4])
    if video.stem not in Q.G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    begin, track = time.perf_counter(), json.loads(path.read_text(encoding="utf-8"))
    missed = add_words(track, json.loads(spoken.read_text(encoding="utf-8")))
    got = {"asked": 0, "tokens": 0, "errors": []}
    moved = add_motion(track, sender(Q.G.read_key(), got), lambda ms: frame(video, ms))
    temp = path.with_name(path.name + ".tmp")  # 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다
    temp.write_text(json.dumps(track, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)
    print(f"{len(track['cues'])}줄 중 {moved}줄이 움직임. 단어 시각을 못 붙인 줄 {missed}. 요청 {got['asked']}번, 토큰 {got['tokens']}, {time.perf_counter() - begin:.0f}초")
    for e in dict.fromkeys(got["errors"]):
        print("  실패", got["errors"].count(e), e)


if __name__ == "__main__":
    main()
