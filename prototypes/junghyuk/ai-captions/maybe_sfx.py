"""소리 모델이 조금이라도 의심한 소리를 AI에게 소리와 화면으로 물어, 자막에 빠진 효과음을 더한다. 이미 있는 줄은 고치지 않는다.

python maybe_sfx.py <영상> <자막.json> [분류]

왜: sure_sfx.py는 크게 확신한 소리만 낸다. 기준을 낮추면 틀린 줄이 는다. 그래서 낮은 기준으로는 의심되는 곳만 모으고, 맞는지는 화면까지 보는 AI가 정한다.
sure_sfx.py가 자막 옆에 남긴 후보 파일을 읽고 지운다. 파일이 없거나 답을 못 받으면 그만큼 자막이 그대로다.
알림음, 물소리, 문소리는 따로 모은다. 다른 소리와 한 후보로 묶이면 엉뚱한 소리를 묻게 되기 때문이다(승강기 띵동과 기침이 묶여 "기침"이라고 답했다). 알림음은 SIGNAL의 이름으로 따로 묻는다.
시험 (2026-12-29, 결과.md): 새 장면 44곳에서 소리가 있는 10곳 중 6곳을 맞혔고, 없는 9곳에서는 하나도 내지 않았다. 아래 글과 WIN을 바꾸면 다시 재야 한다.
"""

import base64
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import quick_sfx as Q
import sure_sfx as S

DOUBT = 0.1  # 소리 모델의 점수가 이만큼만 넘어도 후보다
JOIN, SHORT = 25, 5  # 1초 안에 다시 넘으면 한 자리로 보고, 0.2초보다 짧으면 버린다
LONG = 8000  # 한 후보에서 듣는 가장 긴 시간(ms)
FAINT = 0.05  # 알림음, 물, 문의 후보 기준. 도어록, 통화 연결음, 술 따르는 소리는 0.05~0.11이라 DOUBT로는 묻지도 못했다 (2026-12-30)
NEAR = 1000  # 이미 있는 효과음과 이만큼(ms) 가까우면 묻지 않는다
WIN = 0.8  # AI가 이 확률 이상으로 답한 이름만 낸다
CLEAR = 0.6  # 알림음, 물소리, 문소리의 기준. 예전 영상 75곳에서 장면에 없는 것은 알림음 0.55, 물 0.21을 넘지 않았다 (2026-12-29). 문은 83편의 73곳에서 진짜 21곳 중 17곳, 아닌 30곳 중 2곳이 넘었다 (2026-12-30)
ASKED = ("laugh", "scream", "clap", "cry", "door", "siren", "cheer", *S.GROUPS[S.GROUPS.index("break") :])  # 숨소리와 노크는 후보로 모으지 않는다
FAMILY = {"signal": ("phone", "alarm", "toll", "ding"), "water": ("flow", "wet", "rain"), "door": ("door",)}  # 따로 모으는 갈래. 나머지는 "other" 하나로 모은다
SKIP = {"wave", "music"}  # 사건이 아니라 배경이다. 비도 배경이지만 화면까지 보고 맞다고 할 때는 낸다
TOKENS, TOGETHER = 6500, 5  # 요청 하나의 토큰(잰 값 6,110), 함께 보내는 수
WIDTH = 960  # 보내는 사진의 너비
STOP = 420  # 이 시간(초)이 지나면 더 묻지 않는다. caption_job.py는 한 단계를 600초까지 기다리고, 넘으면 받은 답까지 버린다

