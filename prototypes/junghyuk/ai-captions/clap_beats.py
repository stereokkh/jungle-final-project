"""박자를 맞춰 치는 박수를 찾아 자막에 칠 때마다의 시각을 붙인다. 화면은 그때마다 글씨를 잠깐 키웠다 되돌린다.

python clap_beats.py <영상> <자막.json>

왜: "박수 소리"라고만 쓰면 모두가 박자를 맞춰 치는지, 제각각 치는지 알 수 없다. 박자는 소리를 듣지 못하는 사람에게 가장 먼저 사라지는 정보다.
붙이는 칸은 beats: [ms, ...]이다. 영상의 시작부터 센 시각이고 줄 안에 있다. 제각각 치는 박수에는 붙이지 않는다.
묻지 않고 이 컴퓨터에서만 셈한다. 박수 자막이 없으면 아무것도 하지 않는다.
"""

import json
import sys
from itertools import pairwise
from pathlib import Path

import numpy as np

import quick_sfx as Q

G = Q.G
TEXTS = {"박수 소리", "환호 소리"}
HOP = 10  # 박자를 재는 간격(ms)
WIN, STEP = 500, 100  # 5초씩, 1초마다 옮기며 간격이 고른지 본다
FAST, SLOW = 22, 110  # 박수 사이로 볼 간격(칸). 0.22~1.1초
EVEN = 0.3  # 간격만큼 민 소리와 닮은 정도가 이 이상이어야 고르다고 본다
SAME = 0.08  # 이웃한 창의 간격이 이만큼 안에서 같아야 이어진 박자로 본다
NEAR = 7  # 예상한 때에서 이만큼(0.07초) 안의 가장 센 때를 박수로 본다
TRUST = 0.7  # 찾은 때들의 사이가 이 비율 넘게 고를 때만 박자로 본다. 뒤섞인 농구장 박수는 0.22와 0.4, 맞춰 친 공연 박수는 0.79 이상이었다 (2026-12-28)
LEAST = 6  # 이만큼은 이어져야 박자로 본다. 네다섯 번은 우연히 고를 수 있다
FILL = 6  # 한 박자가 이어지다 이만큼까지 빠진 박은 그 사이의 센 때로 채운다
LONG = 6  # 고른 창이 이만큼(약 10초) 이어질 때만 바뀌는 박자를 따라간다. 더 짧게 하면 박수가 아닌 곳의 헛박자가 27에서 38토막으로 늘었다 (2026-12-29)
TIGHT = 60  # 따라갈 때 간격을 지키는 힘. 클수록 간격이 고르고, 작을수록 센 자리를 밟는다
CALM = 450  # 커지는 사이를 이보다 좁히지 않는다(ms). 초당 약 2번이다. 더 빠른 박수는 두 번이나 세 번에 한 번만 커진다


