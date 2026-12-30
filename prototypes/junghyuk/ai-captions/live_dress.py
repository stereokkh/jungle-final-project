"""라이브 대사에 번역과 ♪, "- "와 이름표를 붙인다. live_talk.run의 show와 소리 사이에 끼운다.

    d = Dress(show); live_talk.run(d.sound(blocks), d.show); d.close()

확정 글은 받은 즉시 번호(id)를 붙여 그대로 내보낸다. 번역이나 ♪가 정해지면 같은 id로 다시 낸다. 화면은 그 줄을 바꾸면 된다.
임시 글(final이 False)은 손대지 않는다.

붙이는 칸: song, original과 language, turn(앞줄과 다른 사람), speaker(화면 밖에서 말하는 사람), more(한 글 안에서 사람이 바뀌면 그 뒤의 줄들)
"""

import json
import re
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor

import live_talk  # noqa: F401  제품 폴더를 찾는 길을 함께 연다
import dialogue as D
import live_who
import yamnet

G, N = D.G, D.Q.N
ON = {"translate", "song", "turn"}  # 라이브에서 켜 둔 것. 재는 프로그램만 바꾼다. "speaker"(이름표)는 만들었지만 붙은 것이 4개뿐이라 아직 끈다
PER_MINUTE = 14  # 번역을 1분에 보내는 가장 많은 요청. 무료 한도는 15번이다. 넘으면 원래 글로 둔다
LATE = 4  # 번역을 기다리는 가장 긴 시간(초). 넘으면 원래 글로 둔다
BEFORE = 3  # 번역할 때 함께 보여 주는 앞 자막 수
RUN = 3  # 한국어 글 속에서 외국어 낱말이 이만큼 이어지면 따로 떼어 옮긴다. "VR 테스트"는 그대로 둔다
SPAN, BEHIND = 10, 0.5  # 글 하나가 말해진 시간으로 보는 가장 긴 길이와, 글이 말보다 늦게 오는 만큼(초)
NEAR = 10  # 앞 가사 줄과 이만큼 안에 있어야 가사로 본다(초). 올린 영상과 같다


def parts(text: str) -> list[tuple[bool, str]]:
    """글을 (외국어인지, 글)로 나눈다. 예: "괜찮을 겁니다. I think so too. 다음 소식입니다." → 한국어, 외국어, 한국어"""
    words = text.split()
    other = [bool(re.search(r"[^\W\d_]", w)) and not re.search("[가-힣]", w) for w in words]
    plain = [not re.search(r"[^\W\d_]", w) for w in words]  # 숫자나 부호뿐인 낱말은 앞 낱말을 따른다
    for i, p in enumerate(plain):
        if p and i:
            other[i] = other[i - 1]
    out: list[tuple[bool, list[str]]] = []
    for o, w in zip(other, words):
        if out and out[-1][0] == o:
            out[-1][1].append(w)
        else:
            out.append((o, [w]))
    done: list[tuple[bool, list[str]]] = []
    for o, run in out:
        o = o and (len(run) >= RUN or len(out) == 1 and D.foreign(text))
        if done and done[-1][0] == o:
            done[-1][1].extend(run)
        else:
            done.append((o, list(run)))
    return [(o, " ".join(run)) for o, run in done]


def request(text: str, before: list[str]) -> dict:
    lead = ("방송에서 방금 나온 외국어 대사를 청각장애인이 볼 한국어 자막으로 옮깁니다. 한국 사람이 말하듯 자연스러운 어순으로 짧게 옮기되, "
            "누가 무엇을 했는지와 아니라는 말을 바꾸지 않고, 없는 말을 더하지 않습니다. 보는 사람이나 묻는 사람에게 하는 말은 높임말(~습니다, ~요)로 적습니다. 말이 중간에 끊겼으면 끊긴 데까지만 옮깁니다. "
            "language에는 원래 언어의 이름을 한국어로 적습니다(예: 영어).\n\n")  # fmt: skip
    if before:
        lead += "바로 앞 자막입니다. 옮기지 말고 뜻을 정하는 데만 쓰세요.\n" + "\n".join(before) + "\n\n"
    shape = {"type": "object", "properties": {"language": {"type": "string"}, "korean": {"type": "string"}}, "required": ["language", "korean"]}
    return {"model": D.WRITER, "store": False, "input": [{"type": "text", "text": f"{lead}옮길 말:\n{text}"}], "generation_config": {"thinking_level": "low"},
            "response_format": {"type": "text", "mime_type": "application/json", "schema": shape}}  # fmt: skip


