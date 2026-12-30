"""라이브용 효과음 자막. 이 컴퓨터의 얌넷이 방송 소리를 계속 듣다가, 무언가 들리면 그때부터 2초를 묶어 구글에 한 번 묻는다.
짧게 묶어야 자막이 빨리 나온다. 대신 짧으면 틀리기 쉬워서, 이미 지나간 소리를 앞에 붙여 들려준다. 지나간 소리라 더 기다리지 않는다.

python live_sfx.py <영상>     영상을 방송처럼 제 속도로 흘려 넣어 본다. 한 줄에 자막 하나(JSON)
python live_sfx.py <주소>     라이브 서버가 내보내는 방송(rtsp://, rtmp://, http://)에서 소리만 받아 듣는다. 주소의 끝 이름이 MAY_SEND에 있어야 한다

방송에 붙일 때는 run()에 소리(16,000Hz, 한 갈래, 16비트)를 조금씩 넣어 주면 된다. 팀의 라이브 서버에는 아직 붙이지 않았다.
같은 소리가 이어지면 같은 id로 endMs만 늘어난 줄이 다시 나온다. 음악은 흐르는 동안 0.5초마다 같은 id로 막대(music)가 나오고, music의 on이 False면 멎은 것이다.
때(startMs, endMs, music의 fromMs)는 알아챈 때가 아니라 방송에서 소리가 난 때다. 시청자 화면은 지연 버퍼만큼 늦으므로 화면의 방송 시각에 맞춰 그리면 올린 영상처럼 제때 뜨고 사라진다. 늦은 자막은 쓸모가 없어서 실패한 토막은 다시 묻지 않고 건너뛴다.
"""

import http.client
import json
import queue
import sys
import tempfile
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import music_bars as B
import quick_sfx as Q
import word_motion as M
import yamnet

