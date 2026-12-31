"""공유한 화면 하나를 실시간으로 보고 들으며 15초마다 VLM에 넘길 묶음을 만든다. server.py가 켠다.

표준 입력으로 그림(J, JPEG), 소리(S, 16kHz 한 채널 int16), 살아 있다는 신호(P), 탐지 범위 설정(C, JSON)을 받는다. 입력이 끊기면 남은 것을 묶고 끝낸다.
묶음에 들어가는 프레임은 out/<이름>/에 남는다. --record를 주면 본 그림(video.mkv), 들은 소리(sound.pcm), 읽은 글자(ocr.jsonl)도 모두 남긴다.
"""

import argparse
import json
import os
import queue
import statistics
import subprocess
import sys
import threading
import time
from collections import deque
from contextlib import suppress

import cv2
import numpy as np

import voice
from bundle import SHORT_SOUND, WIDTH, Bundler
from common import DATA, HERE, LOOK, group_areas, python, save
from flow import DELAY, MARGIN, SLOT, STEP, THINK, find_slots
from listen import HEAD, SR, Tape, messages, say
from narrator import Narrator
from pixels import Pixels
from record import Film
from share import kill
from vlm import TIMEOUT, teller

LISTEN = python("live-narration", "small", "claude")
WAIT = 2.5  # 15초가 찬 뒤 아직 듣고 읽는 중인 것을 기다리는 가장 긴 시간
LAG = 1.5  # 화면 글자는 이만큼 전까지만 읽었으면 넘긴다. 그 뒤에 나타난 글은 다음 묶음에 들어간다
SILENT = 10.0  # 화면도 소리도 이만큼 오지 않으면 공유가 끊긴 것으로 본다


class Helper:
    """listen.py 하나."""

    def __init__(self, role, box):
        self.role = role
        self.run = subprocess.Popen([str(LISTEN), "-W", "ignore", str(HERE / "listen.py"), role], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE,
                                    env={**os.environ, "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"})
        threading.Thread(target=self.receive, args=(box,), daemon=True).start()

    def receive(self, box):
        for line in self.run.stdout:
            box.put((self.role, json.loads(line)))
        box.put((self.role, None))

    def give(self, kind, t, body):
        try:
            self.run.stdin.write(HEAD.pack(kind, t, len(body)) + body)
            self.run.stdin.flush()
        except OSError:
            pass  # 멈춘 것은 receive가 알린다

    def end(self):
        try:
            self.run.stdin.close()
        except OSError:
            pass


