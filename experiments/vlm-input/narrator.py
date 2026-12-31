"""화면 공유를 분석하는 동안 해설을 바로 목소리로 바꾸고, 늦춰 보는 시청자 화면에 넣을 자리를 고른다. live.py --voice가 쓴다.

화면(web/viewer.js)은 공유한 화면을 delay초 늦게 틀면서, 여기서 고른 자리에 목소리를 얹는다.
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, Queue

import voice
from common import lines, save
from finish import STATES, blank, keep, wav
from onair import REST, SLOW, ready, settle
from vlm import BAD, MOST

WHY = {"김": "해설할 자리보다 깁니다.", "늦음": "목소리가 완성됐을 때 시청자 화면이 이미 넣을 자리를 지났습니다.", "겹침": "다른 해설이 있어 들어갈 자리가 없습니다."}
LEAD = 1.5  # 자리를 고른 뒤 화면이 목소리를 받아 틀 준비를 할 때까지


class Narrator:
    def __init__(self, out, speak, delay, now, fit=voice.fit):
        """now()는 방송이 시작된 뒤로 흐른 초. 시청자는 그보다 delay초 앞을 보고 있다."""
        self.out, self.speak, self.delay, self.now, self.fit = out, speak, delay, now, fit
        self.rows, self.placed, self.waiting, self.box = [], [], 0, Queue()
        self.dead, self.good, self.bad = None, False, 0
        self.voices, self.pool = ThreadPoolExecutor(MOST), ThreadPoolExecutor(1)  # 목소리는 한꺼번에 만들고, 자리는 말할 차례로 고른다

    def ask(self, bundle, answer):
        told = lines(answer)
        made = [None if one.get("heard") else self.voices.submit(self.make, one["text"]) for one in told]
        for i, one in enumerate(told):
            self.waiting += 1
            row = blank(bundle, answer, i + 1, one) | {"live": self.delay}
            self.pool.submit(self.work, bundle, row, one, made[i], [(x, m) for x, m in list(zip(told, made))[i + 1:] if m])

    def work(self, bundle, row, line, made, later):
        try:
            if made:
                self.place(bundle, row, line, made, later)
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
        begun = time.monotonic()
        try:
            clip = self.speak(text)
            self.good = True
            return clip, round(time.monotonic() - begun, 2)
        except voice.Failed as why:
            self.bad += why.bad
            if why.final or self.bad >= BAD and not self.good:
                self.dead = why
            raise

    def place(self, bundle, row, line, made, later):
        def seen():  # 시청자가 아직 보지 않은 첫 시각
            return self.now() - self.delay + LEAD

        if not ready(made, later, seen):
            raise voice.Failed(SLOW)
        clip, row["voice_took"] = made.result()
        file = self.out / "voice" / wav(row)
        file.parent.mkdir(exist_ok=True)
        soon, close = seen(), max((s["end"] for s in bundle["slots"]), default=0.0)
        free = max((b + REST for a, b in self.placed if a < close), default=0.0)  # 답은 묶음 순서대로 오지 않는다
        spot, why = settle(bundle["slots"], line, clip, soon, free, self.fit, [x for x, _ in later])
        if spot:
            at, clip = spot
        keep(file, clip, voice.RATE)
        row["file"], row["length"] = file.name, round(len(clip) / voice.RATE, 2)
        if spot:
            row.update(state="placed", start=round(at, 2), end=round(at + len(clip) / voice.RATE, 2), behind=0.0)
            self.placed.append((row["start"], row["end"]))
        elif why == "늦음":
            last = max(s["end"] for s in bundle["slots"]) - len(clip) / voice.RATE / voice.FASTEST  # 여기까지는 시작했어야 들어간다
            row["behind"] = round(max(0.1, soon - last), 1)
        if not spot:
            row.update(state=STATES[why], why=WHY[why])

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
        for pool in (self.voices, self.pool):
            pool.shutdown(wait=False, cancel_futures=True)