G, N = Q.G, Q.N
BLOCK = G.SR // 20 * 2  # 0.05초의 바이트 수
LONG = 2.0  # 한 번에 묻는 길이(초). 자막이 이만큼과 답을 기다리는 시간만큼 늦는다. 소리가 난 뒤 3초가 목표다
WAKE = 0.05  # 얌넷 점수가 이 이상인 묶음이 하나라도 있으면 토막을 시작한다. 올리면 0.1에서 드라마의 중요한 소리 11개 중 2개를 듣지도 않는다
WORTH = 0.15  # 토막을 다 듣고도 가장 높은 점수가 이보다 낮으면 묻지 않는다. 요청이 15% 줄고 드라마의 중요한 소리는 그대로였다
BACK = 300  # 얌넷 점수를 볼 때 토막 앞에서 더 보는 길이(ms). 경계에서 난 짧은 소리를 놓치지 않게 한다
EARLY = 2300  # 토막 앞에 더 붙여 들려주는 지나간 소리(ms). 0.3초만 붙이면 드라마 두 벌의 35줄 중 틀림이 3줄에서 7줄로 는다
TALK_ON = True  # 얌넷이 못 들은 말소리 구간도 묻기. 말하면서 웃는 소리를 얌넷은 말로만 듣는다. 규칙을 정할 때 안 본 네 편에서 새 줄 6개 중 들은 답이 맞음 3, 필요 없음 1, 모름 2였고 사라진 줄은 없었다 (2026-12-27)
TALK, TALK_CAP = 0.5, 20  # 말소리로 보는 얌넷 점수, 지난 61초에 이보다 적게 보냈을 때만 더 묻는다. 한도까지 쓰면 우는 장면에서 원래 묻던 토막이 밀렸다
SHARED = 24  # VOD를 함께 만들 때 1분에 보내는 가장 많은 요청. 남은 6,752토큰이 VOD의 몫이다(vod_captions.py의 LIVE_PART)
PER_MINUTE = 27  # 1분에 보내는 가장 많은 요청. 한도 50,000토큰, 요청 하나 1,802토큰이다
SURE = 0.85  # "그 소리가 난다" 확률 + 이름으로 고를 확률 + 얌넷 점수의 절반이 이 이상이면 낸다. 드라마, 영화, 스포츠의 저장된 답으로 정한 임시값. 올린 영상(1.6)과 묻는 방법이 달라 숫자도 다르다. 게임의 들뜬 외침이 0.87이라 1.0에서 낮췄다 (2026-12-25)
SIREN = 0.7  # 얌넷의 사이렌 점수가 이 이상이면 구글이 알람이나 종소리로 골라도 사이렌으로 적는다. 알람은 자막으로 내지 않는 이름이라, 듣고도 버렸다. 처음 쓰는 소리에서 사이렌 4 → 10개, 진짜 알람시계 40개를 사이렌으로 본 것 0개 (2026-12-26)
SCENE = 10_000  # 마지막 울음에서 이만큼(ms) 안이면 아직 우는 장면으로 본다 (2026-12-26)
SOBS, OWN = 0.5, 0.1  # 우는 장면에서 구글이 울음도 난다고 한 확률이 SOBS 이상이면 비명, 웃음, 감탄을 흐느낌으로 적는다. 얌넷이 비명이나 웃음을 OWN 이상으로 직접 들었으면 그대로 둔다. 진짜 비명은 0.26과 0.54, 흐느낌을 잘못 적은 것은 0.00과 0.01이었다
WEEPS = 0.2  # 아직 우는 장면이 아니어도, 얌넷이 울음을 이만큼 듣고 웃음은 덜 들었으면 웃음을 내지 않는다
EATING = 120  # 먹방인지는 들은 창이 이만큼 모인 뒤에 본다(약 1분). 30초만 듣고 정하면 드라마를 먹방으로 본다
LATELY = 1200  # 먹방인지 볼 때 돌아보는 창의 수(약 10분). 먹기를 멈추면 효과음이 다시 나온다
MOST = 2  # 토막 하나에서 내는 가장 많은 자막 수
RISE = 300  # 평균 낸 얌넷 점수가 꼭대기의 절반을 처음 넘은 창의 시작에서 이만큼 뒤를 소리의 시작으로 본다(ms). 창 하나는 975ms다
LATE = 2  # 답을 기다리는 가장 긴 시간(초). 토막은 빨라야 1.46초마다 나오고 답은 보통 0.7초라서, 하나씩 차례로 물어도 거의 밀리지 않는다
WHAT = [(f"{k}{i}", k, text, words, group) for k, (_, names) in Q.NAMES.items() for i, (text, words, group) in enumerate(names)]
RETURN = 30  # 방송이 끊겼을 때 다시 나오기를 기다리는 시간(초)
AGAIN = 2  # 비슷한 요청이 몰렸다는 거절에만 0.3초 쉬고 다시 보내는 횟수
idle: queue.SimpleQueue = queue.SimpleQueue()  # 열어 둔 연결. 토막마다 새로 이으면 그만큼 더 늦는다


def question(clip: dict) -> dict:
    """토막 하나에 보내는 요청. 소리 16종이 나는지와, 가장 또렷한 소리의 이름을 한 번에 묻는다. 시각은 묻지 않는다."""
    heard = {k: {"type": "noul", "instructions": f"It has the sound effect of {what}, not just speech, breathing or music."} for k, (what, _) in Q.NAMES.items()}
    names = {key: text for key, _, text, _, _ in WHAT} | {Q.NONE: "only speech, breathing, music or room noise"}
    what = {"type": "choice", "instructions": "Which sound effect is most clearly audible?", "criteria": names}
    lead = {"type": "text", "text": "A short recording from a live video. Speech and background music may be present."}
    return {"model": Q.WIDE, "input": [lead, clip], "questions": heard | {"what": what}}


def ask(body: dict, key: str) -> dict | None:
    """답 하나. LATE초 안에 못 받으면 None이다."""
    until, again = time.monotonic() + LATE, 0
    while (left := until - time.monotonic()) > 0:
        try:
            line = idle.get_nowait()
        except queue.Empty:
            line = http.client.HTTPSConnection(Q.HOST, timeout=left, context=Q.TRUST)
        size, chunks = G.pieces(body)
        try:
            line.request("POST", Q.PATH, chunks(), {"x-goog-api-key": key, "Content-Type": "application/json", "Content-Length": str(size)})
            reply = line.getresponse()
            text = reply.read()
        except (OSError, http.client.HTTPException):  # 쉬는 사이 끊긴 연결일 수 있어 남은 시간 안에서 새로 잇는다
            line.close()
            G.spent(body["model"], None)
            continue
        idle.put(line)
        got = json.loads(text) if reply.status == 200 else None
        G.spent(body["model"], got)
        if got is not None:
            return got
        if b"query-per-second" not in text or again == AGAIN:
            return None
        again += 1
        time.sleep(0.3)
    return None


