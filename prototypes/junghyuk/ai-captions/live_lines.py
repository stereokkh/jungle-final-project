"""라이브 대사 줄. 방송 소리를 live_talk.py(실시간 받아쓰기)에 넣고, 받은 글을 말한 때에 놓는다. live_ear.py가 쓴다.

방송 소리가 바깥 AI로 간다. 서버에서는 Amazon Transcribe이고, 쓴 시간만큼 돈이 든다. 그래서 환경 변수 LIVE_TALK=on일 때만 켠다. 팀이 정하기 전에는 켜지 않는다.

글이 도착한 때가 아니라 말한 때로 놓는다. 화면은 20초 늦게 나가므로 그사이에 도착한 글은 제때 뜬다.
효과음과 같은 소리를 처음부터 똑같이 받으므로 때를 세는 자도 같다. 받아쓰기가 막히거나 끊겨도 효과음은 멈추지 않게 따로 돈다.
"""

import os
import queue
import threading
import time
from collections.abc import Iterable

import live_talk
import transcribe as W

RATE = live_talk.G.SR * 2  # 1초의 바이트 수
BLOCK = live_talk.CHUNK  # 0.1초
FAST = 2  # 밀린 소리는 두 배 빠르게 보낸다
BEHIND = 0.4  # 말이 끝났다는 신호가 아직 없으면, 글은 말보다 이만큼 늦게 온 것으로 본다(초)
DRAFT = 5  # 말이 이만큼(초) 이어지도록 확정 글이 없으면 임시 글을 먼저 놓는다. 쉬지 않고 말하면 확정이 19초까지 늦어서 화면에서 지나갈 뻔했다
STAY, LEAST = 800, 1000  # 말이 끝난 뒤 더 띄우는 시간과 한 줄의 가장 짧은 시간(ms)
KEEP = 120_000  # 화면에 주는 줄은 최근 2분이다. live_ear.py와 같다
FIRST = 1_000_000  # 줄 번호의 시작. 효과음의 번호와 겹치지 않게 한다
MOST = 60  # 못 보낸 소리가 이만큼 쌓이면(초) 버린다. 늦은 글은 화면에서 이미 지나갔다


def spread(text: str, start: float, end: float) -> list[dict]:
    """글을 낱말로 나눠 글자 수만큼 시간을 준다"""
    words = text.split()
    size, at, out = sum(map(len, words)), start, []
    for w in words:
        long = (end - start) * len(w) / size
        out.append({"text": w, "startMs": round(at * 1000), "endMs": round((at + long) * 1000), "speaker": "1"})
        at += long
    return out


def timed(text: str, said: list[tuple[str, float, float]], near: float) -> list[dict]:
    """글의 낱말에 받아쓴 쪽이 알려 준 시각을 붙인다. 구글처럼 시각이 없거나 said에 없는 글이면 빈 목록이다.

    글자 수로 펴면(spread) 말 사이에 쉬거나 빠르게 말한 만큼 어긋난다. 저장된 소리 세 편에서 글 도중에 시작하는 24줄 중 4줄이 1초 넘게 어긋났다 (2027-01-02)
    """
    bare = lambda t: "".join(c for c in t if c.isalnum())  # noqa: E731
    at = [(a + (b - a) * n / len(t), a + (b - a) * (n + 1) / len(t)) for t, a, b in ((bare(t), a, b) for t, a, b in said) for n in range(len(t))]  # 글자마다 시작과 끝
    flat, want, words = "".join(bare(t) for t, *_ in said), bare(text), text.split()
    spots = [i for i in range(len(flat) - len(want) + 1) if flat.startswith(want, i)] if want else []
    if not spots or not all(map(bare, words)):
        return []
    k, out = min(spots, key=lambda i: abs(at[i][0] - near)), []  # 같은 말을 되풀이했으면 말한 때가 가까운 쪽이다
    for w in words:
        a, b = at[k][0], at[k + len(bare(w)) - 1][1]
        k += len(bare(w))
        out.append({"text": w, "startMs": round(a * 1000), "endMs": round(b * 1000), "stopMs": round(b * 1000), "speaker": "1"})
    return out


