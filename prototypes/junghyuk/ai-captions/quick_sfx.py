"""효과음 자막을 빨리 만든다. 느린 모델 하나 대신 빠른 모델에게 세 번 나눠 묻는다.

python quick_sfx.py <영상 또는 .pcm> --plan     보내지 않고 칸과 요청 수만 센다
python quick_sfx.py <영상 또는 .pcm>            모두 보내고 시간을 잰다

1단계: 영상 전체를 짧은 칸으로 나눠, 소리마다 어느 칸에서 났는지 확률을 받는다. 놓치는 것이 없게 후보를 많이 남긴다.
2단계: 후보마다 그 칸만 따로 들려주고 "이 소리가 나는가"를 예/아니오로 묻는다. 맞는 후보와 틀린 후보를 가장 잘 가르는 단계다.
3단계: 남은 후보만 앞뒤를 더 들려주고 어떤 자막이 맞는지, 몇 초에 시작하는지 묻는다.
정하기: 2단계와 3단계의 확률에 얌넷 점수의 절반을 더해 SURE를 넘고, 같은 순간에 더 센 후보가 없으면 자막으로 낸다.

이 모델들은 글을 쓰지 않고 보기마다 확률만 준다. 그래서 자막 글은 아래 NAMES에 적힌 것만 나오고, 모델이 지어낸 글은 나올 수 없다.
기준값은 드라마 한 편으로 정한 임시값이다. 잰 값은 README.md에 있다.
"""

import argparse
import base64
import http.client
import io
import json
import random
import ssl
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
import gemini as G  # noqa: E402
import name_sfx as N  # noqa: E402

HOST, PATH = "generativelanguage.googleapis.com", "/v1beta/decisions"
TRUST = ssl.create_default_context()  # 연결마다 인증서 목록을 새로 읽으면 한 단계에 0.15초가 더 든다
WIDE, SHARP = "gemini-decision-1", "gemini-decision-2"  # 무료 한도가 모델마다 따로다. 1단계는 WIDE, 2단계와 3단계는 더 잘 가르는 SHARP가 한다
OUT = G.DATA / "quick"
TOTAL, WAIT = 25, 8  # 전체를 끝낼 시간과 한 번 기다리는 시간(초). 자막 전체가 30초를 넘지 않게 하기 위함이다
SHORT, LONG = 1.5, 4.0  # 1단계 한 칸의 길이(초). 시작 시각은 3단계에서 다시 정한다
PACK, PACK2, PACK3 = 8, 8, 3  # 요청 하나에 넣는 칸 수 (1, 2, 3단계). 2단계를 4로 두면 비슷한 요청이 26개라 자주 거절되고, 자막이 2~4초 늦어진다
SILENT = -60  # 가장 큰 곳도 이보다 작은 칸은 묻지 않는다 (dBFS)
BUDGET = 48000  # 무료 한도는 모델마다 1분에 토큰 50,000개다 (구글이 거절하며 알려 준 값, 2026-12-23)
ROOM = 380  # 2단계로 넘기는 후보 수. 후보 하나에 토큰 91개라 34,600개를 쓴다
LAST, COST = 36, 360  # 3단계로 넘기는 후보 수와 후보 하나의 토큰
FLOOR = 0.13  # 1단계 점수가 이보다 낮으면 자리가 남아도 묻지 않는다. 드라마에서 380째 후보의 점수와 비슷하다
HELP = 0.3  # 1단계 순위를 매길 때 얌넷 점수에 곱해 더하는 값
NEAR = 300  # 2단계에서 칸 앞뒤로 더 들려주는 시간(ms). 넓히면 옆 칸의 소리에도 예라고 한다
SURE = 1.7  # 2단계 확률 + 3단계 확률 + 얌넷 점수의 절반이 이 이상이면 자막으로 낸다
AROUND = 1000  # 3단계에서 칸 앞뒤로 더 들려주는 시간(ms). 1단계는 소리를 옆 칸에 적기도 한다
STEP = 500  # 시작 시각을 고르는 간격(ms)
APART = 600  # 시작이 이보다 가까운 자막은 확률이 높은 하나만 낸다(ms). 한 순간에 여러 줄은 읽을 수 없다
SQUEEZE = threading.Semaphore(4)  # MP3를 한꺼번에 만드는 수. 17개를 같이 만들면 램이 119MB까지 오른다
MP3 = 64000  # 보내는 소리의 크기(1초에 비트 수). 원래는 256,000이다
LEAST = 1000  # 자막 한 줄이 떠 있는 가장 짧은 시간(ms)