def scores(yam: dict, group: str, a: float, b: float) -> list[tuple[float, float]]:
    """토막 a~b(ms, 점수를 재기 시작한 때부터) 안에서 얌넷이 그 묶음에 준 (창의 시작, 점수)"""
    hop, win = N.HOP / 16, N.WIN / 16
    return [(i * hop, x) for i, x in enumerate(yam.get(group, [])) if x is not None and a - BACK <= i * hop + win / 2 < b]


def smooth(row: list) -> list:
    """창마다 바로 앞 창과 평균 낸 점수. 자르는 자리 때문에 한 창에서만 튄 점수를 눌러 준다."""
    return [x if x is None else (x + (before or 0)) / 2 for before, x in zip([0, *row], row)]


def as_siren(names: dict[str, float], yam: dict, a: float, b: float) -> dict[str, float]:
    """얌넷이 a~b(ms, 점수를 재기 시작한 때부터)에서 사이렌을 확신하면, 종소리와 신호음 이름의 확률을 모두 사이렌으로 모은다. 예: 알람 0.3, 사이렌 0.2 → 사이렌 0.5"""
    if max((x for _, x in scores({"siren": smooth(yam.get("siren", []))}, "siren", a, b)), default=0) < SIREN:
        return names
    signal = [w for w in WHAT if w[1] == "signal"]
    total = sum(names[w[0]] for w in signal)
    return names | {w[0]: total if w[4] == "siren" else 0.0 for w in signal}


def judge(a: int, b: int, answers: dict, yam: dict, shift: float = 0) -> list[dict]:
    """토막 a~b(ms)의 답으로 자막을 정한다. yam은 shift(ms)부터 잰 얌넷 점수다.

    종류마다 따로 정한다. 이름 하나만 고르게 하면 말소리에 밀려 "없음"이 나오고, 난다고 답한 소리까지 버리게 된다.
    시각은 얌넷으로 정한다. 구글에 물은 시각은 1초 안에 든 것이 52~58%, 얌넷으로 정한 것은 73%였다.
    """
    rows, names = [], as_siren(answers["what"]["probabilities"], yam, a - shift, b - shift)
    for kind in Q.NAMES:
        mine = [w for w in WHAT if w[1] == kind]
        *_, text, group = max(mine, key=lambda w: names[w[0]])
        if kind == "cry":
            text = mine[Q.is_baby(*(names[w[0]] for w in mine))][3]
        near = scores({group: smooth(yam.get(group, []))}, group, a - shift, b - shift)
        top = max((x for _, x in near), default=0)
        sure = answers[kind]["noul"] + sum(names[w[0]] for w in mine) + top / 2
        if sure < SURE or (near and top < N.UNHEARD):
            continue
        start = round(shift + RISE + next(t for t, x in near if x >= top / 2)) if near else a
        rows.append({"startMs": start, "endMs": max(b, start + Q.LEAST), "cueType": "sfx", "group": group, "text": text, "kind": kind, "sure": round(sure, 3)})
    # 내지 않을 소리를 먼저 뺀다. 나중에 빼면 쿵 소리 둘에 밀려 웃음소리가 사라진다. 낼 줄을 정하는 규칙은 올린 영상과 같다
    name = Q.whistle_name({f"o{i}": names[f"signal{i}"] for i in range(len(Q.NAMES["signal"][1]))}) if answers["signal"]["noul"] >= Q.DENY else ""
    best = sorted(Q.settle(Q.only(rows, doubt=False), yam, [(a, b)], shift, [(a - BACK, b + BACK, name)]), key=lambda r: -r["sure"])[:MOST]
    return sorted((r | {"endMs": max(r["endMs"], b)} for r in best), key=lambda r: r["startMs"])