# 고를 이름: (자막 글, 구글에 주는 뜻). 자막 글이 None이면 내지 않는다
NAMES = {
    "laugh": ("웃음소리", "one or more people laughing or giggling"), "cry": ("흐느끼는 소리", "a person sobbing, weeping or crying in sadness or pain"), "baby": ("아기 울음소리", "a baby crying"),
    "scream": ("비명", "a person screaming in fear, pain or shock"), "cheer": ("환호 소리", "a person or a crowd shouting loudly with joy or excitement"), "wow": ("감탄", "a short exclamation of surprise or admiration"),
    "clap": ("박수 소리", "people clapping hands"), "door": ("문소리", "a door opening, closing or rattling"), "knock": ("노크 소리", "knocking"), "siren": ("사이렌 소리", "a siren"), "horn": ("경적 소리", "a car horn"),
    "dog": ("개 짖는 소리", "a dog"), "cat": ("고양이 소리", "a cat"), "break": ("깨지는 소리", "glass or an object breaking"), "boom": ("폭발음이나 총소리", "an explosion or gunshots"), "thunder": ("천둥소리", "thunder"),
    "phone": ("전화벨이나 초인종", "a phone ringing or a doorbell"), "alarm": ("알람 소리", "an alarm or a warning beep"), "bell": ("종소리", "a bell"), "cough": ("기침 소리", "a cough or a sneeze"),
    "fire": ("불타는 소리", "fire burning or crackling"), "water": ("물소리", "water pouring, running or splashing"), "talk": (None, "only ordinary talking, narration or singing"),
    "music": (None, "only music or a sound effect added by the editor"), "quiet": (None, "nothing worth telling a deaf viewer, such as faint noise, rustling, clicking or breathing"),
}  # fmt: skip
# 알림음에 묻는 이름. 편집으로 넣은 소리와 음악은 내지 않는다
SIGNAL = {
    "doorbell": ("띵동", "a doorbell or an elevator arrival chime, usually two notes like ding-dong"),
    "ding": ("띵", "a short ding of a message, a computer, an appliance or a counter bell that belongs to the story, so the people in the video could hear or cause it"),
    "phone": ("전화 소리", "a phone ringing or vibrating, or the ringing tone heard while calling someone"), "alarm": ("알람 소리", "an alarm clock, a warning alarm or a fire alarm"),
    "beep": ("삐 소리", "a beep from a machine, a door lock or a medical device in the scene"),
    "added": (None, "a chime, ding, beep or bell added by the editor for a title, logo, caption, scene change, joke or subscribe button, or a video game's own menu sound"),
    "music": (None, "music, a melody or an instrument"), "other": (None, "another sound such as a voice, an animal, an object or noise, or nothing clear"),
}  # fmt: skip
LEAD = "A short piece of a Korean video: its sound, then five frames in order (3 seconds before the sound, three during it, 3 seconds after it). The sound has one extra second at each end. Judge by the sound and the frames together."
ASK = "What is the main non-speech sound in the middle of this piece? Laughing, sobbing, screaming and cheering sound alike, so use the faces, the mood and the situation in the frames to tell them apart. The one making the sound may be outside the frame."
ASK_SIGNAL = "A sound detector heard something like a bell, a ding, a beep or a phone in the middle of this piece. What is it? Use the frames to decide whether it belongs to the scene or was added in editing."


def photo(video: Path, ms: int, crop: list[int]) -> bytes:
    """그 순간의 화면에서 위아래 검은 띠를 잘라 PNG로 만든다. 띠에 박힌 제목이 답을 알려 주지 않게 한다."""
    import av
    import numpy as np

    with av.open(str(video)) as f:
        s = f.streams.video[0]
        zero = (f.start_time or 0) / av.time_base  # 0초부터 시작하지 않는 파일이 있다
        f.seek(int((zero + max(0, ms / 1000 - 1)) / s.time_base), stream=s)
        for frame in f.decode(s):
            if (frame.time - zero) * 1000 >= ms:
                break
    cut = np.ascontiguousarray(frame.to_ndarray(format="rgb24")[crop[0] : crop[1]])
    small = av.VideoFrame.from_ndarray(cut, format="rgb24").reformat(WIDTH, round(cut.shape[0] * WIDTH / cut.shape[1]))
    png = av.CodecContext.create("png", "w")
    png.width, png.height, png.pix_fmt, png.time_base = small.width, small.height, "rgb24", 1
    return b"".join(bytes(p) for p in png.encode(small) + png.encode(None))


def side(path: Path) -> Path:
    """자막 파일 옆에 두는 후보 파일. sure_sfx.py가 쓰고 이 프로그램이 읽는다"""
    return path.with_name(path.name + ".maybe")