class Known:
    back = 10.0  # 앞 묶음부터 떠 있던 글인지 보려고 이만큼 앞까지 들고 있는다
    before = ()  # 앞 묶음을 닫을 때 알고 있던 소리들
    """세 프로세스가 지금까지 알아낸 것. 묶음을 닫을 때 Bundler가 보는 모양으로 바꿔 준다."""

    def __init__(self):
        self.shots, self.sounds, self.voices, self.spoken = deque(), [], [], []
        self.heard, self.talking, self.read, self.naming = 0.0, None, -1.0, {}
        self.given = -1.0  # 앞 묶음을 닫을 때 여기까지의 화면 글자를 알고 있었다

    def take(self, what, speech):
        if "text" in what:
            self.voices.append({"start": what["start"], "end": what["end"]})
            self.spoken.append(self.voices[-1])  # voices는 묶음마다 버린다. 이것은 늦은 해설의 자리를 찾을 때 쓴다
            if what["text"]:
                one = {"start": what["start"], "end": what["end"], "who": "화자 모름", "text": what["text"]}
                speech.append(one)
                self.naming[one["start"]] = one
                return one
        elif "voice" in what:
            one = self.naming.pop(what["voice"], None)
            if one and what["who"]:
                one["who"] = f"화자 {what['who']}"
        elif "sounds" in what:
            self.sounds = what["sounds"]
        elif "heard" in what:
            self.heard, self.talking = what["heard"], what["talking"]
        elif "read" in what:
            self.read = what["read"]
            self.shots.append((what["read"], what["lines"]))
        return None

    def speaking(self):
        now = [{"start": self.talking, "end": float("inf")}] if self.talking is not None else []
        return [*self.voices, *now]

    def texts(self, start):
        """아직 넘기지 않은 화면 글자. 앞 묶음부터 떠 있던 글은 앞에서 넘겼으므로 뺀다."""
        while self.shots and self.shots[0][0] < start - self.back:
            self.shots.popleft()
        if not self.shots:
            return []
        times = [t for t, _ in self.shots]
        gaps = [b - a for a, b in zip(times, times[1:])] or [0.5]
        step = statistics.median(gaps)
        # screen_text.group은 1초 + step/2까지 못 읽은 것을 이어 준다. 읽기가 밀려 더 벌어졌어도 바로 다음에 읽은 것과는 이어지게 한다
        wide = max(step, 2 * (min(max(gaps), 4.0) - 1) + 0.01)
        first = times[0]
        rows = group_areas([(t - first, lines) for t, lines in self.shots], wide, times[-1] - first + wide)
        rows = [{**r, "start": round(r["start"] + first, 2), "end": round(r["end"] + first - wide + step, 2)} for r in rows]
        return [r for r in rows if r["start"] >= start or r["start"] > self.given]

    def noises(self, start):
        """아직 넘기지 않은 소리. 긴 소리는 앞 묶음에서 넘긴 부분을 잘라 낸다. 앞 묶음을 닫은 뒤에야 알게 된 짧은 소리는 이번에 넣는다."""
        out = []
        for s in self.sounds:
            if s["start"] >= start:
                out.append(dict(s))
            elif s["end"] - s["start"] > SHORT_SOUND and s["end"] > start:
                out.append({**s, "start": start})
            elif s["end"] - s["start"] <= SHORT_SOUND and s["end"] > start - 3 and not any(x["text"] == s["text"] and abs(x["start"] - s["start"]) < 1 for x in self.before):
                out.append(dict(s))
        return out


