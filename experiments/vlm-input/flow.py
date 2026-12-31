"""묶음을 어디서 자를지, 해설할 자리가 있는지, VLM이 전에 무엇이라 답했는지. 그림 없이 시각과 글만 다룬다."""

import sys

from common import EXPERIMENTS

sys.path.append(str(EXPERIMENTS / "live-caption"))
from rules import END, GAP, LONGEST  # noqa: E402

DELAY = 15.0  # 시청자가 늦게 보는 시간. 이만큼 차면 VLM에 넘긴다
STEP = 5.0  # 시청자 화면을 틀 때 넘기는 간격. 그래도 VLM은 최근 DELAY초를 본다
LOOK_BACK = 3.0  # 찼을 때 자를 곳을 찾아 돌아보는 길이
THINK = 5.0  # 넘긴 뒤 해설 소리가 나올 때까지. 아직 재지 못한 임시값이다
SLOT = 2.0  # 해설을 넣을 수 있는 가장 짧은 자리
MARGIN = 0.3  # 말의 앞뒤로 비워 두는 시간
RECENT = 3  # 답을 그대로 다시 보여 주는 묶음 수


def unfinished(speech, now, voices=()):
    """끝맺지 않았고 곧 이어지는 말들. now까지 들은 것만 보고 정한다.

    받아쓰기는 말이 끝나야 나온다. 지금 하고 있는 말은 목소리(voices)로만 안다.
    """
    speech = sorted((s for s in speech if s["start"] < now), key=lambda s: s["start"])
    out = []
    for s in speech:
        # 말하는 사이에 끝난 다른 사람의 맞장구는 이어지는 말이 아니다
        after = [max(x["start"], s["end"]) for x in speech if x["start"] > s["start"] and x["end"] > s["end"]]
        after += [v["start"] for v in voices if s["end"] - 0.05 <= v["start"] < now]
        until = min(after, default=now)
        resumed = until - s["end"] <= GAP if after else now - s["end"] < GAP
        if s["end"] <= now and not END.search(s["text"].strip()) and resumed:
            out.append({**s, "until": until})
    return out


def choose_cut(start, now, times, speech, voices, hits=(), scenes=(), span=DELAY):
    """now에 다 찼을 때 (자를 시각, 까닭). 말하는 중이거나 정한 칸의 그림이 바뀌는 순간을 피하고, 되도록 장면이 바뀐 곳에서 자른다."""
    speech = [s for s in speech if s["start"] < now]
    voices = [v for v in voices if v["start"] < now]
    pending = unfinished(speech, now, voices)

    def trouble(t):
        if any(v["start"] < t < v["end"] for v in [*voices, *speech]):
            return 3
        if any(s["end"] <= t <= s["until"] and t - s["end"] < GAP for s in pending):
            return 2
        return int(any(hit - 0.3 <= t <= hit + 1.0 for hit in hits))

    spots = [t for t in times if max(start + span - min(LOOK_BACK, span * 0.3), start + 1) <= t < now] + [now]
    marks = {t: trouble(t) for t in spots}
    best = min(marks.values())
    if best >= 2:
        return now, f"말이 계속 이어져서 {span:.0f}초에 자름"
    good = [t for t in spots if marks[t] == best]
    if changed := [t for t in good if t in scenes]:
        return changed[-1], "장면이 바뀐 곳에서 자름"
    if marks[now] >= 2:
        return good[-1], "말이 없는 곳에서 자름"
    if marks[now] > best:
        return good[-1], "정한 칸의 그림이 바뀌기 전에 자름"
    return good[-1], f"{span:.0f}초가 차서 자름"


def hold(speech, start, cut, now, voices=()):
    """cut 전에 끝났지만 문장이 끝나지 않아 다음 묶음으로 통째로 넘길 말들. 한 번 넘긴 말은 또 넘기지 않는다."""
    pending = {(s["start"], s["end"]): s["until"] for s in unfinished(speech, now, voices)}
    held, edge = [], None
    for s in sorted((s for s in speech if s["end"] <= cut), key=lambda s: -s["start"]):
        if any(x["start"] < s["start"] and s["end"] < x["end"] <= cut for x in speech):
            continue  # 다른 사람이 말하는 사이에 끝난 맞장구
        until = pending.get((s["start"], s["end"]))
        joined = until is not None and edge in (None, until)
        if not joined or s["start"] < start or cut - s["start"] > LONGEST:
            break
        held.append(s)
        edge = s["start"]
    return held


def find_slots(voices, start, end, shortest=SLOT):
    """start~end에서 말이 없는 shortest초 이상인 곳. end 뒤는 아직 듣지 못했으므로 비워 둘 곳도 알 수 없다."""
    slots, at = [], start
    for v in sorted((v for v in voices if v["start"] < end and v["end"] + MARGIN > start), key=lambda v: v["start"]):
        if v["start"] - MARGIN - at >= shortest - 1e-6:
            slots.append({"start": round(at, 2), "end": round(v["start"] - MARGIN, 2)})
        at = max(at, v["end"] + MARGIN)
    if end - at >= shortest - 1e-6:
        slots.append({"start": round(at, 2), "end": round(end, 2)})
    return slots


class History:
    """VLM의 지난 답. 최근 것은 그대로, 그 앞은 답과 함께 받은 메모 하나로 들고 있어 방송이 길어져도 늘지 않는다."""

    def __init__(self, keep=RECENT):
        self.recent, self.memo, self.memo_of, self.keep = [], "", 0, keep

    def ask(self, n, start, end):
        self.recent.append({"n": n, "start": start, "end": end, "say": None, "memo": ""})
        while len(self.recent) > self.keep:
            old = self.recent.pop(0)
            if old["say"] is not None and old["memo"]:  # 답이 중간에 끊기면 메모가 없다. 앞의 것을 계속 쓴다
                self.memo, self.memo_of = old["memo"], old["n"]

    def save(self, n, say, memo):
        """답이 왔다. memo는 그 묶음까지의 상황을 VLM이 새로 줄여 쓴 것이다."""
        for one in self.recent:
            if one["n"] == n:
                one.update(say=say, memo=memo)
                return
        if n > self.memo_of and memo:  # 너무 늦게 와서 그대로 보여 줄 때는 지났지만, 메모로는 쓸 수 있다
            self.memo, self.memo_of = memo, n

    def look(self):
        return {"memo": self.memo, "recent": [{k: x[k] for k in ("n", "start", "end", "say")} for x in self.recent]}