def doubts(p) -> list[dict]:
    """점수 → 후보마다 {startMs, endMs, score, last, family}. 예: 개가 0.12인 칸 100~119 → 4.0~4.8초, 0.12, other"""
    import numpy as np

    has, rows = {g: p[:, i] for i, g in enumerate(S.GROUPS[: p.shape[1]]) if g in ASKED and g not in SKIP}, []
    apart = {g for names in FAMILY.values() for g in names}
    for family, names in {"other": [g for g in has if g not in apart], **FAMILY}.items():
        use = [has[g] for g in names if g in has]
        if not use:
            continue  # 칸이 적은 옛 모델 파일
        top = np.max(use, axis=0)
        on = np.flatnonzero(top >= (DOUBT if family == "other" else FAINT))
        for r in np.split(on, np.flatnonzero(np.diff(on) > JOIN) + 1):
            if len(r) >= (1 if family == "door" else SHORT):  # 문이 닫히는 소리는 0.1초 남짓이라 짧아도 묻는다
                a, score = int(r[0]) * S.CELL, round(float(top[r].max()), 2)
                rain = family == "water" and "rain" in has and float(has["rain"][r].max()) >= float(top[r].max())
                rows.append({"startMs": a, "endMs": min(int(r[-1] + 1) * S.CELL, a + LONG), "score": score, "last": int(r[-1] + 1) * S.CELL, "family": family} | ({"rain": True} if rain else {}))
    return sorted(rows, key=lambda r: r["startMs"])


def missing(rows: list[dict], cues: list[dict]) -> list[dict]:
    """이미 있는 효과음과 가깝지 않은 후보. 점수가 높은 것부터 묻는다. 짧은 물소리는 다른 효과음과 가까워도 묻고(beside), 이미 물소리가 있을 때만 뺀다"""
    old = [c for c in cues if c["cueType"] == "sfx"]

    out = []
    for r in rows:
        near = [c for c in old if c["startMs"] < r["last"] + NEAR and r["startMs"] - NEAR < c["endMs"]]
        short = r.get("family") == "water" and not r.get("rain") and r["last"] - r["startMs"] <= S.SPLASH
        if not near:
            out.append(r)
        elif short and all(c["text"] != "물소리" for c in near):
            out.append(r | {"beside": True})  # 물이라는 답만 쓴다. 다른 소리는 이미 있는 줄이 알려 준다
    return sorted(out, key=lambda r: -r["score"])


def body(sound: dict, photos: list[bytes], family: str = "other") -> dict:
    ask, names = (ASK_SIGNAL, SIGNAL) if family == "signal" else (ASK, NAMES)
    parts = [{"type": "text", "text": LEAD}, sound] + [{"type": "image", "data": base64.b64encode(b).decode(), "mime_type": "image/png"} for b in photos]
    return {"model": Q.SHARP, "input": parts, "questions": {"name": {"type": "choice", "instructions": ask, "criteria": {k: v[1] for k, v in names.items()}}}}


def pick(answers: dict | None, family: str = "other") -> tuple[str, float] | None:
    """답 → (이름, 확률). 낼 이름이 아니거나 WIN(알림음, 물, 문은 CLEAR)에 못 미치면 None

    알림음은 띵, 띵동, 전화가 서로 비슷해 확률이 갈리므로, 장면에서 난 이름들의 확률을 더해 견준다. 예: 전화 0.4, 띵 0.3, 편집 0.3 → 0.7이라 "전화 소리"
    """
    odds = ((answers or {}).get("name") or {}).get("probabilities") or {}
    if family == "signal":
        real = {k: x for k, x in odds.items() if k in SIGNAL and SIGNAL[k][0]}
        return (max(real, key=real.get), sum(real.values())) if sum(real.values()) >= CLEAR else None
    best = max(odds, key=odds.get, default=None)
    if family == best and best in ("water", "door"):
        return (best, odds[best]) if odds[best] >= CLEAR else None
    if family == "door" and best != "knock":
        return None  # 이렇게 짧고 약한 소리는 문으로만 재 봤다. 웃음 같은 다른 이름은 쓰지 않는다
    return (best, odds[best]) if best in NAMES and NAMES[best][0] and odds[best] >= WIN else None