# 1단계에서 고르는 이름: (모델에게 보이는 설명, [(3단계에서 고르는 것, 자막 글, 팀 이름표의 묶음)])
NAMES: dict[str, tuple[str, list[tuple[str, str, str]]]] = {
    "scream": ("a scream or shriek", [("a scream", "비명", "scream")]),
    "laugh": ("laughter", [("laughter", "웃음소리", "laugh")]),
    "cry": ("crying or sobbing", [("crying or sobbing", "흐느끼는 소리", "cry"), ("a baby crying", "아기 울음소리", "cry")]),
    # "헉"은 아주 빠르게 들이켤 때만 맞는 말인데 이 모델은 빠르기를 가리지 못한다. 사람이 들은 두 곳 모두 "헉"이 아니었다
    "body": ("a gasp, sigh, cough, groan or heartbeat", [
        ("a sharp gasp", "숨소리", "body"), ("a deep sigh", "한숨", "body"), ("a cough", "기침 소리", "body"), ("a sneeze", "재채기 소리", "body"),
        ("a groan", "신음 소리", "body"), ("a heartbeat", "심장 뛰는 소리", "body"), ("panting", "거친 숨소리", "body"),
    ]),
    "steps": ("footsteps", [("walking", "발소리", "steps"), ("running", "뛰는 발소리", "steps")]),
    "crowd": ("clapping, cheering or a crowd", [("clapping", "박수 소리", "clap"), ("cheering", "환호 소리", "clap"), ("a murmuring crowd", "사람들 웅성거리는 소리", "crowd")]),
    "door": ("a door, lock or drawer", [
        ("a door opening", "문 여는 소리", "door"), ("a door closing", "문 닫히는 소리", "door"), ("a door slamming or bursting open", "문이 쾅 하는 소리", "door"),
        ("a lock or latch", "문 잠그는 소리", "door"), ("a door handle rattling", "문을 덜컹거리는 소리", "door"), ("a drawer", "서랍 여닫는 소리", "door"),
    ]),
    "knock": ("knocking or tapping", [("knocking on a door", "노크 소리", "knock"), ("tapping", "톡톡 두드리는 소리", "knock"), ("keyboard typing", "키보드 치는 소리", "typing")]),
    "bang": ("a boom, thud or impact", [
        ("a dramatic boom sound effect", "쿵 하고 울리는 효과음", "bang"), ("a thud or something falling", "쿵 소리", "bang"), ("an explosion or gunshot", "폭발음", "bang"), ("thunder", "천둥소리", "thunder"),
    ]),
    "break": ("something breaking", [("glass or an object breaking", "깨지는 소리", "break")]),
    "object": ("a click, clink or an object handled", [
        ("a switch or button click", "딸깍 소리", "object"), ("an object put down or dropped", "물건 놓는 소리", "object"), ("a metallic clink", "쨍그랑 부딪치는 소리", "object"),
    ]),
    "rub": ("rustling, scraping or creaking", [("a bag or paper rustling", "부스럭거리는 소리", "rub"), ("clothes rustling", "옷 스치는 소리", "rub"), ("scraping or dragging", "끄는 소리", "rub"), ("creaking", "삐걱거리는 소리", "rub")]),
    "rumble": ("a low ominous hum or drone", [("an ominous hum or riser added for tension", "낮게 깔리는 긴장 효과음", "rumble"), ("a real low rumble", "낮게 울리는 소리", "rumble")]),
    # 드문 소리는 한 질문으로 묶어 토큰을 아낀다. 어느 것인지는 3단계에서 고른다
    "signal": ("a bell, beep, alarm, whistle, phone or ticking", [
        ("a doorbell", "초인종 소리", "bell"), ("a bell, chime or ding", "띵 하는 종소리", "bell"), ("a beep", "삐 소리", "alarm"), ("an alarm", "알람 소리", "alarm"), ("a siren", "사이렌 소리", "siren"),
        ("a referee whistle", "호루라기 소리", "whistle"), ("a person whistling", "휘파람 소리", "whistle"), ("a phone ringing or vibrating", "전화 소리", "phone"), ("a ticking clock", "시계 초침 소리", "clock"),
    ]),
    "machine": ("a vehicle, machine or electronic noise", [
        ("a car or motorcycle", "차 소리", "vehicle"), ("a horn", "경적 소리", "horn"), ("a train", "기차 소리", "train"), ("an aircraft", "비행기 소리", "aircraft"), ("a boat", "배 소리", "boat"),
        ("a motor or machine", "기계 소리", "machine"), ("electronic static or glitch", "지지직 소리", "machine"),
    ]),
    "nature": ("wind, water, fire or an animal", [
        ("wind", "바람 소리", "wind"), ("rain", "빗소리", "water"), ("running water or a splash", "물소리", "water"), ("waves", "파도 소리", "water"), ("frying or boiling", "지글지글 끓는 소리", "cook"),
        ("fire crackling", "불타는 소리", "fire"), ("a dog", "개 짖는 소리", "animal"), ("a cat", "고양이 소리", "animal"), ("a bird", "새 소리", "bird"), ("an insect", "벌레 소리", "insect"), ("another animal", "동물 소리", "animal"),
    ]),
}  # fmt: skip
NONE = "none"