def read(reply: dict) -> tuple[str, str]:
    try:
        got = json.loads(N._text(reply))
        korean = " ".join(got["korean"].split())
        assert re.search("[가-힣0-9]", korean) and re.fullmatch("[가-힣]{2,8}", got["language"])
        return got["language"], korean
    except (AssertionError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        raise G.GeminiError("옮긴 글을 읽을 수 없음") from None


class Dress:
    def __init__(self, show: Callable[[dict], None], ask: Callable[[dict], dict] | None = None, look: Callable | None = None):
        """look(때들, ms)은 그때의 화면을 이어 붙인 PNG를 준다. 없으면 이름표를 붙이지 않는다."""
        self.out, self.lock, self.count, self.last = show, threading.Lock(), 0, 0.0  # last는 앞 확정 글이 온 때(초)
        self.heard: list[tuple[float, dict]] = []  # (창의 가운데(초), 노래·말·음악 점수)
        self.sung: list[dict] = []  # 가사로 들렸지만 아직 짝이 없는 마지막 줄
        self.before: list[str] = []
        self.sent: list[float] = []
        self.pool, self.tell = ThreadPoolExecutor(2), {"asked": 0, "skipped": 0, "failed": 0}
        key = None if ask else G.read_key()
        self.ask = ask or (lambda body: G.ask(body, key, read, limit=LATE, again=0)["reply"])
        self.model = yamnet.load() if "song" in ON else None
        self.who = live_who.Voices(self.change, look if "speaker" in ON else None) if "turn" in ON else None

    def sound(self, blocks: Iterable[bytes]) -> Iterable[bytes]:
        """지나가는 소리를 그대로 넘기면서 노래인지 듣는다."""
        kept, at = b"", 0
        for block in blocks:
            if self.who:
                self.who.sound(block)
            if self.model:
                kept += block
                while len(kept) >= N.WIN * 2:
                    got = yamnet.window(self.model, kept[: N.WIN * 2], yamnet.SONG)
                    self.hear((at + N.WIN / 2) / G.SR, got or {})
                    kept, at = kept[N.HOP * 2 :], at + N.HOP
            yield block

    def hear(self, at: float, got: dict) -> None:
        self.heard = [*(x for x in self.heard if x[0] > at - SPAN - 5), (at, got)]

    def singing(self, a: float, b: float) -> bool:
        """a~b초에 음악이 흐르고 말보다 노래로 들리는지. 기준은 올린 영상과 같다."""
        near = [x for t, x in self.heard if a <= t <= b]
        mean = lambda g: sum(x.get(g, 0) for x in near) / max(1, len(near))  # noqa: E731
        return mean("music") >= D.MUSIC and mean("sing") > mean("talk")

    def send(self, row: dict) -> None:
        with self.lock:
            self.out(dict(row))

    def change(self, row: dict, new: dict) -> None:
        """이미 나간 줄을 고쳐 같은 id로 다시 낸다. 번역과 말한 사람은 다른 스레드에서 정해지므로 함께 잠근다."""
        with self.lock:
            row |= new
            self.out(dict(row))

    def show(self, r: dict) -> None:
        if not r["final"]:
            return self.send(r)
        begin, self.last = max(self.last - BEHIND, r["at"] - SPAN), r["at"]
        song = "song" in ON and self.singing(begin, r["at"] - BEHIND)
        for other, text in parts(r["text"]) if "translate" in ON else [(False, r["text"])]:
            self.count += 1
            row = r | {"id": self.count, "text": text}
            if song:  # 한 줄만으로는 믿지 않는다. 다음 줄도 가사면 앞 줄까지 함께 붙인다
                if self.sung and r["at"] - self.sung[-1]["at"] < NEAR + SPAN:
                    row["song"] = True
                    if not self.sung[-1].get("song"):
                        self.sung[-1]["song"] = True
                        self.send(self.sung[-1])
                self.sung = [row]
            self.send(row)
            if self.who and not song:
                self.who.add(row, other, begin)
            if other:
                self.sent = [t for t in self.sent if t > time.monotonic() - 61]
                if len(self.sent) >= PER_MINUTE:
                    self.tell["skipped"] += 1
                else:
                    self.sent.append(time.monotonic())
                    self.tell["asked"] += 1
                    self.pool.submit(self.translate, row, self.before[-BEFORE:])
            self.before = [*self.before[-BEFORE:], text]

    def translate(self, row: dict, before: list[str]) -> None:
        try:
            language, korean = read(self.ask(request(row["text"], before)))
        except Exception:  # noqa: BLE001  번역 하나가 실패해도 자막은 원래 글로 이미 나갔다
            self.tell["failed"] += 1
            return
        self.change(row, {"original": row["text"], "text": korean, "language": language})

    def close(self) -> dict:
        self.pool.shutdown()
        return self.tell | (self.who.close() if self.who else {})
