"""라이브 대사에 "- "와 [남자] 같은 이름표를 붙인다. live_dress.Dress가 쓴다.

실시간 받아쓰기는 누가 말했는지 알려 주지 않는다. 그래서 확정 글이 나오면 최근 소리(HEAR초)를 한 번 더 받아 적어 말한 사람 번호를 얻고,
글자를 맞춰 보고 사람이 바뀐 줄에 turn을 붙인다. 한 글 안에서 사람이 바뀌면 나누어 뒤의 것을 more에 담는다.
사람이 바뀐 자리와 1분마다 화면 세 장과 소리로 그 사람이 화면에 보이는지 묻고, 보이지 않으면 speaker를 붙인다.
"""

import io
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

import live_talk  # noqa: F401  제품 폴더를 찾는 길을 함께 연다
import dialogue as D
import transcribe as W

G, Q = D.G, D.Q
HEAR = 25  # 다시 받아 적는 소리(초). 네 편에서 사람이 바뀐 60곳 중 53곳을 찾았고, 붙인 62곳 중 53곳이 맞았다 (2026-12-26)
SOON, SLOW = 2, 12  # 다시 묻기까지의 시간(초). 둘이 주고받으면 SOON, 한 사람만 말하면 차츰 SLOW까지 늘린다
MOST = 250  # 한 방송에서 받아쓰기에 묻는 가장 많은 횟수. 무료 한도는 하루 300번이고 올린 영상도 나눠 쓴다
PAUSE = 2000  # 받아 적은 소리의 앞이 이보다 오래 조용했으면 새로 말하기 시작한 것으로 본다(ms)
ALIKE = 0.5  # 라이브 글과 다시 받아 적은 글이 이만큼 겹쳐야 같은 말로 본다
TRIED = 2  # 겹치지 않은 줄을 다시 맞춰 보는 횟수
LABELS = 15  # 이름표를 1분에 묻는 가장 많은 횟수. 1분에 5만 토큰 한도의 절반이다
END = ".?!…,"


class Mem:
    """메모리의 소리를 파일처럼 읽게 한다. 요청을 만드는 코드는 파일을 받는다."""

    def __init__(self, data: bytes):
        self.data = data

    def open(self, _: str) -> io.BytesIO:
        return io.BytesIO(self.data)


def split(text: str, words: list[dict]) -> tuple[str | None, list[dict]] | None:
    """text를 말한 사람이 바뀐 자리에서 나눈다: (바로 앞에 말한 사람, [{"text", "who", "a", "b"}]). 같은 말을 찾지 못하면 None.

    예: "이거 먹어? 응.", 다시 받아 적은 [가: 이거, 가: 먹어?, 나: 응.] → 앞사람, [가 "이거 먹어?", 나 "응."]
    """
    flat, of = "", []
    for i, w in enumerate(words):
        mine = "".join(c for c in w["text"] if c.isalnum())
        flat += mine
        of += [i] * len(mine)
    said = text.split()
    mark = [i for i, w in enumerate(said) for c in w if c.isalnum()]
    want = "".join(c for w in said for c in w if c.isalnum())
    if not want or not flat:
        return None
    hits: list[list[int]] = [[] for _ in said]
    for x, y, n in SequenceMatcher(None, flat, want, autojunk=False).get_matching_blocks():
        for k in range(n):
            hits[mark[y + k]].append(of[x + k])
    if sum(map(len, hits)) < ALIKE * len(want):
        return None
    out: list[dict] = []
    for w, h in zip(said, hits):
        name = max({words[i]["speaker"] for i in h}, key=lambda s: sum(words[i]["speaker"] == s for i in h)) if h else None
        if out and (name is None or out[-1]["who"] in (None, name) or out[-1]["text"][-1] not in END):  # 말이 끝나지 않은 자리에서는 바뀌지 않은 것으로 본다
            out[-1]["text"] += f" {w}"
        else:
            out.append({"text": w, "who": name, "at": []})
        out[-1]["at"] += h
        out[-1]["who"] = out[-1]["who"] or name
    if len(out) == 1:
        out[0]["text"] = text
    for p in out:
        p["a"], p["b"] = words[min(p["at"])]["startMs"], words[max(p["at"])]["endMs"]
    first = min((i for h in hits for i in h))
    return (words[first - 1]["speaker"] if first else None), out