class Talk:
    def __init__(self) -> None:
        self.box: queue.Queue[bytes | None] = queue.Queue()
        self.given = 0  # 받아쓰기에 보낸 소리의 바이트 수
        self.lock = threading.Lock()
        self.rows: list[dict] = []
        self.count, self.fresh, self.on = FIRST, False, True
        self.begin: float | None = None  # 지금 하는 말이 시작한 때(초)
        self.end = 0.0  # 마지막 확정 글이 끝난 때(초)
        self.wait = 0  # 아직 확정되지 않은 임시 글의 글자 수
        self.sure = 0  # rows에서 확정된 줄의 수. 그 뒤는 임시 글이고, 다음 글이 오면 바뀐다
        self.said: list[tuple[str, float, float]] = []  # 마지막으로 받은 글의 낱말과 그 시작, 끝(초). AWS만 준다
        self.last: tuple[str, float, int] | None = None  # 마지막 글, 그 시작, 그 글의 첫 줄이 rows의 몇 번째인지

    def start(self) -> "Talk":
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def feed(self, pcm: bytes) -> None:
        if self.on:
            self.box.put(pcm)

    def close(self) -> None:
        self.box.put(None)

    def _blocks(self) -> Iterable[bytes]:
        """0.1초씩 준다. 줄 소리가 없으면 빈 것을 준다. 그래야 live_talk이 그사이에 온 글을 읽는다"""
        kept, done = b"", False
        while kept or not done:
            while not done:
                try:
                    got = self.box.get_nowait()
                except queue.Empty:
                    break
                done, kept = got is None, kept + (got or b"")
            if len(kept) > MOST * RATE:  # 버린 만큼도 때는 흘러야 한다. 조용한 소리로 바꾸면 자가 어긋나지 않는다
                kept = bytes(len(kept) - 5 * RATE) + kept[-5 * RATE :]
            late = len(kept) > 3 * RATE
            block, kept = kept[:BLOCK], kept[BLOCK:]
            self.given += len(block)
            yield block
            time.sleep(0.1 if not late else 0.1 / FAST if any(block) else 0.005)  # 버린 소리는 기다리지 않고 넘긴다

    def _run(self) -> None:
        try:
            live_talk.run(self._blocks(), self.show, self.hear)
        except (Exception, SystemExit) as e:  # noqa: BLE001  대사가 멈춰도 효과음은 이어진다. G.Stop은 SystemExit이라 따로 적지 않으면 on이 켜진 채 소리만 쌓인다
            # 구글의 글에는 키가 나올 수 있어 종류만 적는다. live_aws.py의 글에는 키도 계정 번호도 없다
            print("대사를 멈춤:", type(e).__name__, e if os.environ.get("CAPTION_AI") == "bedrock" and isinstance(e, live_talk.Closed) else "", flush=True)
        self.on = False

    def hear(self, _: float, base: float, message: dict) -> None:
        """말의 시작과 끝. base는 이 연결이 시작한 때(초)다"""
        act, told = message.get("voiceActivity", {}), message.get("serverContent", {})
        if got := told.get("inputTranscription") or told.get("interimInputTranscription"):
            with self.lock:
                self.said = [(t, base + a, base + b) for t, a, b in got.get("words") or []]  # 때가 안 온 글이면 비운다. 남겨 두면 앞말의 때에 놓인다
        if "audioOffset" not in act:
            return
        at = base + float(act["audioOffset"].rstrip("s"))
        with self.lock:
            if act["type"] == "ACTIVITY_START":
                self.begin = at
                return
            self.begin, self.wait = None, 0
            if self.last and self.last[1] < at < self.end:  # 글이 먼저 오고 끝난 때는 바로 뒤에 온다
                text, start, i = self.last
                self._put(text, start, at, i)

    def show(self, got: dict) -> None:
        if not got["text"].strip():
            return
        with self.lock:
            now = self.given / RATE
            start = max(self.end, self.begin if self.begin is not None else now - 0.15 * len(got["text"]))
            size, end = len(got["text"]), now - BEHIND
            if got["final"] and self.wait > size:  # 문장 하나만 일찍 확정됐다. 뒤에 이미 나온 말의 시간은 빼 둔다
                end = start + (end - start) * size / self.wait
            self.wait = max(0, self.wait - size) if got["final"] else size
            if got["final"] or now - start > DRAFT:
                self._put(got["text"], start, max(end, start + 0.3), self.sure, got["final"])

    def _put(self, text: str, start: float, end: float, i: int, final: bool = True) -> None:
        """글 하나를 줄로 나눠 rows의 i번째부터 놓는다. 다시 놓을 때는 번호를 그대로 쓴다"""
        old, self.rows = [r["id"] for r in self.rows[i:]], self.rows[:i]
        for k, (a, b, line) in enumerate(W.to_lines(W.smooth(timed(text, self.said, start) or spread(text, start, end)))):
            if k >= len(old):
                self.count += 1
                old.append(self.count)
            self.rows.append({"id": old[k], "startMs": a, "endMs": b, "text": line})
        self.fresh = True
        if final:
            self.last, self.end, self.sure = (text, start, i), end, len(self.rows)

    def cues(self, heard: float) -> list[dict]:
        """화면에 줄 대사. 모양은 올린 영상(I3)과 같다. heard는 여기까지 들은 때(ms)다"""
        with self.lock:
            self.fresh = False
            gone = next((i for i, r in enumerate(self.rows) if r["endMs"] > heard - KEEP), len(self.rows))
            if gone:
                self.rows, self.sure = self.rows[gone:], max(0, self.sure - gone)
                self.last = self.last and self.last[2] >= gone and (*self.last[:2], self.last[2] - gone) or None
            out = []
            for i, r in enumerate(self.rows):
                after = self.rows[i + 1]["startMs"] if i + 1 < len(self.rows) else float("inf")
                end = min(max(r["endMs"] + STAY, r["startMs"] + LEAST), max(after, r["startMs"] + 1))
                out.append(r | {"endMs": end, "version": 1, "layer": 0, "cueType": "dialogue", "speaker": None, "style": "default"})
            return out