def sobbing(found: list[dict], rows: list[dict], answers: dict, yam: dict, a: float, b: float) -> list[dict]:
    """우는 장면에서 이름이 바뀌지 않게 한다. found는 이 토막의 줄, rows는 이미 낸 줄이다. a, b는 yam을 재기 시작한 때부터의 ms다.

    2초마다 따로 정하면 한 사람이 우는 동안 웃음, 흐느낌, 아기 울음, 비명, 감탄이 차례로 나왔다. 올린 영상은 앞뒤를 함께 보지만 라이브는 뒤를 볼 수 없어, 방금까지 울었는지를 본다.
    예: 흐느낌을 낸 뒤 3초에 비명 0.72, 울음 0.62, 얌넷의 비명 0.00 → 흐느낌
    """
    if answers["cry"]["noul"] < SOBS:
        return found
    cry, scream, laugh = (max((x for _, x in scores({g: smooth(yam.get(g, []))}, g, a, b)), default=0) for g in ("cry", "scream", "laugh"))
    own = max(scream, laugh)
    last = max((r["endMs"] for r in rows if r["group"] == "cry"), default=-SCENE)
    out = []
    for r in found:
        if r["group"] in ("scream", "laugh"):
            if r["startMs"] - last < SCENE and not (own >= OWN and own > cry):
                r = Q.only([r | {"group": "cry", "kind": "cry", "text": "흐느끼는 소리"}])[0]
            elif r["group"] == "laugh" and cry >= WEEPS and cry > laugh:
                continue
        out.append(r)
    return out


def add(rows: list[dict], new: dict) -> dict:
    """새 줄을 넣는다. 앞에 낸 같은 소리가 이어진 것이면 그 줄을 늘린다."""
    same = next((r for r in reversed(rows) if r["kind"] == new["kind"] and new["startMs"] <= r["endMs"] + 300), None)
    if same:
        same["endMs"] = max(same["endMs"], new["endMs"])
        return same
    rows.append(new | {"id": len(rows) + 1})
    return rows[-1]


