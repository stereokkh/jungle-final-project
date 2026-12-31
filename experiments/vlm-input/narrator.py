"""화면 공유를 분석하는 동안 해설을 바로 목소리로 바꾸고, 늦춰 보는 시청자 화면에 넣을 자리를 고른다. live.py --voice가 쓴다.

화면(web/viewer.js)은 공유한 화면을 delay초 늦게 틀면서, 여기서 고른 자리에 목소리를 얹는다.
자리는 묶음 안에서만 찾지 않는다. 시청자가 아직 보지 않은 delay초 전체에서 말이 없는 곳을 찾고, 없으면 새로 들리는 곳까지 기다린다.
"""

import statistics
import sys
import threading
import time
from collections import deque
from concurrent.futures import CancelledError, ThreadPoolExecutor
from queue import Empty, Queue

import voice
from common import lines, save
from finish import STATES, blank, keep, wav
from onair import EARLY, REST, settle
from vlm import BAD, MOST

WHY = {"김": "해설할 자리보다 깁니다.", "늦음": "목소리가 완성됐을 때 시청자 화면이 이미 넣을 자리를 지났습니다.", "겹침": "다른 해설이 있어 들어갈 자리가 없습니다."}
SPARE = "구글 목소리를 제때 만들지 못해 윈도우 목소리로 말했습니다."
LEAD = 0.8  # 자리를 고른 뒤 화면이 목소리를 받아 틀 준비를 할 때까지
PATIENCE = 15.0  # 말하려던 시각이 이만큼 지날 때까지 자리를 찾는다. 더 지나면 지금 화면과 다른 이야기가 된다
USUAL = 5.0  # 답과 목소리에 걸리는 초를 아직 재지 못했을 때


def without(slots, taken):
    """slots에서 이미 놓은 해설과 그 앞뒤를 뺀 곳들."""
    for a, b in taken:
        slots = [{"start": x, "end": y} for s in slots for x, y in ((s["start"], min(s["end"], a - REST)), (max(s["start"], b + REST), s["end"])) if y > x]
    return slots