def add(cues: list[dict], found: list[tuple[dict, str]], rule: Q.Rule) -> list[dict]:
    """맞다고 한 후보를 줄로 만들어 더하고 번호를 다시 매긴다. 불, 비, 긴 물소리는 sure_sfx.py처럼 다른 효과음이 가까이 없을 때만 띄운다"""
    rows = []
    for r, name in found:
        text = (SIGNAL if r.get("family") == "signal" else NAMES)[name][0]
        if name == "water" and r.get("rain"):
            text = "빗소리"
        if name == "boom" and not rule.bang:
            continue
        group = {"baby": "cry", "water": "flow"}.get(name) or S.KNOWN.get(text, name)
        rows.append({"group": group, "text": text, "heard": [r["startMs"], r["endMs"]], "last": r.get("last", r["endMs"]), "rain": bool(r.get("rain")), "sure": r.get("score", 0), "startMs": r["startMs"], "endMs": max(r["endMs"], r["startMs"] + (S.SHARD if name == "break" else Q.LEAST))})
    old = [c for c in cues if c["cueType"] == "sfx"]
    events = S.fresh([], [r for r in rows if r["group"] not in S.SCENE])  # 갈래를 따로 물어 같은 때에 두 이름이 나오면 더 크게 들은 것만 남긴다
    rows = sorted(events + S.scene(old + events, [r for r in rows if r["group"] in S.SCENE]), key=lambda r: r["startMs"])
    same = {"version": 1, "layer": 0, "cueType": "sfx", "speaker": None, "style": "default"}
    for r in Q.cards([r | {"important": True} if Q.important(r) else r for r in rows], rule):
        cues.append(same | {k: r[k] for k in ("startMs", "endMs", "text", "important") if k in r})
        if r["group"] in S.HEARD:
            cues[-1]["heard"] = [[r["heard"][0], min(r["heard"][1], r["endMs"])]]
    cues.sort(key=lambda c: c["startMs"])
    for i, c in enumerate(cues, 1):
        c["id"] = i
    return rows


def ask_all(bodies, key: str, until: float) -> tuple[list, list[str]]:
    """후보마다 묻는다. 1분 토큰 한도를 넘지 않게 쉬고, until이 지나면 남은 것은 묻지 않는다. bodies는 요청을 만드는 함수들이다"""
    lock, used, errors = threading.Lock(), [], []

    def one(make):
        while True:
            now = time.perf_counter()
            if now > until:
                errors.append("시간이 다 되어 묻지 않음")
                return None
            with lock:
                used[:] = [t for t in used if now - t < 62]
                if (len(used) + 1) * TOKENS <= Q.BUDGET:
                    used.append(now)
                    break
            time.sleep(0.5)
        try:
            q = make()
        except Exception as e:  # noqa: BLE001  화면 한 곳을 못 읽어도 나머지는 묻는다
            errors.append(f"화면을 읽지 못함: {type(e).__name__}")
            return None
        Q.note(Q.SHARP, 1)
        d = Q.send(q, key, time.perf_counter() + 2 * Q.WAIT)
        if "error" in d:
            errors.append(d["error"])
        return d.get("reply", {}).get("answers")

    with ThreadPoolExecutor(TOGETHER) as pool:
        return list(pool.map(one, bodies)), errors


def main() -> None:
    video, path = map(Path, sys.argv[1:3])
    category = sys.argv[3] if len(sys.argv) > 3 else None
    rule, note = Q.rule_of(category), side(path)
    if not note.exists():
        return print("후보가 없음")
    if video.stem not in Q.G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    track, rows = json.loads(path.read_text(encoding="utf-8")), json.loads(note.read_text(encoding="utf-8"))
    note.unlink()
    rows = missing(rows, track["cues"])
    if not rows or not rule.sounds:
        return print("물을 후보가 없음")
    begin = time.perf_counter()
    time.sleep(Q.rest())  # 앞 단계가 쓴 1분 한도가 비워질 때까지
    with Q.G.sound_file(video) as sound:

        def maker(r: dict):
            a, b = r["startMs"], r["endMs"]
            at = (a - 3000, a + (b - a) * 0.15, a + (b - a) * 0.5, a + (b - a) * 0.85, b + 3000)
            return lambda: body(Q._clip(sound, max(0, a - 1000), b + 1000), [photo(video, max(0, int(t)), [0, 4000]) for t in at], r.get("family", "other"))

        answers, errors = ask_all([maker(r) for r in rows], Q.G.read_key(), begin + STOP)
    found = [(r, got[0]) for r, a in zip(rows, answers) if (got := pick(a, r.get("family", "other"))) and (got[0] == "water" or not r.get("beside"))]
    new = add(track["cues"], found, rule)
    S.brief(track["cues"], category)
    temp = path.with_name(path.name + ".tmp")  # 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다
    temp.write_text(json.dumps(track, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)
    print(f"후보 {len(rows)}곳 중 {len(new)}줄 더함({time.perf_counter() - begin:.0f}초):", ", ".join(f"{r['startMs'] / 1000:.1f}초 {r['text']}" for r in new))
    for e in dict.fromkeys(errors):
        print("  실패", errors.count(e), e)


if __name__ == "__main__":
    main()