def attacks(pcm):
    """0.01초마다 높은 소리(1.5~7kHz)가 갑자기 커진 정도. 손뼉은 말이나 노래보다 이 값이 튄다"""
    size, hop = 512, G.SR * HOP // 1000
    x = np.pad(np.asarray(pcm, "float32") / 32768, (size // 2, size))
    cells, look = np.lib.stride_tricks.sliding_window_view(x, size)[::hop], np.hanning(size)
    parts = [np.abs(np.fft.rfft(cells[i : i + 3000] * look))[:, 48:224].astype("float32") for i in range(0, len(cells), 3000)]  # 30초씩 셈해 긴 박수에도 램을 적게 쓴다
    loud = np.log(1e-4 + np.concatenate(parts))
    rise = np.maximum(np.diff(loud, axis=0, prepend=loud[:1]), 0).mean(1)
    rise = np.maximum(rise - np.convolve(rise, np.ones(41) / 41, "same"), 0)
    return np.convolve(rise, [0.25, 0.5, 1, 0.5, 0.25], "same")


def period(part) -> tuple[int, float]:
    """가장 고른 간격(칸)과 그만큼 밀었을 때 닮은 정도(0~1)"""
    w = part - part.mean()
    same = np.correlate(w, w, "full")[len(w) - 1 :]
    same = same / (same[0] + 1e-9) * len(w) / np.arange(len(w), 0, -1)
    high = min(SLOW, len(w) // 2)
    best = FAST + int(np.argmax(same[FAST:high]))
    half = round(best / 2)  # 두 박을 한 박으로 본 것이면 되돌린다
    if half >= FAST and same[half - 2 : half + 3].max() >= same[best] * 0.8:
        best = half - 2 + int(np.argmax(same[half - 2 : half + 3]))
    return best, float(same[best])


def beats(pcm) -> list[int]:
    """박자를 맞춰 친 때(ms, 소리의 처음부터). 고르지 않으면 []. 예: 0.6초마다 친 박수 5초 → [0, 600, 1200, ...]"""
    rise = attacks(pcm)
    if len(rise) < 200:  # 2초보다 짧으면 고른지 알 수 없다
        return []
    spans = [(a, min(a + WIN, len(rise))) for a in range(0, max(1, len(rise) - WIN + STEP), STEP)]
    found = [(a, b, *period(rise[a:b])) for a, b in spans if b - a >= 200]
    sure, more = steady(rise, found), fill(rise, found)
    new = []
    for i, t in enumerate(more):  # steady가 이미 찾은 박과 겹치는 것은 버린다
        gap = min(abs(t - more[j]) for j in (i - 1, i + 1) if 0 <= j < len(more))
        if all(abs(t - k) >= gap * 0.6 for k in sure):
            new.append(t)
    return [int(k) * HOP for k in sorted(sure + new)]


def steady(rise, found: list[tuple]) -> list[int]:
    """간격이 거의 바뀌지 않는 박(칸). 창마다 가장 센 자리를 고르고, 앞뒤 간격이 고른 것만 남긴다"""
    good = [f[3] >= EVEN for f in found]
    out: list[int] = []
    for i, (a, b, gap, _) in enumerate(found):
        beside = [j for j in (i - 1, i + 1) if 0 <= j < len(found) and good[j] and abs(found[j][2] - gap) <= gap * SAME]
        if not good[i] or (len(found) > 1 and not beside):
            continue
        part = rise[a:b]
        shift = max(range(gap), key=lambda s: part[s::gap].mean())
        for at in range(shift, len(part), gap):
            low = max(0, at - NEAR)
            hit = a + low + int(np.argmax(part[low : at + NEAR + 1]))
            if part[hit - a] >= part.mean() and all(abs(hit - k) >= gap * 0.6 for k in out):
                out.append(hit)
    if len(out) < LEAST:
        return []
    out = np.array(sorted(k for k in out if rise[k] >= np.median(rise[out]) * 0.4))  # 빈 자리에 억지로 놓은 박을 뺀다
    gaps, even = np.diff(out), []
    for i in range(len(out)):  # 앞뒤 세 박씩만 보고 고른지 정한다. 한 줄 안에서도 박자를 맞춰 치는 때와 제각각 치는 때가 섞인다
        near = gaps[max(0, i - 3) : i + 3]
        mid = np.median(near)
        even.append((np.abs(near - mid) <= mid * 0.12).mean() >= TRUST)
    done: list[int] = []
    for run in np.split(out, np.flatnonzero((gaps > SLOW * 2) | (np.diff(even) != 0)) + 1):
        if len(run) < LEAST or not even[int(np.searchsorted(out, run[0]))]:
            continue
        gap = float(np.median(np.diff(run)))
        done += run.tolist()
        for x, y in pairwise(run):
            n = round((y - x) / gap)
            if 2 <= n <= FILL + 1 and abs((y - x) / n - gap) <= gap * 0.1:
                for k in range(1, n):
                    low = round(x + (y - x) * k / n) - NEAR
                    done.append(low + int(np.argmax(rise[low : low + 2 * NEAR + 1])))
    return sorted(int(k) for k in done)


def follow(rise, gaps) -> list[int]:
    """센 자리를 밟으면서 간격이 gaps(칸마다 바라는 간격)와 가깝도록 한 줄로 잇는다. 간격이 조금씩 바뀌어도 따라간다"""
    push = rise / (rise.std() + 1e-9)
    best, back = push.copy(), np.full(len(push), -1)
    for t, gap in enumerate(gaps):
        k = np.arange(max(0, t - round(gap * 1.4)), t - round(gap * 0.7) + 1)
        if t < round(gap * 1.4) or not len(k):
            continue
        score = best[k] - TIGHT * np.log((t - k) / gap) ** 2
        j = int(np.argmax(score))
        if score[j] > 0:
            best[t], back[t] = push[t] + score[j], k[j]
    tail = min(len(push), round(gaps[-1]))
    t, out = len(push) - tail + int(np.argmax(best[-tail:])), []
    while t >= 0:
        out.append(t)
        t = int(back[t])
    return out[::-1]


def fill(rise, found: list[tuple]) -> list[int]:
    """고른 창이 LONG개 넘게 이어지는 곳의 박(칸). 박자가 느려지거나 빨라지면 steady는 간격이 어긋난 것으로 보고 버리므로 여기서 채운다"""
    runs: list[list[tuple]] = []
    for before, f in pairwise([None, *found]):
        if f[3] < EVEN:
            continue
        if before and before[3] >= EVEN and abs(before[2] - f[2]) <= min(before[2], f[2]) * SAME:
            runs[-1].append(f)
        else:
            runs.append([f])
    out: list[int] = []
    for run in runs:
        a, b = max(run[0][0], out[-1] + 1 if out else 0), run[-1][1]
        if len(run) < LONG or b - a < 200:
            continue
        gaps = np.interp(np.arange(a, b), [(x + y) / 2 for x, y, *_ in run], [f[2] for f in run])
        hits = [a + t for t in follow(rise[a:b], gaps)]
        weak = np.median(rise[hits]) * 0.4
        while hits and rise[hits[0]] < weak:
            hits.pop(0)
        while hits and rise[hits[-1]] < weak:
            hits.pop()
        hits = [t for t in hits if not out or t - out[-1] >= run[0][2] * 0.7]
        if len(hits) >= LEAST and (rise[hits] >= rise[a:b].mean()).mean() >= TRUST:
            out += hits
    return out


def calm(times: list[int]) -> list[int]:
    """CALM보다 촘촘한 박자는 고르게 솎는다. 예: 0, 260, 520, 780, 1040 → 0, 520, 1040"""
    if len(times) < 2:
        return times
    gap = float(np.median(np.diff(times)))
    keep: list[int] = []
    for t in times:
        if not keep or t - keep[-1] >= max(CALM, gap * (int(np.ceil(CALM / gap)) - 0.35)):
            keep.append(t)
    return keep


def add_beats(track: dict, sound: Path) -> int:
    """박수 자막마다 beats를 붙이고 그 수를 준다"""
    count = 0
    for c in track["cues"]:
        c.pop("beats", None)
        if c["cueType"] != "sfx" or c["text"] not in TEXTS:
            continue
        with sound.open("rb") as f:
            f.seek(c["startMs"] * G.SR // 1000 * 2)
            pcm = np.frombuffer(f.read((c["endMs"] - c["startMs"]) * G.SR // 1000 * 2), "<i2")
        times = [c["startMs"] + t for t in calm(beats(pcm)) if c["startMs"] + t < c["endMs"]]
        if times:
            c["beats"], count = times, count + 1
    return count


def main() -> None:
    video, path = map(Path, sys.argv[1:3])
    track = json.loads(path.read_text(encoding="utf-8"))
    if not any(c["cueType"] == "sfx" and c["text"] in TEXTS for c in track["cues"]):
        return print("박수 자막 없음")
    with G.sound_file(video) as sound:
        count = add_beats(track, sound)
    temp = path.with_name(path.name + ".tmp")  # 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다
    temp.write_text(json.dumps(track, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)
    print(f"박자를 맞춘 박수 {count}번:", ", ".join(f"{c['startMs'] / 1000:.1f}초부터 {len(c['beats'])}번" for c in track["cues"] if "beats" in c))


if __name__ == "__main__":
    main()
