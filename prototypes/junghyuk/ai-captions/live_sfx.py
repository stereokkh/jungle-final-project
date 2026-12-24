"""라이브용 효과음 자막. 이 컴퓨터의 얌넷이 방송 소리를 계속 듣다가, 무언가 들리면 그때부터 2초를 묶어 구글에 한 번 묻는다.
짧게 묶어야 자막이 빨리 나온다. 대신 짧으면 틀리기 쉬워서, 이미 지나간 소리를 앞에 붙여 들려준다. 지나간 소리라 더 기다리지 않는다.

python live_sfx.py <영상>     영상을 방송처럼 제 속도로 흘려 넣어 본다. 한 줄에 자막 하나(JSON)
python live_sfx.py <주소>     라이브 서버가 내보내는 방송(rtsp://, rtmp://, http://)에서 소리만 받아 듣는다. 주소의 끝 이름이 MAY_SEND에 있어야 한다

방송에 붙일 때는 run()에 소리(16,000Hz, 한 갈래, 16비트)를 조금씩 넣어 주면 된다. 팀의 라이브 서버에는 아직 붙이지 않았다.
같은 소리가 이어지면 같은 id로 endMs만 늘어난 줄이 다시 나온다. 늦은 자막은 쓸모가 없어서 실패한 토막은 다시 묻지 않고 건너뛴다.
"""

import http.client
import json
import queue
import sys
import tempfile
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import quick_sfx as Q
import yamnet

G, N = Q.G, Q.N
BLOCK = G.SR // 20 * 2  # 0.05초의 바이트 수
LONG = 2.0  # 한 번에 묻는 길이(초). 자막이 이만큼과 답을 기다리는 시간만큼 늦는다. 소리가 난 뒤 3초가 목표다
WAKE = 0.05  # 얌넷 점수가 이 이상인 묶음이 하나라도 있으면 토막을 시작한다. 올리면 0.1에서 드라마의 중요한 소리 11개 중 2개를 듣지도 않는다
WORTH = 0.15  # 토막을 다 듣고도 가장 높은 점수가 이보다 낮으면 묻지 않는다. 요청이 15% 줄고 드라마의 중요한 소리는 그대로였다
BACK = 300  # 얌넷 점수를 볼 때 토막 앞에서 더 보는 길이(ms). 경계에서 난 짧은 소리를 놓치지 않게 한다
EARLY = 2300  # 토막 앞에 더 붙여 들려주는 지나간 소리(ms). 0.3초만 붙이면 드라마 두 벌의 35줄 중 틀림이 3줄에서 7줄로 는다
PER_MINUTE = 27  # 1분에 보내는 가장 많은 요청. 한도 50,000토큰, 요청 하나 1,802토큰이다
SURE = 1.0  # "그 소리가 난다" 확률 + 이름으로 고를 확률 + 얌넷 점수의 절반이 이 이상이면 낸다. 드라마, 1955년 영화, 스포츠의 저장된 답으로 정한 임시값
ALONE = 0.9  # 얌넷의 휘파람 점수가 이 이상이면 구글이 망설여도 낸다. 휘파람과 박수가 아닌 종류는 얌넷 혼자 확신한 8번 중 6번이 틀렸다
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
            continue
        idle.put(line)
        if reply.status == 200:
            return json.loads(text)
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


def judge(a: int, b: int, answers: dict, yam: dict, shift: float = 0) -> list[dict]:
    """토막 a~b(ms)의 답으로 자막을 정한다. yam은 shift(ms)부터 잰 얌넷 점수다.

    종류마다 따로 정한다. 이름 하나만 고르게 하면 말소리에 밀려 "없음"이 나오고, 난다고 답한 소리까지 버리게 된다.
    시각은 얌넷으로 정한다. 구글에 물은 시각은 1초 안에 든 것이 52~58%, 얌넷으로 정한 것은 73%였다.
    """
    rows, names = [], answers["what"]["probabilities"]
    whistled = max((x for _, x in scores(yam, "whistle", a - shift, b - shift)), default=0) >= ALONE
    for kind in Q.NAMES:
        mine = [w for w in WHAT if w[1] == kind]
        alone = whistled and [w for w in mine if w[-1] == "whistle"]
        *_, text, group = max(alone or mine, key=lambda w: names[w[0]])
        near = scores({group: smooth(yam.get(group, []))}, group, a - shift, b - shift)
        top = max((x for _, x in near), default=0)
        sure = answers[kind]["noul"] + sum(names[w[0]] for w in mine) + top / 2
        if not alone and (sure < SURE or (near and top < N.UNHEARD)):
            continue
        start = round(shift + RISE + next(t for t, x in near if x >= top / 2)) if near else a
        rows.append({"startMs": start, "endMs": max(b, start + Q.LEAST), "cueType": "sfx", "group": group, "text": text, "kind": kind, "sure": round(sure, 3)})
    return sorted(sorted(rows, key=lambda r: -r["sure"])[:MOST], key=lambda r: r["startMs"])


