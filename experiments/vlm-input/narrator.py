"""화면 공유를 분석하는 동안 해설을 바로 목소리로 바꾸고, 늦춰 보는 시청자 화면에 넣을 자리를 고른다. live.py --voice가 쓴다.

화면(web/viewer.js)은 공유한 화면을 delay초 늦게 틀면서, 여기서 고른 자리에 목소리를 얹는다.
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, Queue

import voice
from common import save
from finish import blank, keep
from onair import REST, choose
from vlm import BAD

LEAD = 1.5  # 자리를 고른 뒤 화면이 목소리를 받아 틀 준비를 할 때까지


class Narrator:
    def __init__(self, out, speak, delay, now, fit=voice.fit):
        """now()는 방송이 시작된 뒤로 흐른 초. 시청자는 그보다 delay초 앞을 보고 있다."""
        self.out, self.speak, self.delay, self.now, self.fit = out, speak, delay, now, fit
        self.rows, self.placed, self.waiting, self.box = [], [], 0, Queue()
        self.dead, self.good, self.bad = None, False, 0
        self.pool = ThreadPoolExecutor(1)  # 차례로 만든다. 묶음은 12초보다 자주 오지 않고 목소리는 10초 안에 온다

    def ask(self, bundle, answer):
        self.waiting += 1
        self.pool.submit(self.work, bundle, answer)

    def work(self, bundle, answer):
        row = blank(bundle, answer) | {"live": self.delay}
        try:
            self.place(bundle, row)
        except voice.Failed as why:
            row.update(state="voiceless", why=str(why))
        except Exception as why:  # 해설 하나 때문에 다음 해설까지 멈추면 안 된다
            row.update(state="voiceless", why=f"목소리를 넣다가 멈췄습니다: {type(why).__name__}")
            print(f"{type(why).__name__}: {why}", file=sys.stderr, flush=True)
        self.rows.append(row)
        try:
            save(self.out / "narration.json", self.rows)
        except OSError as why:
            print(f"해설을 적지 못함: {why.strerror}", file=sys.stderr, flush=True)
        self.box.put(row)

    def make(self, text):
        if not self.speak:
            raise voice.Failed("목소리를 만들지 않도록 골랐습니다.")
        if self.dead:  # 키나 모델이 틀렸으면 더 불러도 같다
            raise self.dead
        try:
            clip = self.speak(text)
            self.good = True
            return clip
        except voice.Failed as why:
            self.bad += why.bad
            if why.final or self.bad >= BAD and not self.good:
                self.dead = why
            raise

    def place(self, bundle, row):
        begun = time.monotonic()
        clip = self.make(row["text"])
        row["voice_took"] = round(time.monotonic() - begun, 2)
        file = self.out / "voice" / f"{bundle['n']:03d}.wav"
        file.parent.mkdir(exist_ok=True)
        soon = self.now() - self.delay + LEAD  # 시청자가 아직 보지 않은 첫 시각
        rooms = self.rooms(bundle["slots"])
        spot, _ = choose(rooms, clip, soon, self.fit)
        if spot:
            at, clip = spot
        keep(file, clip, voice.RATE)
        row["file"], row["length"] = file.name, round(len(clip) / voice.RATE, 2)
        if spot:
            row.update(state="placed", start=round(at, 2), end=round(at + len(clip) / voice.RATE, 2), behind=0.0)
            self.placed.append((row["start"] - REST, row["end"] + REST))
        elif choose(bundle["slots"], clip, 0.0, self.fit)[0] is None:
            row.update(state="long", why="해설할 자리보다 깁니다.")
        elif choose(rooms, clip, 0.0, self.fit)[0]:
            last = max(s["end"] for s in rooms) - len(clip) / voice.RATE / voice.FASTEST  # 여기까지는 시작했어야 들어간다
            row.update(state="late", behind=round(max(0.1, soon - last), 1), why="목소리가 완성됐을 때 시청자 화면이 이미 넣을 자리를 지났습니다.")
        else:
            row.update(state="overlap", why="앞 해설이 끝나지 않아 들어갈 자리가 없습니다.")

    def rooms(self, slots):
        """앞서 넣은 해설을 뺀 자리. 답은 차례가 바뀌어 올 수 있어 넣은 곳을 모두 본다."""
        for a, b in self.placed:
            slots = [{"start": x, "end": y} for s in slots for x, y in ((s["start"], min(s["end"], a)), (max(s["start"], b), s["end"])) if y > x]
        return slots

    def take(self):
        """끝난 해설들. 삽입하지 못한 것도 까닭과 함께 준다."""
        done = []
        while True:
            try:
                done.append(self.box.get_nowait())
            except Empty:
                return done
            self.waiting -= 1

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