def cut(loud: list[float]) -> list[tuple[int, int]]:
    """0.05초마다 잰 세기에서 가장 조용한 곳을 골라 SHORT~LONG초로 자른다. 소리가 없는 칸은 뺀다."""
    out, a, low, high = [], 0, int(SHORT * 20), int(LONG * 20)
    while a < len(loud):
        b = min(range(a + low, a + high), key=loud.__getitem__) if len(loud) - a > high else len(loud)
        if max(loud[a:b]) > 32768**2 * 10 ** (SILENT / 10):
            out.append((a * 50, b * 50))
        a = b
    return out


def _clip(sound: Path, a: int, b: int) -> dict:
    """a~b(ms)의 소리를 MP3로. 그대로 보내면 올리는 데 시간이 다 간다 (드라마 한 편에 36MB → 9MB)."""
    import av  # 여는 데 0.1초가 걸려, 보내지 않는 --plan에서는 열지 않는다

    out, end = io.BytesIO(), b * G.SR // 1000
    with SQUEEZE, sound.open("rb") as pcm, av.open(out, "w", format="mp3") as f:
        track = f.add_stream("libmp3lame", rate=G.SR, layout="mono", format="s16p", bit_rate=MP3)
        pcm.seek(a * G.SR // 1000 * 2)
        while part := pcm.read(min(G.SR, end - pcm.tell() // 2) * 2):  # 1초씩 읽어야 램을 덜 쓴다
            frame = av.AudioFrame(format="s16p", layout="mono", samples=len(part) // 2)
            frame.sample_rate = G.SR
            frame.planes[0].update(part.ljust(frame.planes[0].buffer_size, b"\0"))
            f.mux(track.encode(frame))
        f.mux(track.encode(None))
    return {"type": "audio", "data": base64.b64encode(out.getvalue()).decode(), "mime_type": "audio/mp3"}


def first(sound: Path, slots: list[tuple[int, int]]) -> dict:
    """1단계 요청 하나. 이어진 소리를 통째로 들려주고 소리마다 어느 칸에서 났는지 묻는다.

    칸의 시각은 앞에 한 번만 적는다. 보기마다 되풀이하면 토큰이 두 배를 넘어 1분 한도에 걸린다.
    """
    start = slots[0][0]
    times = "\n".join(f"c{n}: {(a - start) / 1000:.1f}-{(b - start) / 1000:.1f} s" for n, (a, b) in enumerate(slots, 1))
    spots = {NONE: ""} | {f"c{n}": "" for n in range(1, len(slots) + 1)}
    return {
        "model": WIDE,
        "input": [{"type": "text", "text": f"A recording from a video, in parts:\n{times}\n{NONE}: not heard\n"}, _clip(sound, start, slots[-1][1])],
        "questions": {k: {"type": "choice", "instructions": f"Which part has {what}?", "criteria": spots} for k, (what, _) in NAMES.items()},
    }  # fmt: skip


def by_slot(packs: list[list[tuple[int, int]]], replies: list[dict]) -> list[dict]:
    """소리마다 받은 답을 칸마다 {이름: 확률}로 뒤집는다. 실패한 요청의 칸은 빈 dict"""
    return [{k: a["probabilities"][f"c{n}"] for k, a in r["reply"]["answers"].items()} if "reply" in r else {} for p, r in zip(packs, replies) for n in range(1, len(p) + 1)]


def pick(slots: list[tuple[int, int]], stage: list[dict], yam: dict, room: int) -> list[list[dict]]:
    """1단계 확률에 얌넷 점수를 조금 더해, 높은 후보 room개를 골라 칸마다 묶는다."""
    every = []
    for (a, b), got in zip(slots, stage):
        for kind, p in got.items():
            p += HELP * max(heard_by(yam, g, a, b) or 0 for g in {g for _, _, g in NAMES[kind][1]})
            if p >= FLOOR:
                every.append({"kind": kind, "p": p, "startMs": a, "endMs": b, "from": max(0, a - AROUND), "to": b + AROUND})
    return by_place(sorted(every, key=lambda w: (-w["p"], w["startMs"], w["kind"]))[:room])


def by_place(wants: list[dict]) -> list[list[dict]]:
    """같은 칸의 후보를 묶어 시각 순서로. 소리는 묶음마다 한 번만 보낸다."""
    places: dict[int, list[dict]] = {}
    for w in sorted(wants, key=lambda w: w["startMs"]):
        places.setdefault(w["startMs"], []).append(w)
    return list(places.values())


def second(sound: Path, places: list[list[dict]]) -> dict:
    """2단계 요청 하나. 칸마다 따로 들려주고 후보마다 그 소리가 나는지 예/아니오로 묻는다."""
    parts, asks = [{"type": "text", "text": "Short recordings cut from a video. Speech and background music may be present."}], {}
    for n, wants in enumerate(places, 1):
        parts += [{"type": "text", "text": f"\nRecording {n}:"}, _clip(sound, max(0, wants[0]["startMs"] - NEAR), wants[0]["endMs"] + NEAR)]
        for kind in (w["kind"] for w in wants):
            asks[f"{kind}{n}"] = {"type": "noul", "instructions": f"Recording {n} has the sound effect of {NAMES[kind][0]}, not just speech, breathing or music."}
    return {"model": SHARP, "input": parts, "questions": asks}


def third(sound: Path, places: list[list[dict]]) -> dict:
    """3단계 요청 하나. 칸마다 앞뒤를 더 붙여 들려주고, 후보마다 어떤 자막이 맞는지와 언제 시작하는지 묻는다."""
    parts, asks = [{"type": "text", "text": f"Short recordings cut from a video. Answer {NONE} when there is only speech, breathing between words, music or room noise."}], {}
    for n, wants in enumerate(places, 1):
        a, b = wants[0]["from"], wants[0]["to"]
        parts += [{"type": "text", "text": f"\nRecording {n}:"}, _clip(sound, a, b)]
        for kind in (w["kind"] for w in wants):
            what, names = NAMES[kind]
            asks[f"{kind}{n}"] = {
                "type": "choice", "instructions": f"Is {what} really audible in recording {n} as a distinct sound effect? Which one?",
                "criteria": {f"o{i}": text for i, (text, _, _) in enumerate(names)} | {NONE: "not audible"},
            }  # fmt: skip
            asks[f"{kind}{n}t"] = {"type": "choice", "instructions": f"Start of {what} in recording {n}, in seconds?", "criteria": {f"{t / 1000:.1f}": "" for t in range(0, b - a, STEP)}}
    return {"model": SHARP, "input": parts, "questions": asks}


def send(body: dict, key: str, until: float) -> dict:
    """{"reply"} 또는 {"error"}. 끝내 실패하면 그 부분만 자막이 빠진다. again은 거절된 횟수다. 거절돼도 토큰은 쓴 것으로 친다.

    연결이 끊기거나 서버가 붐비면 한 번, 비슷한 요청이 몰렸다고 거절하면 두 번까지 다시 보낸다.
    """
    out, failed, again = {"error": "시간이 다 됨"}, 0, 0
    while failed < 2 and again < 3:
        left = until - time.perf_counter()
        if left < 1:
            break
        size, chunks = G.pieces(body)
        line = http.client.HTTPSConnection(HOST, timeout=min(WAIT, left), context=TRUST)
        try:
            line.request("POST", PATH, chunks(), {"x-goog-api-key": key, "Content-Type": "application/json", "Content-Length": str(size)})
            reply = line.getresponse()
            text = reply.read()
            if reply.status == 200:
                return {"reply": json.loads(text), "again": again}
            out = {"error": f"HTTP {reply.status}: {' '.join(text[:2000].decode('utf-8', 'replace').replace(key, '(키)').split())[:300]}"}
            if b"query-per-second" in text:  # 1분 한도와 달리 잠깐 쉬면 받아 준다. 거절된 것들이 또 한꺼번에 가지 않게 엇갈려 쉰다
                again += 1
                time.sleep(random.uniform(0.5, 1.5))
                continue
            if reply.status < 500:  # 1분 한도나 잘못된 요청은 바로 다시 보내도 또 거절된다
                break
        except (OSError, ValueError, http.client.HTTPException) as e:
            out = {"error": type(e).__name__}
        finally:
            line.close()
        failed += 1
    return out | {"again": again}


def note(model: str, times: int) -> None:
    """보낸 횟수를 장부에 적는다. 보내기 전에 적으므로 실패한 것도 센다."""
    OUT.mkdir(exist_ok=True)
    with open(OUT / "sent.txt", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%m-%d %H:%M:%S} {model} {times}\n")


def rest() -> float:
    """1분 한도가 비워질 때까지 남은 초. 앞에 보낸 것이 없으면 0"""
    last = max((datetime.strptime(f"{datetime.now():%Y}-{line[:14]}", "%Y-%m-%d %H:%M:%S") for line in (OUT / "sent.txt").read_text(encoding="utf-8").splitlines()), default=datetime.min) if (OUT / "sent.txt").exists() else datetime.min
    return max(0.0, 70 - (datetime.now() - last).total_seconds())


def used(replies: list[dict]) -> int:
    return sum(r["reply"]["usage"]["total_input_tokens"] for r in replies if "reply" in r)


def heard_by(yam: dict, group: str, a: int, b: int) -> float | None:
    """얌넷이 그 시각 앞뒤 0.3초까지에서 그 묶음에 준 가장 높은 점수. 판단할 수 없으면 None"""
    hop, win = N.HOP / 16, N.WIN / 16
    return max((x for i, x in enumerate(yam.get(group, [])) if x is not None and i * hop < b + 300 and i * hop + win > a - 300), default=None)


def decide(places: list[list[dict]], yam: dict) -> list[dict]:
    """2단계와 3단계의 답과 얌넷 점수로 자막을 정한다. 이어진 칸의 같은 소리는 하나로 잇는다."""
    rows: list[dict] = []
    for w in (w for wants in places for w in wants if "names" in w):
        names = NAMES[w["kind"]][1]
        _, text, group = names[max(range(len(names)), key=lambda i: w["names"][f"o{i}"])]
        when = {w["from"] + round(float(t) * 1000): p for t, p in w["when"].items()}
        # 더 들려준 앞부분의 소리는 앞 칸의 것이라 되도록 이 칸 안에서 고른다
        when = {t: p for t, p in when.items() if w["startMs"] - STEP <= t < w["endMs"]} or when
        start = max(when, key=when.get)
        end = max(w["endMs"], start + LEAST)
        heard = heard_by(yam, group, start, end)
        sure = w["yes"] + 1 - w["names"][NONE] + (heard or 0) / 2
        if sure < SURE or (heard is not None and heard < N.UNHEARD):
            continue
        same = next((r for r in rows if r["kind"] == w["kind"] and start <= r["endMs"] + 300), None)
        if same:
            same["endMs"] = max(same["endMs"], end)
        else:
            rows.append({"startMs": start, "endMs": end, "cueType": "sfx", "group": group, "text": text, "kind": w["kind"], "sure": round(sure, 3), "show": True})
    keep: list[dict] = []
    for r in sorted(rows, key=lambda r: -r["sure"]):
        if all(abs(r["startMs"] - k["startMs"]) > APART for k in keep):
            keep.append(r)
    return sorted(keep, key=lambda r: r["startMs"])


def make(sound: Path, key: str) -> dict:
    """소리 → 효과음 자막. 얌넷은 1단계를 묻는 동안 따로 듣는다."""
    begin, errors, tokens, asked = time.perf_counter(), [], {WIDE: 0, SHARP: 0}, 0
    slots = cut(G.loudness(sound))

    def ask(model: str, body, jobs: list) -> list[dict]:
        nonlocal asked
        note(model, len(jobs))
        got = G.together(lambda job: send(body(sound, job), key, begin + TOTAL), jobs)  # 소리를 줄이는 일도 함께 나눠 한다
        errors.extend(r["error"] for r in got if "error" in r)
        spent, fine = used(got), sum("reply" in r for r in got)
        tokens[model] += spent + sum(r["again"] for r in got) * spent // max(1, fine)  # 거절된 만큼 3단계에서 덜 묻는다
        asked += len(got)
        return got

    def check(places: list[list[dict]], size: int, body) -> list[tuple[dict, str, dict]]:
        """(후보, 질문 이름, 답). 실패한 요청의 후보는 빠진다"""
        groups = [places[i : i + size] for i in range(0, len(places), size)]
        replies = ask(SHARP, body, groups)
        return [(w, f"{w['kind']}{n}", r["reply"]["answers"]) for g, r in zip(groups, replies) if "reply" in r for n, wants in enumerate(g, 1) for w in wants]

    packs = [slots[i : i + PACK] for i in range(0, len(slots), PACK)]
    wide, yam = G.together(lambda work: work(), (lambda: ask(WIDE, first, packs), lambda: N.listen(sound)))
    if yam is None:  # 얌넷 없이도 만든다. 점수에서 얌넷 몫이 빠져 자막은 줄어든다
        errors.append("얌넷이 멈춤")
        yam = {}
    times, stage = [time.perf_counter() - begin], by_slot(packs, wide)
    wants = []
    for w, q, answers in check(pick(slots, stage, yam, ROOM), PACK2, second):
        w["yes"] = answers[q]["noul"]
        wants.append(w)
    times.append(time.perf_counter() - begin)
    left = max(0, min(LAST, (BUDGET - tokens[SHARP]) // COST))
    places = by_place(sorted(wants, key=lambda w: -(w["yes"] + w["p"]))[:left])
    for w, q, answers in check(places, PACK3, third):
        w["names"], w["when"] = answers[q]["probabilities"], answers[q + "t"]["probabilities"]
    return {
        "wall": time.perf_counter() - begin, "stages": times, "tokens": tokens, "asked": asked, "errors": errors,
        "slots": slots, "stage": stage, "wants": wants, "places": places, "yam": yam, "rows": decide(places, yam),
    }  # fmt: skip


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("video", type=Path)
    a.add_argument("--plan", action="store_true")
    o = a.parse_args()
    if o.video.stem not in G.MAY_SEND:
        raise SystemExit("보내도 된다고 정한 영상이 아닙니다.")
    if not o.plan and (left := rest()):
        print(f"1분 한도 때문에 {left:.0f}초 기다림 (잰 시간에 넣지 않음)")
        time.sleep(left)
    start = time.perf_counter()
    with G.sound_file(o.video) as sound:
        if o.plan:
            slots = cut(G.loudness(sound))
            raise SystemExit(f"칸 {len(slots)}개, 1단계 요청 {-(-len(slots) // PACK)}번, 2단계 많아야 {-(-len(slots) // PACK2)}번, 3단계 많아야 {-(-LAST // PACK3)}번")
        got = make(sound, G.read_key())
    got["wall"] = time.perf_counter() - start
    out = OUT / f"{o.video.stem}_{datetime.now():%H%M%S}.json"
    out.write_text(json.dumps({"video": o.video.stem, "model": f"{WIDE}+{SHARP}", "whole": not got["errors"]} | got, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{got['wall']:.1f}초 (1단계 끝 {got['stages'][0]:.1f}, 2단계 끝 {got['stages'][1]:.1f}), 요청 {got['asked']}번, 토큰 {got['tokens']}, 후보 {len(got['wants'])} → {sum(map(len, got['places']))}, 자막 {len(got['rows'])}개 -> {out}")
    for e in dict.fromkeys(got["errors"]):
        print("  실패", got["errors"].count(e), e)
