"""박자를 맞춘 박수만 찾는지 만든 소리로 본다. 소리를 보내지 않는다"""
import tempfile
from pathlib import Path

import numpy as np

import clap_beats as B

r = np.random.default_rng(3)
SR = B.G.SR


def claps(times, seconds, noise=60, size=6000):
    """times(ms)마다 0.03초짜리 손뼉 소리"""
    x = r.normal(0, noise, SR * seconds)
    for t in times:
        a = int(t * SR / 1000)
        n = min(480, len(x) - a)
        x[a : a + n] += r.normal(0, size, n) * np.exp(-np.arange(n) / 120)
    return np.clip(x, -32768, 32767).astype("<i2")


even = [300 + 600 * i for i in range(16)]
got = B.beats(claps(even, 10))
assert len(got) >= 14 and all(min(abs(g - e) for e in even) <= 30 for g in got), got
assert B.beats(claps(sorted(r.uniform(0, 10_000, 150)), 10)) == []  # 여럿이 제각각 치는 박수
turn = np.cumsum([300] + [500] * 24 + np.linspace(540, 900, 20).tolist()).tolist()  # 0.5초 간격이다가 0.9초까지 느려진다
got = B.beats(claps(turn, 28))
assert np.mean([min(abs(g - e) for g in got) <= 40 for e in turn[4:-3]]) >= 0.9, got
part = [12_000 + 500 * i for i in range(16)]  # 제각각 치다가 12~20초에만 박자를 맞춘다
got = B.beats(claps(sorted(list(r.uniform(0, 11_500, 170)) + part), 20))
assert len(got) >= 12 and all(g >= 9000 for g in got), got  # 창이 5초라 경계는 2.5초까지 번진다
assert B.beats(claps([], 10)) == [] and B.beats(claps([300, 900], 1)) == []
assert B.calm([0, 260, 520, 780, 1040]) == [0, 520, 1040] and B.calm([0, 570, 1140]) == [0, 570, 1140]
assert B.calm([0, 180, 360, 540, 720, 900, 1080]) == [0, 540, 1080]
rough = np.cumsum(r.normal(480, 25, 60)).round().tolist()  # 사람이 치는 만큼 흔들리는 박자
assert min(np.diff(B.calm(rough))) >= B.CALM
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "a.pcm"
    p.write_bytes(claps(even, 10).tobytes())
    line = lambda a, b, t: {"cueType": "sfx", "startMs": a, "endMs": b, "text": t}  # noqa: E731
    t = {"cues": [line(1000, 9000, "박수 소리"), line(1000, 9000, "웃음소리")]}
    assert B.add_beats(t, p) == 1 and "beats" not in t["cues"][1]
    assert all(1000 <= x < 9000 and min(abs(x - e) for e in even) <= 30 for x in t["cues"][0]["beats"]), t
print("통과")