class Live:
    teller = None  # Gemini에 묶음을 보내는 것. server.py를 --vlm으로 켰을 때만 있다
    patient = False  # 첫 그림이 올 때까지 끝없이 기다리는지. worker.py가 방송 전에 켜 둘 때
    custom = None  # 지금 쓰는 탐지 범위. None이면 기본 방식
    over = None  # 방송이 끝난 시각
    span = DELAY  # VLM에 넘기는 간격
    narrator = None  # 해설을 바로 목소리로 바꾸는 것. 화면에 시청자 화면을 틀 때만 있다
    film = heard = texts = None  # 돌아볼 때 쓰는 녹화: 본 그림, 들은 소리, 읽은 글자

    def __init__(self, out, every):
        from objects import Objects

        self.out, self.every, self.teller = out, every, teller(out)
        self.box, self.known, self.tape = queue.Queue(), Known(), Tape()
        self.helpers = {role: Helper(role, self.box) for role in ("hear", "voice", "read")}
        self.objects, self.pixels = Objects(), Pixels([])
        self.wanted = deque()  # 새로 받아 아직 쓰지 않은 탐지 범위
        left = set(self.helpers)
        while left:
            try:
                role, what = self.box.get(timeout=120)
            except queue.Empty:
                what = None
            if what is None:
                self.close()
                raise SystemExit("말과 글자를 읽는 프로그램이 켜지지 않았습니다.")
            left.discard(role)
        self.picture, self.sound_at, self.last, self.ended = None, None, time.monotonic(), False
        self.begun, self.bundler, self.reading, self.looks, self.found = None, None, False, deque(), []
        self.took = {"objects": deque(maxlen=600), "pixels": deque(maxlen=600), "bundle": deque(maxlen=600)}
        self.line = deque()  # 보았지만 아직 묶음에 넣지 않은 프레임
        self.turn, self.next, self.trouble = threading.Condition(), None, None

    # ---- 받기 ----

    def receive(self):
        for kind, at, body in messages():
            self.last = time.monotonic()
            if kind == b"C":
                self.wanted.append(json.loads(body))
                continue
            if self.begun is None:
                if kind != b"J":
                    continue  # 시각은 첫 그림부터 센다
                self.begun = self.last
            if kind == b"J":
                self.picture = body
            elif kind == b"S":
                self.sound(body, at)
        self.ended = True

    def sound(self, body, at=0.0):
        """소리는 표본 수로 시각을 센다. 중간에 끊긴 만큼은 조용한 소리로 채워 그림과 맞춘다.

        보낸 쪽이 시작 시각(at)을 적었으면 늦게 와도 그 자리에 놓는다. 0이면 지금 난 소리로 본다.
        """
        now = time.monotonic() - self.begun
        gap = (at or now - len(body) / 2 / SR) - len(self.tape) / SR
        if at and gap < -0.02:
            body = body[int(-gap * SR) * 2:]  # 이미 받은 부분
        if gap > (0.02 if at else 0.5):
            self.hand(bytes(int(gap * SR) * 2))
        self.hand(body)
        self.sound_at = now

    def hand(self, body):
        self.tape.add(np.frombuffer(body, np.int16).astype(np.float32) / 32768)
        self.write(self.heard, body)
        self.helpers["hear"].give(b"S", 0, body)

    # ---- 남기기 ----

    def record(self):
        run = subprocess.Popen([sys.executable, str(HERE / "record.py"), str(self.out / "video.mkv")], stdin=subprocess.PIPE,
                               stdout=subprocess.DEVNULL, env={**os.environ, "PYTHONUTF8": "1"})
        self.film = Film(run)
        self.heard, self.texts = (self.out / "sound.pcm").open("wb"), (self.out / "ocr.jsonl").open("w", buffering=1, encoding="utf-8")  # 갑자기 꺼져도 읽은 데까지 남게

    def write(self, file, what):
        """남기지 못해도 분석은 계속한다."""
        if file and not file.closed:
            try:
                file.write(what)
            except OSError as why:
                print(f"기록하지 못함: {why.strerror}", file=sys.stderr, flush=True)
                with suppress(OSError):  # 닫을 때 남은 것을 또 쓰려다 같은 오류가 난다
                    file.close()

    # ---- 보기 ----

    def change(self):
        """새로 받은 탐지 범위로 바꾼다. 정하지 않은 것은 기본 방식(화면 전체 글자, 화면 전체 물건, 픽셀 변화는 보지 않음)으로 돈다."""
        if not self.wanted:
            return
        while self.wanted:
            new = self.wanted.popleft()
        old, self.custom = self.custom or {}, new
        new = new or {}
        if old.get("ocr", []) != new.get("ocr", []):
            self.helpers["read"].give(b"C", 0, json.dumps(new.get("ocr", []), ensure_ascii=False).encode())
        if old.get("pixel", []) != new.get("pixel", []):
            self.pixels = Pixels(new.get("pixel", []))
        self.objects.area = new.get("object")

    def go(self):
        say(state="ready")
        threading.Thread(target=self.receive, daemon=True).start()
        while self.begun is None and not self.ended:
            if not self.patient and time.monotonic() - self.last > 60:
                raise SystemExit("화면이 들어오지 않았습니다.")
            while not self.box.empty():  # 며칠을 기다려도 쌓이지 않게 비우고, 돕는 프로그램이 죽었으면 바로 멈춘다
                if self.box.get_nowait()[1] is None and not self.ended:
                    raise SystemExit("말과 글자를 읽는 프로그램이 멈췄습니다.")
            time.sleep(0.02)
        if self.begun is None:
            raise SystemExit("화면이 들어오기 전에 멈췄습니다.")
        threading.Thread(target=self.find, daemon=True).start()
        seen, image, tick, told = None, None, 0, 0.0
        while not self.ended and time.monotonic() - self.last < SILENT:
            now = time.monotonic() - self.begun
            if now < tick / LOOK:
                self.pump(now)
                time.sleep(max(0, min(0.02, tick / LOOK - now)))
                continue
            self.change()
            tick = int(now * LOOK) + 1  # 밀리면 지난 것은 건너뛰고 지금 화면을 본다
            if self.picture is not seen:  # 화면이 안 바뀌면 브라우저가 새 그림을 주지 않는다. 앞 그림이 그대로 떠 있는 것이다
                seen = self.picture
                new = cv2.imdecode(np.frombuffer(seen, np.uint8), cv2.IMREAD_COLOR)
                image = image if new is None else new
            if image is None:
                continue
            self.look(round(now, 3), image, seen)
            self.pump(now)
            if now - told > 0.5:
                told = now
                self.tell(now)
        self.finish()

    def find(self):
        """물건은 픽셀 변화보다 훨씬 오래 걸려 따로 찾는다. 끝날 때마다 가장 새 프레임을 본다."""
        try:
            while True:
                with self.turn:
                    while self.next is None:
                        self.turn.wait()
                    one, image = self.next
                    self.next = None
                if one is None:
                    return
                tick = time.perf_counter()
                events = self.objects.feed(one["t"], image)
                self.took["objects"].append((time.perf_counter() - tick) * 1000)
                self.looks.append(one["t"])
                while self.looks[0] < one["t"] - 5:
                    self.looks.popleft()
                self.objects.rule.pace = max(4.0, min(LOOK, len(self.looks) / min(5, max(1, one["t"]))))
                one["events"] += events
                one.update(found=self.objects.found, changed=self.objects.changed, open=False)
        except BaseException as why:  # 여기서 멈춘 것을 본 줄기가 알아야 한다
            self.trouble = why

    def look(self, t, image, jpeg):
        tick = time.perf_counter()
        events = self.pixels.feed(t, image)
        self.took["pixels"].append((time.perf_counter() - tick) * 1000)
        # open이면 물건을 아직 찾는 중이다. 물건을 찾지 않고 지나간 프레임에는 found가 없다
        one = {"t": t, "events": list(events), "found": None, "changed": False, "open": True}
        with self.turn:
            if self.next:
                self.next[0]["open"] = False  # 볼 차례가 오기 전에 더 새 프레임이 왔다
            self.next = one, image
            self.turn.notify()
        high, wide = image.shape[:2]
        if self.bundler is None:
            self.bundler = Bundler(self.out, (wide, high), self.every, span=self.span)
            self.known.back += DELAY - self.span  # 자주 넘겨도 늘 떠 있는 글자를 가려낼 만큼은 들고 있는다
        sorter = self.bundler.reader.sorter
        sorter.w, sorter.h = wide, high  # 공유한 창의 크기는 중간에 바뀔 수 있다
        if self.film:
            self.film.show(t, jpeg)
        if wide > WIDTH:
            image = cv2.resize(image, (WIDTH, round(high * WIDTH / wide)), interpolation=cv2.INTER_AREA)
        one["image"] = image
        self.line.append(one)
        if not self.reading:  # 읽기는 1초쯤 걸리므로, 끝날 때마다 가장 새 화면을 준다
            self.reading, self.size = True, (wide, high)
            self.helpers["read"].give(b"J", t, jpeg)

    # ---- 묶기 ----

    def take(self):
        while True:
            try:
                role, what = self.box.get_nowait()
            except queue.Empty:
                return
            if what is None:
                if self.ended:
                    continue
                raise SystemExit("말과 글자를 읽는 프로그램이 멈췄습니다.")
            if "read" in what:
                self.reading = False
                if self.texts:
                    self.write(self.texts, json.dumps({"t": what["read"], "size": self.size, "lines": what["lines"]}, ensure_ascii=False) + "\n")
            if one := self.known.take(what, self.bundler.speech):
                clip = self.tape[int(one["start"] * SR):int(one["end"] * SR)]
                self.helpers["voice"].give(b"S", one["start"], (clip * 32767).astype(np.int16).tobytes())

    def pump(self, now):
        """본 프레임을 묶음에 넣는다. 15초가 차는 프레임에서만, 그때까지의 말과 글자를 다 알 때까지 기다린다."""
        if self.bundler is None:
            return
        if self.trouble:
            raise self.trouble
        self.take()
        self.answers()
        while self.line and not self.line[0]["open"]:
            t = self.line[0]["t"]
            closing = t - self.bundler.start >= self.bundler.span - 1e-6
            if closing and now - t < WAIT and not self.caught_up(t, now):
                return
            one = self.line.popleft()
            self.found = one["found"] if one["found"] is not None else self.found
            if closing:
                self.fill()
                if self.narrator:  # 시청자가 더 늦게 볼수록, 답이 빨리 올수록 묶음의 앞부분도 쓸 수 있다
                    self.bundler.think = min(THINK, DELAY - self.narrator.delay + self.narrator.usual())
            tick = time.perf_counter()
            done = self.bundler.feed(t, one["image"], self.found, one["events"], one["changed"])
            self.took["bundle"].append((time.perf_counter() - tick) * 1000)
            if done:
                self.known.given, self.known.before = self.known.read, list(self.known.sounds)
                self.known.voices = [v for v in self.known.voices if v["end"] > done["end"] - MARGIN - SLOT]
                done["late"] = round(max(0.0, time.monotonic() - self.begun - t), 2)
                self.save(t, True)
                say(bundle=done)
                if self.teller:
                    self.teller.ask(done)

    def answers(self):
        """온 해설을 알리고 목소리로 바꾸게 한다."""
        for one in self.teller.take(self.bundler) if self.teller else ():
            n, k, new = one.get("line") or one["answer"], one.pop("k", 1), one.pop("new", None)
            if "answer" in one:
                say(**one)
            if self.narrator and new:
                self.narrator.ask(next(b for b in self.bundler.buffers if b["n"] == n), {"lines": new, "took": one["took"]}, k)
        for row in self.narrator.take() if self.narrator else ():
            say(voice=row)

    def quiet(self, start):
        """start부터 지금까지 들은 것에서 말이 없는 곳들과, 방송이 끝난 시각(아직이면 None). narrator.py의 줄기에서 부른다.

        끝난 뒤는 계속 조용하다. 목소리가 들어가기만 하면 되므로 VLM에 알려 주는 자리보다 짧은 곳도 준다.
        """
        known, now = self.known, time.monotonic() - self.begun
        sound = self.sound_at is not None and now - self.sound_at < 2
        until = self.over + 60 if self.over is not None else min(now, known.heard - 0.7) if sound else now
        talking = known.talking
        voices = [*known.spoken[-300:], *([{"start": talking, "end": float("inf")}] if talking is not None and self.over is None else [])]
        return find_slots(voices, max(0.0, start), until, 1.0), self.over

    def caught_up(self, t, now):
        sound = self.sound_at is not None and now - self.sound_at < 2
        known = self.known
        return (not sound or known.heard - 0.7 >= t) and not known.naming and (known.read >= t - LAG)

    def fill(self):
        b = self.bundler
        b.texts, b.sounds, b.voices = self.known.texts(b.start), self.known.noises(b.start), self.known.speaking()

    def save(self, now, live):
        """묶음이 하나 끝날 때마다 화면이 볼 목록을 바꾼다."""
        speed = {k: {"median": round(float(np.median(v)), 1), "p95": round(float(np.percentile(v, 95)), 1)}
                 for k, v in self.took.items() if v}
        index = {"video": None, "live": live, "duration": round(now, 2), "every": self.every, "delay": DELAY, "span": self.span, "think": THINK,
                 "asked": sum(b["asked"] for b in self.bundler.buffers), "timing": {**speed, "unit": "프레임당 ms"},
                 "custom": self.custom, "buffers": self.bundler.buffers}
        save(self.out / "index.json", index)

    def tell(self, now):
        b = self.bundler
        say(state="on", t=round(now, 1), start=round(b.start, 1), bundles=len(b.buffers), frames=len(b.frames), events=[w["what"] for w, _ in b.waiting][-5:],
            looks=round(len(self.looks) / 5, 1), sound=self.sound_at is not None and now - self.sound_at < 3,
            read=round(now - self.known.read, 1) if self.known.read >= 0 else None,
            words=[s["text"] for s in b.speech][-3:], custom=(self.custom or {}).get("name", ""),
            pixels=self.pixels.now or None,
            vlm=self.teller and {"waiting": self.teller.waiting, "answers": self.teller.answers, "error": self.teller.error})

    def finish(self):
        say(state="ending")
        self.ended = True
        end = self.last - self.begun if self.last - self.begun > self.line_end() else self.line_end()
        for role in ("read", "hear"):
            self.helpers[role].end()
        until = time.monotonic() + 6
        while time.monotonic() < until and any(self.helpers[r].run.poll() is None for r in ("read", "hear")):
            self.take()
            self.answers()  # 끝나기를 기다리는 동안에도 시청자 화면은 흐른다
            time.sleep(0.05)
        self.take()
        self.helpers["voice"].end()
        until = time.monotonic() + 2
        while time.monotonic() < until and self.known.naming:
            self.take()
            self.answers()
            time.sleep(0.02)
        until = time.monotonic() + 3
        while any(one["open"] for one in self.line) and not self.trouble and time.monotonic() < until:
            self.answers()
            time.sleep(0.02)
        with self.turn:
            self.next = None, None
            self.turn.notify()
        for one in self.line:
            one["open"] = False
        self.pump(float("inf"))
        self.fill()
        last = self.bundler.finish(end)
        self.over = end
        self.save(end, False)
        if self.teller:
            self.teller.ask(last)
            if not self.narrator:
                self.teller.take(self.bundler, TIMEOUT + 2)
        until = time.monotonic() + TIMEOUT + 2 * voice.TIMEOUT
        while self.narrator and (self.teller.waiting or self.narrator.waiting) and time.monotonic() < until:
            self.answers()
            time.sleep(0.05)

    def line_end(self):
        return max(self.line[-1]["t"] if self.line else 0.0, self.bundler.times[-1] if self.bundler and self.bundler.times else 0.0)

    def close(self):
        if self.film:
            self.film.close()
        for file in (self.heard, self.texts):
            if file:
                with suppress(OSError):
                    file.close()
        for one in (self.teller, self.narrator):
            if one:
                one.close()
        for helper in self.helpers.values():
            helper.end()
        for helper in self.helpers.values():
            try:
                helper.run.wait(3)
            except subprocess.TimeoutExpired:
                kill(helper.run)
        if self.film:
            try:
                self.film.run.wait(30)
            except subprocess.TimeoutExpired:
                kill(self.film.run)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ask = argparse.ArgumentParser(description=__doc__)
    ask.add_argument("--name", required=True)
    ask.add_argument("--every", type=float, default=2.0)
    ask.add_argument("--patient", action="store_true", help="첫 그림을 끝없이 기다린다")
    ask.add_argument("--record", action="store_true", help="돌아볼 수 있게 본 것과 들은 것을 모두 남긴다")
    ask.add_argument("--voice", choices=("none", "windows", "gemini"), help="해설을 바로 목소리로 바꿔 시청자 화면에 넣을 자리를 고른다")
    ask.add_argument("--delay", type=float, default=20.0, help="시청자 화면이 방송보다 늦은 초")
    ask.add_argument("--step", type=float, help="VLM에 넘기는 간격(초). 시청자 화면을 틀면 5, 아니면 15")
    ask = ask.parse_args()
    out = DATA / "out" / ask.name
    out.mkdir(parents=True, exist_ok=True)
    say(state="loading")
    live = Live(out, ask.every)
    live.patient = ask.patient
    if ask.voice and live.teller:
        live.span, live.teller.flow = STEP, True
        live.narrator = Narrator(out, None if ask.voice == "none" else voice.careful(ask.voice, True), ask.delay, lambda: time.monotonic() - live.begun,
                                 quiet=live.quiet, spare=voice.windows if ask.voice == "gemini" and os.name == "nt" else None)
    live.span = ask.step or live.span
    try:
        if ask.record:
            live.record()
        live.go()
    finally:
        live.close()
    say(state="done")


if __name__ == "__main__":
    main()