class Narrator:
    def __init__(self, out, speak, delay, now, fit=voice.fit, quiet=None, spare=None):
        """now()는 방송이 시작된 뒤로 흐른 초. 시청자는 그보다 delay초 앞을 보고 있다.

        quiet(초)는 그때부터 지금까지 말이 없는 곳들과 방송이 끝난 시각(Live.quiet). 없으면 묶음의 자리만 쓴다.
        spare는 speak가 안 될 때 대신 쓰는 목소리.
        """
        self.out, self.speak, self.delay, self.now, self.fit, self.quiet, self.spare = out, speak, delay, now, fit, quiet, spare
        self.rows, self.placed, self.waiting, self.box, self.took = [], [], 0, Queue(), deque(maxlen=10)
        self.dead, self.good, self.bad = None, False, 0
        self.items, self.turn, self.closed = [], threading.Condition(), False
        self.voices = ThreadPoolExecutor(2 * MOST)  # 앞 묶음의 목소리가 늦어도 다음 묶음의 것을 바로 만든다
        threading.Thread(target=self.work, daemon=True).start()

    def usual(self):
        """15초가 찬 뒤 시청자 화면에서 말할 수 있을 때까지 보통 걸리는 초."""
        return 1.0 + (statistics.median(self.took) if self.took else USUAL) + LEAD

    def seen(self):
        """시청자가 아직 보지 않은 첫 시각."""
        return self.now() - self.delay + LEAD

    def ask(self, bundle, answer, first=1):
        """first: answer의 첫 해설이 묶음에서 몇 번째인가. 답이 나오는 대로 나눠 줄 때 쓴다."""
        new = []
        for k, one in enumerate(lines(answer), first):
            self.waiting += 1
            row = blank(bundle, answer, k, one) | {"live": self.delay}
            new.append({"bundle": bundle, "line": one, "row": row, "made": None if one.get("heard") else self.voices.submit(self.make, one["text"])})
        with self.turn:
            self.items = sorted([*self.items, *new], key=lambda x: (x["row"]["n"], x["line"]["at"] or 0.0, x["row"]["k"]))
            self.turn.notify()

    def work(self):
        while True:
            with self.turn:
                while not self.items and not self.closed:
                    self.turn.wait()
                if self.closed:
                    return
                items = list(self.items)
            before = False  # 목소리나 조용한 곳을 아직 기다리는 앞 해설이 있나
            for i, one in enumerate(items):
                at = one["line"]["at"]
                if one["made"] and not one["made"].done():
                    before = True
                elif not before or at is None or self.seen() >= at - 1 or not one["made"]:  # 급하지 않으면 앞 해설부터 놓는다
                    if self.settle(one, [x["line"] for x in items[i + 1:] if x["made"]]):
                        with self.turn:
                            self.items.remove(one)
                    else:
                        before = True
            time.sleep(0.05)

    def settle(self, one, later):
        """해설 하나를 끝냈으면 참. 넣을 곳이 아직 없으면 거짓이고, 조금 뒤에 다시 본다."""
        row = one["row"]
        try:
            if one["made"] and not self.place(one["bundle"], row, one["line"], one["made"], later):
                return False
        except CancelledError:
            return True
        except voice.Failed as why:
            row.update(state="voiceless", why=str(why))
        except Exception as why:  # 해설 하나 때문에 다음 해설까지 멈추면 안 된다
            row.update(state="voiceless", why=f"목소리를 넣다가 멈췄습니다: {type(why).__name__}")
            print(f"{type(why).__name__}: {why}", file=sys.stderr, flush=True)
        self.rows = sorted([*self.rows, row], key=lambda r: (r["n"], r["k"]))
        try:
            save(self.out / "narration.json", self.rows)
        except OSError as why:
            print(f"해설을 적지 못함: {why.strerror}", file=sys.stderr, flush=True)
        self.box.put(row)
        return True

    def make(self, text):
        """(소리, 걸린 초, 대신한 목소리인가)"""
        if not self.speak:
            raise voice.Failed("목소리를 만들지 않도록 골랐습니다.")
        if self.dead:  # 키나 모델이 틀렸으면 더 불러도 같다
            raise self.dead
        begun = time.monotonic()
        try:
            clip = self.speak(text)
            self.good = True
            return clip, round(time.monotonic() - begun, 2), False
        except voice.Failed as why:
            self.bad += why.bad
            if why.final or self.bad >= BAD and not self.good:
                self.dead = why
            if self.dead or not self.spare:
                raise
            try:
                return self.spare(text), round(time.monotonic() - begun, 2), True
            except voice.Failed:
                raise why from None

    def place(self, bundle, row, line, made, later):
        clip, row["voice_took"], spare = made.result()
        at, soon = line["at"], self.seen()
        want = max((s["end"] for s in bundle["slots"]), default=bundle["end"]) if at is None else min(max(at, bundle["start"]), bundle["sent"])  # 묶음을 벗어난 시각을 줄 때도 있다
        slots, over = self.quiet(min(want - EARLY, *(s["start"] for s in bundle["slots"]), want)) if self.quiet else (bundle["slots"], None)
        limit = want + PATIENCE if over is None else max(want, over) + PATIENCE  # 끝난 방송은 화면이 멈춘 채 남은 해설을 마저 들려준다
        if self.quiet and over is None:  # 아직 들리지 않은 뒤쪽에 말할 해설의 몫은 여기서 남기지 않아도 된다
            later = [x for x in later if x["at"] is not None and slots and x["at"] <= slots[-1]["end"]]
        room = without(slots, self.placed)
        free = max((r["end"] + REST for r in self.rows if r["n"] == row["n"] and r["state"] == "placed" and (r["want"] or 0.0, r["k"]) < (row["want"] or 0.0, row["k"])), default=0.0)
        spot, why = settle(room, line, clip, soon, free, self.fit, later) if room else (None, "겹침")
        if spot and self.quiet and spot[0] > limit:
            spot, why = None, "늦음"
        if not spot and self.quiet and over is None and soon < limit:
            return False
        if spot:
            begin, clip = spot
        file = self.out / "voice" / wav(row)
        file.parent.mkdir(exist_ok=True)
        keep(file, clip, voice.RATE)
        row["file"], row["length"] = file.name, round(len(clip) / voice.RATE, 2)
        self.took.append((row["answer_took"] or 0) + row["voice_took"])
        if spot:
            late = 0.0 if at is None or begin <= at else max(0.0, min(begin, soon) - at)  # 목소리가 늦어 미룬 만큼. 말을 피해 미룬 것은 세지 않는다
            row.update(state="placed", start=round(begin, 2), end=round(begin + len(clip) / voice.RATE, 2), behind=round(late, 2), why=SPARE if spare else "")
            self.placed.append((row["start"], row["end"]))
            return True
        if why == "늦음":
            last = max((s["end"] for s in slots), default=want) - len(clip) / voice.RATE / voice.FASTEST  # 여기까지는 시작했어야 들어간다
            row["behind"] = round(max(0.1, soon - last), 1)
        row.update(state=STATES[why], why=WHY[why])
        return True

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
        with self.turn:
            self.closed = True
            self.turn.notify()
        self.voices.shutdown(wait=False, cancel_futures=True)