def pieces(blocks: Iterable[bytes], hear: Callable[[bytes], dict | None], spoken: deque | None = None) -> Iterable[tuple[int, int, bytes, dict, float]]:
    """소리가 들리면 그때부터 LONG초를 (시작, 끝, 앞에 EARLY를 붙인 소리, 묶음별 얌넷 점수, 그 점수의 첫 시각)으로 낸다. 들리는 것이 없으면 내지 않는다.

    spoken은 hear가 창마다 말소리인지 적어 두는 곳이다. 주면, 들리는 것이 없어도 말이 이어지는 LONG초를 낸다. 그사이에 소리가 들리면 그 소리의 토막이 먼저다.
    """
    ms, long = G.SR // 1000, int(LONG * G.SR)
    kept, base, seen, first, start, idle, said = b"", 0, [], 0, None, None, 0  # idle은 말만 들리는 토막의 시작, said는 그 앞쪽 창 셋 중 말소리인 수  # kept는 base번째 칸부터의 소리, seen은 first번째 창부터의 점수. 1초는 16,000칸이다

    def piece(end: int, start: int) -> tuple[int, int, bytes, dict, float]:
        at = max(0, start - EARLY * ms)
        yam = {g: [w and w[g] for w in seen] for g in next((w for w in seen if w), {})}
        return start // ms, end // ms, kept[(at - base) * 2 : (end - base) * 2], yam, first * N.HOP / ms

    for block in blocks:
        kept += block
        while True:
            have, at = base + len(kept) // 2, (first + len(seen)) * N.HOP
            if start is not None and at + N.WIN > start + long:  # 토막 안에서 끝나는 창은 다 들었다. 남은 소리만 기다린다
                if have < start + long:
                    break
                yield piece(start + long, start)
                start = None
            if at + N.WIN > have:
                break
            seen.append(hear(kept[(at - base) * 2 : (at - base + N.WIN) * 2]))
            if start is None:
                old = max(0, len(seen) - 4 - (0 if idle is None else (at - idle) // N.HOP))  # 토막 앞쪽 소리의 점수까지만 남긴다
                seen, first = seen[old:], first + old
                if seen[-1] and max(seen[-1].values()) >= WAKE:
                    start, idle = at, None
                elif spoken is not None:
                    if idle is None and spoken[-1]:
                        idle, said = at, 0
                    if idle is not None:
                        said += spoken[-1] and at - idle < 3 * N.HOP
                        if at + N.HOP >= idle + long:
                            if said >= 2:
                                yield piece(idle + long, idle)
                            idle = None
        low = max(0, (at if start is None and idle is None else idle if start is None else start) - EARLY * ms)
        kept, base = kept[max(0, low - base) * 2 :], max(base, low)
    if start is not None:
        yield piece(base + len(kept) // 2, start)


def only_talk(yam: dict, at: float) -> bool:
    """소리가 들려서가 아니라 말이 이어져서 낸 토막인지. 소리가 들려 낸 토막은 첫 창이 언제나 WAKE 이상이다."""
    i = round(at * (G.SR // 1000) / N.HOP)
    return max((row[i] or 0 for row in yam.values() if i < len(row)), default=1) < WAKE


def run(blocks: Iterable[bytes], show: Callable[[dict], None], category: str | None = None) -> dict:
    """소리를 받아 자막이 정해질 때마다 show를 부른다. 분류(category)마다 켜고 끄는 것은 올린 영상과 같다(Q.RULES). 끝나면 물은 수, 1분 한도 때문에 묻지 않은 수, 실패한 수를 준다."""
    key, model, rows, count = G.read_key(), yamnet.load(), [], {"asked": 0, "skipped": 0, "failed": 0}
    eat: deque[float] = deque(maxlen=LATELY)  # 최근에 들은 창의 먹는 소리 점수

    rule, spoken = Q.rule_of(category), deque(maxlen=1)
    if not rule.sounds:
        return count
    tune, bars, song, began, heard = Q.Tune(), B.Live(), None, None, 0  # began은 음악이 들리기 시작한 때(ms), song은 지금 보여 주는 음악 줄, heard는 지금까지 들은 창의 수
    lock = threading.Lock()  # 효과음은 답을 기다리는 쪽에서, 음악은 소리를 듣는 쪽에서 낸다

    def tell(new: dict, dress: Callable[[dict], dict] = dict) -> dict:
        """줄을 넣고 보여 준다. 이미 넣은 줄이면 다시 보여 주기만 한다."""
        with lock:
            row = new if "id" in new else add(rows, new)
            show(dress(row))
        return row

    def hear(pcm: bytes) -> dict | None:
        nonlocal heard, song, began
        got = yamnet.window(model, pcm)
        if heard % 20 == 0:  # 약 10초마다. 조용해서 묻지 않는 동안에도 남긴다
            Q.air()
        now, heard = round((heard * N.HOP + N.WIN) / (G.SR // 1000)), heard + 1
        if got:
            eat.append(got.get("eat", 0))
        before = tune.on
        tune.step(got)
        began = None if not tune.on else began if before else now - N.WIN * 1000 // G.SR
        # 음악은 구글에 묻지 않는다. 3초를 듣고 바로 내고, 흐르는 동안 막대를 이어 보낸다. 답을 기다리는 일과 따로 내야 막대가 멈추지 않는다
        ready = tune.on >= Q.TUNE_LONG and rule.tune and (rule.middle or Q.at_edge(now)) and not eating()
        if music := bars.step(pcm, got and got.get("music", 0), began, ready, now):
            song = song or Q.tune_row(began, now)
            song["endMs"], song["music"] = music.pop("endMs", now + B.HOLD), music
            song = tell(song)
            if not music["on"]:
                song = None
        spoken.append(bool(got) and got.get("speech", 0) >= TALK)
        return got and {g: x for g, x in got.items() if g not in ("music", "speech")}  # 이 둘로 토막을 시작하면 말만 해도 묻게 된다

    def eating() -> bool:
        return len(eat) >= EATING and Q.meal({"eat": eat})

    def work(sound: Path, a: int, b: int, pcm: bytes, yam: dict, shift: float) -> None:
        try:
            sound.write_bytes(pcm)
            long = len(pcm) // 2 * 1000 // G.SR
            answers = ask(question(Q._clip(sound, 0, long)), key)["answers"]
            found = Q.cards(sobbing(judge(a, b, answers, yam, shift), rows, answers, yam, a - shift, b - shift), rule)
        except Exception:  # noqa: BLE001  한 토막의 뜻밖의 답 때문에 뒤의 자막이 모두 멈추면 안 된다. 몇 개인지는 failed로 알린다
            count["failed"] += 1
            return
        for new in found:
            tell(new, M.dress)  # 움직임은 이름으로 정한다. 묻지 않아 늦어지지 않는다

    # shortcut: 이 방송이 보낸 것만 센다. 방송을 둘 넘게 켜면 함께 세어야 한다
    with tempfile.TemporaryDirectory(dir=G.DATA) as folder, ThreadPoolExecutor(1) as pool:  # 답을 기다리는 동안에도 방송 소리는 계속 받는다
        jobs, sent = [], []
        try:
            for piece in pieces(blocks, hear, spoken if TALK_ON else None):
                a, b, _, yam, shift = piece
                weak = max((x for g in yam for _, x in scores(yam, g, a - shift, b - shift)), default=1) < WORTH
                if weak and not TALK_ON:
                    continue
                weak = weak or only_talk(yam, a - shift)
                if eating():  # 먹방은 효과음 자막을 내지 않는다. 묻지도 않는다
                    continue
                sent = [t for t in sent if t > b - 61_000]
                if weak and len(sent) >= TALK_CAP:  # 덤이라 건너뛴 수에 넣지 않는다
                    continue
                if len(sent) >= (SHARED if Q.rest() else PER_MINUTE):  # VOD를 만드는 중이면 조금 덜 묻는다  # 넘겨 보내면 거절되고, 거절된 것도 한도에 들어가 뒤의 토막까지 막힌다
                    count["skipped"] += 1
                    continue
                sent.append(b)
                count["asked"] += 1
                jobs[:] = [j for j in jobs if not j.done() or j.result()]  # 끝난 일은 버린다. show에서 난 오류는 여기서 드러난다
                jobs.append(pool.submit(work, Path(folder, "piece.pcm"), *piece))
        finally:
            (Q.OUT / "on_air").unlink(missing_ok=True)  # 방송이 끝나면 VOD가 한도를 다 쓴다. 아래 장부 덕분에 1분은 쉬고 시작한다
            Q.note(Q.WIDE, count["asked"])
        for j in jobs:
            j.result()
    return count


def paced(sound: Path) -> Iterable[bytes]:
    """소리 파일을 방송처럼 제 속도로 0.05초씩 내놓는다."""
    begin, n = time.monotonic(), 0
    with sound.open("rb") as f:
        while len(block := f.read(BLOCK)) == BLOCK:
            n += 1
            time.sleep(max(0, begin + n * 0.05 - time.monotonic()))
            yield block


def stream(address: str) -> Iterable[bytes]:
    """방송 주소에서 소리만 받아 내놓는다. 끊기면 RETURN초까지 다시 이어 보고, 그래도 없으면 방송이 끝난 것으로 본다.

    끊긴 동안은 조용한 소리로 채운다. 채우지 않으면 뒤의 자막 시각이 모두 당겨지고, 듣던 토막도 다시 이어질 때까지 묻지 못한다.
    """
    import av

    begin, sent, alive = None, 0, time.monotonic()  # sent는 내놓은 소리의 바이트 수

    def quiet() -> bytes:
        """내놓은 소리가 벽시계보다 모자란 만큼"""
        return bytes(max(0, int((time.monotonic() - begin) * G.SR) * 2 - sent))

    while time.monotonic() - alive < RETURN:
        try:
            with av.open(address, timeout=10) as live:
                to, lost = av.AudioResampler("s16", "mono", G.SR), True
                for frame in live.decode(audio=0):
                    alive = time.monotonic()
                    begin = begin or alive
                    block = (quiet() if lost else b"") + b"".join(p.to_ndarray().tobytes() for p in to.resample(frame))
                    lost = False
                    sent += len(block)
                    yield block
        except (av.FFmpegError, IndexError):  # IndexError는 소리가 없는 방송이다
            pass
        time.sleep(1)
        if begin is not None:
            block = quiet()
            sent += len(block)
            yield block
    if begin is None:
        raise SystemExit(f"{RETURN}초 동안 방송의 소리가 나오지 않았습니다: {address}")


if __name__ == "__main__":
    video = Path(sys.argv[1])
    if video.stem not in G.MAY_SEND:
        raise SystemExit(f"{video.stem}은 외부로 보내지 않기로 한 영상입니다.")
    say = lambda r: print(json.dumps(r, ensure_ascii=False), flush=True)  # noqa: E731
    if "://" in sys.argv[1]:
        count = run(stream(sys.argv[1]), say)
    else:
        with G.sound_file(video) as pcm:
            count = run(paced(pcm), say)
    print(json.dumps(count), file=sys.stderr)