def add(rows: list[dict], new: dict) -> dict:
    """새 줄을 넣는다. 앞에 낸 같은 소리가 이어진 것이면 그 줄을 늘린다."""
    same = next((r for r in reversed(rows) if r["kind"] == new["kind"] and new["startMs"] <= r["endMs"] + 300), None)
    if same:
        same["endMs"] = max(same["endMs"], new["endMs"])
        return same
    rows.append(new | {"id": len(rows) + 1})
    return rows[-1]


def pieces(blocks: Iterable[bytes], hear: Callable[[bytes], dict | None]) -> Iterable[tuple[int, int, bytes, dict, float]]:
    """소리가 들리면 그때부터 LONG초를 (시작, 끝, 앞에 EARLY를 붙인 소리, 묶음별 얌넷 점수, 그 점수의 첫 시각)으로 낸다. 들리는 것이 없으면 내지 않는다."""
    ms, long = G.SR // 1000, int(LONG * G.SR)
    kept, base, seen, first, start = b"", 0, [], 0, None  # kept는 base번째 칸부터의 소리, seen은 first번째 창부터의 점수. 1초는 16,000칸이다

    def piece(end: int) -> tuple[int, int, bytes, dict, float]:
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
                yield piece(start + long)
                start = None
            if at + N.WIN > have:
                break
            seen.append(hear(kept[(at - base) * 2 : (at - base + N.WIN) * 2]))
            if start is None:
                old = max(0, len(seen) - 4)  # 토막 앞쪽 소리의 점수까지만 남긴다
                seen, first = seen[old:], first + old
                if seen[-1] and max(seen[-1].values()) >= WAKE:
                    start = at
        low = max(0, (at if start is None else start) - EARLY * ms)
        kept, base = kept[max(0, low - base) * 2 :], max(base, low)
    if start is not None:
        yield piece(base + len(kept) // 2)


def run(blocks: Iterable[bytes], show: Callable[[dict], None]) -> dict:
    """소리를 받아 자막이 정해질 때마다 show를 부른다. 끝나면 물은 수, 1분 한도 때문에 묻지 않은 수, 실패한 수를 준다."""
    key, model, rows, count = G.read_key(), yamnet.load(), [], {"asked": 0, "skipped": 0, "failed": 0}

    def work(sound: Path, a: int, b: int, pcm: bytes, yam: dict, shift: float) -> None:
        try:
            sound.write_bytes(pcm)
            long = len(pcm) // 2 * 1000 // G.SR
            found = judge(a, b, ask(question(Q._clip(sound, 0, long)), key)["answers"], yam, shift)
        except Exception:  # noqa: BLE001  한 토막의 뜻밖의 답 때문에 뒤의 자막이 모두 멈추면 안 된다. 몇 개인지는 failed로 알린다
            count["failed"] += 1
            return
        for new in found:
            show(add(rows, new))

    # shortcut: 이 방송이 보낸 것만 센다. 방송을 둘 넘게 켜면 함께 세어야 한다
    with tempfile.TemporaryDirectory(dir=G.DATA) as folder, ThreadPoolExecutor(1) as pool:  # 답을 기다리는 동안에도 방송 소리는 계속 받는다
        jobs, sent = [], []
        try:
            for piece in pieces(blocks, lambda pcm: yamnet.window(model, pcm)):
                a, b, _, yam, shift = piece
                if max((x for g in yam for _, x in scores(yam, g, a - shift, b - shift)), default=1) < WORTH:
                    continue
                sent = [t for t in sent if t > b - 61_000]
                if len(sent) >= PER_MINUTE:  # 넘겨 보내면 거절되고, 거절된 것도 한도에 들어가 뒤의 토막까지 막힌다
                    count["skipped"] += 1
                    continue
                sent.append(b)
                count["asked"] += 1
                jobs = [j for j in jobs if not j.done() or j.result()]  # 끝난 일은 버린다. show에서 난 오류는 여기서 드러난다
                jobs.append(pool.submit(work, Path(folder, "piece.pcm"), *piece))
        finally:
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