class Voices:
    def __init__(self, change: Callable[[dict, dict], None], look: Callable[[list[int]], bytes] | None = None, listen: Callable | None = None, judge: Callable | None = None):
        """change(줄, 바꿀 칸)는 줄을 고쳐 다시 낸다. look(때들, ms)은 그때의 화면을 이어 붙인 PNG를 준다. 없으면 이름표를 붙이지 않는다."""
        key = None if listen else G.read_key()
        self.change, self.look = change, look
        self.listen = listen or (lambda pcm: W.read_words(G.ask(W.build(G.Clip(Mem(pcm), 0, len(pcm) // 2)), key, W.read_words, limit=8, again=0)["reply"]))
        self.judge = judge or (lambda body: Q.send(body, key, time.perf_counter() + 6).get("reply", {}).get("answers"))
        self.lock, self.wake, self.done = threading.Lock(), threading.Event(), False
        self.pcm, self.total = b"", 0  # 최근 소리와 지금까지 온 바이트 수
        self.shown: tuple[str, float] | None = None  # 바로 앞에 화면에 나온 글과 그 글이 시작한 때(초)
        self.rows: list[dict] = []  # 아직 말한 사람을 모르는 줄: {"row", "whole"(나누지 않을 줄), "since"(초), "tried"}
        self.last, self.at = None, 0  # 마지막 이름표와 그때(ms)
        self.seen = -D.AGAIN - 1  # 화면을 물은 마지막 말의 때(ms)
        self.asked: list[float] = []
        self.tell = {"listened": 0, "turned": 0, "labeled": 0, "looked": 0, "failed": 0}
        self.pool, self.one = ThreadPoolExecutor(3), ThreadPoolExecutor(1)
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()

    def sound(self, block: bytes) -> None:
        with self.lock:
            self.total += len(block)
            self.pcm = (self.pcm + block)[-HEAR * G.SR * 2 :]

    def add(self, row: dict, whole: bool, since: float) -> None:
        with self.lock:
            self.rows.append({"row": row, "whole": whole, "since": since, "tried": 0, "text": row["text"], "shown": self.shown})
            self.shown = row["text"], since
        self.wake.set()

    def work(self) -> None:
        gap, before = SOON, -99.0
        while True:
            self.wake.wait()
            self.wake.clear()
            wait = before + gap - time.monotonic()
            while wait > 0 and not self.done:
                time.sleep(min(0.1, wait))
                wait = before + gap - time.monotonic()
            with self.lock:
                rows, self.rows, pcm, end = self.rows, [], self.pcm, self.total
            if rows and self.tell["listened"] < MOST:
                before = time.monotonic()
                try:
                    many = self.match(rows, pcm, (end - len(pcm)) * 1000 // (G.SR * 2))
                    gap = SOON if many else min(SLOW, gap * 2)
                except Exception:  # noqa: BLE001  "- "가 빠질 뿐 글은 이미 나갔다
                    self.tell["failed"] += 1
                    gap = SLOW
            if self.done and not self.rows:
                return

    def match(self, rows: list[dict], pcm: bytes, begin: int) -> bool:
        """줄마다 말한 사람을 찾아 고친다. 최근 소리에 두 사람 이상이 있으면 True. begin은 pcm이 시작한 때(ms)."""
        self.tell["listened"] += 1
        words = [w | {"startMs": w["startMs"] + begin, "endMs": w["endMs"] + begin} for w in self.listen(pcm) if w.get("speaker")]
        ask = []
        for x in rows:
            low = x["since"] * 1000 - 3000
            near = [w for w in words if w["startMs"] >= low]
            got = split(x["text"], near)
            if not got:
                x["tried"] += 1
                if x["tried"] < TRIED:
                    with self.lock:
                        self.rows.append(x)
                    self.wake.set()  # 다음 글을 기다리지 않고 소리가 조금 더 모이면 바로 다시 본다
                continue
            _, parts = got
            older = [w for w in words if w["startMs"] < parts[0]["a"]]
            # 화면에 나온 앞줄의 사람과 견준다. 자막에 안 나온 짧은 "네."와 견주면 같은 사람의 줄이 이어지는데도 "- "가 붙는다
            last = x["shown"] and split(x["shown"][0], [w for w in older if w["startMs"] >= x["shown"][1] * 1000 - 3000])
            before = last[1][-1]["who"] if last else older[-1]["speaker"] if older else None
            turned = before is not None and before != parts[0]["who"]
            fresh = not older and (begin == 0 or parts[0]["a"] - begin > PAUSE)  # 방송의 첫 말이거나 오래 조용하다가 나온 말
            if x["whole"]:
                parts = parts[:1]
            new = {"turn": True} if turned else {}
            if len(parts) > 1:
                new |= {"text": parts[0]["text"], "more": [{"text": p["text"], "turn": True} for p in parts[1:]]}
            if new:
                self.tell["turned"] += turned + len(parts) - 1
                self.change(x["row"], new)
            for i, p in enumerate(parts):
                if i or turned or fresh or p["a"] - self.seen > D.AGAIN:  # 혼자 계속 말하는 해설자도 1분에 한 번은 묻는다
                    ask.append((x["row"], i, p))
                    self.seen = p["a"]
        if self.look and ask:
            sound = Mem(pcm)
            self.one.submit(self.label, ask, sound, begin)
        return len({w["speaker"] for w in words}) > 1

    def label(self, ask: list, sound: Mem, begin: int) -> None:
        self.asked = [t for t in self.asked if t > time.monotonic() - 61]
        ask = ask[: LABELS - len(self.asked)]
        self.asked += [time.monotonic()] * len(ask)

        def see(job: tuple) -> dict | None:
            _, _, p = job
            try:
                a, b = p["a"], max(p["b"], p["a"] + 300)
                clip = Q._clip(sound, max(0, a - begin - 100), min(b, a + 4000) - begin)
                return self.judge(D.speaking(self.look(D.looks([{"startMs": a, "endMs": b}])), clip, p["text"]))
            except Exception:  # noqa: BLE001
                return None

        for (row, i, p), a in zip(ask, self.pool.map(see, ask)):
            self.tell["looked"] += 1
            if not a:
                self.tell["failed"] += 1
                continue
            name = called(a)
            if name and (name != self.last or p["a"] - self.at > D.AGAIN) and not row.get("song"):
                self.at = p["a"]
                self.tell["labeled"] += 1
                more = row.get("more")
                self.change(row, {"more": [m | {"speaker": name} if k == i - 1 else m for k, m in enumerate(more)]} if i and more else {"speaker": name})
            self.last = name

    def close(self) -> dict:
        self.done = True
        self.wake.set()
        self.thread.join(15)
        self.one.shutdown()
        self.pool.shutdown()
        return self.tell


def called(a: dict) -> str | None:
    """화면 밖 사람이면 이름표, 화면에 보이면 None. 기준은 올린 영상과 같다."""
    if a["see"]["noul"] >= D.UNSEEN:
        return None
    heard = a["voice"]["probabilities"]
    if heard.get("machine", 0) >= D.ROBOT:
        return "기계음"
    mine = {k: p for k, p in heard.items() if k in D.CALL}
    best = max(mine, key=mine.get, default=None)
    return D.CALL[best] if best and mine[best] >= D.SURE * sum(mine.values()) else "목소리"
