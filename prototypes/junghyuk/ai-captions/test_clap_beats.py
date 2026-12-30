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

# 노크는 두드린 때마다, 음악은 북을 칠 때마다 찾는다. 북이 없는 잡음에서는 찾지 않는다
hits = [300, 640, 990]
got = B.taps(claps(hits, 2))
assert len(got) == 3 and all(abs(a - b) <= 30 for a, b in zip(got, hits)), got
x, drum = r.normal(0, 60, SR * 15), np.arange(SR // 5) / SR
for t in range(300, 14500, 500):
    x[t * SR // 1000 : t * SR // 1000 + len(drum)] += 9000 * np.sin(2 * np.pi * 60 * drum) * np.exp(-14 * drum)
got = B.beats(x, B.thumps)
assert len(got) >= 24 and all(min((t - 300) % 500, -(t - 300) % 500) <= 70 for t in got), got
assert not B.beats(r.normal(0, 600, SR * 15), B.thumps)


def voice(times, wide, secs):
    """times(ms)마다 wide(ms) 길이로 커졌다 작아지는 소리"""
    t = np.arange(SR * secs) / SR * 1000
    return (sum(8000 * np.exp(-(((t - a) / wide * 2) ** 2)) for a in times) * np.sin(2 * np.pi * 0.3 * t)).astype("<i2")


# 웃음은 "하" 하나하나, 울음은 큰 흐느낌만. 모델이 웃음으로 들은 동안(heard)의 것만 붙이고, 들은 때를 모르면 붙이지 않는다
ha, sob = [300, 520, 740, 960, 1900, 2100], [1000, 2400, 4000]
got = B.swells(voice(ha, 120, 3), False)
assert len(got) == 6 and all(abs(b - e) <= 40 and a < b for (a, b, _), e in zip(got, ha)), got
got = B.swells(voice(sob, 700, 5), True)
assert len(got) == 3 and all(abs(b - e) <= 60 for (_, b, _), e in zip(got, sob)), got
assert B.swells(np.zeros(100), True) == []
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "a.pcm"
    p.write_bytes(voice([1000 + x for x in ha], 120, 5).tobytes())
    t = {"cues": [line(1000, 4000, "웃음소리") | {"heard": [[1000, 2200]]}, line(1000, 4000, "웃음소리")]}
    assert B.add_beats(t, p) == 0 and len(t["cues"][0]["swell"]) == 4 and "heard" not in t["cues"][0] and "swell" not in t["cues"][1], t
with tempfile.TemporaryDirectory() as d:  # 숨소리도 숨 하나하나를 적는다
    p = Path(d) / "a.pcm"
    p.write_bytes(voice(sob, 700, 5).tobytes())
    t = {"cues": [line(0, 5000, "숨소리") | {"heard": [[0, 5000]]}]}
    B.add_beats(t, p)
    assert len(t["cues"][0]["swell"]) == 3, t
# 경적, 개, 고양이는 낸 동안의 시작과 끝을 적는다. 모델이 들은 동안 밖의 소리는 넣지 않는다
with tempfile.TemporaryDirectory() as d:
    tone = np.zeros(4 * SR, "<i2")
    for a, b in ((500, 800), (1300, 2400), (3300, 3600)):
        tone[a * SR // 1000 : b * SR // 1000] = (8000 * np.sin(np.arange((b - a) * SR // 1000) * 0.17)).astype("<i2")
    p = Path(d) / "a.pcm"
    p.write_bytes(tone.tobytes())
    t = {"cues": [line(400, 3900, "경적 소리") | {"heard": [[400, 2600]]}, line(400, 3900, "고양이 소리")]}
    B.add_beats(t, p)
    assert t["cues"][0]["spans"] == [[500, 800], [1300, 2400]] and "spans" not in t["cues"][1], t
# 문은 덜컥한 때마다, 깨짐은 가장 센 때 한 번만 적는다. 들은 동안 밖은 보지 않고, 들은 때를 모르면 붙이지 않는다
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "a.pcm"
    p.write_bytes(np.asarray(claps([500, 1300, 3000], 4), "<i2").tobytes())
    t = {"cues": [line(200, 3800, "문소리") | {"heard": [[200, 2000]]}, line(200, 3800, "깨지는 소리") | {"heard": [[200, 1000], [1200, 2000]]}, line(200, 3800, "문소리"), line(200, 3800, "물소리") | {"heard": [[200, 2000]]}]}
    assert B.add_beats(t, p) == 0
    door, glass = t["cues"][0]["beats"], t["cues"][1]["beats"]
    assert len(door) == 2 and all(abs(a - b) <= 40 for a, b in zip(door, (500, 1300))), door
    assert len(glass) == 1 and abs(glass[0] - 500) <= 40, glass
    assert "beats" not in t["cues"][2] and "beats" not in t["cues"][3] and not any("heard" in c for c in t["cues"]), t
with tempfile.TemporaryDirectory() as d:  # 깨진 순간이 자막보다 조금 먼저면 뜨자마자로 본다. 뒤의 작은 소리를 고르지 않는다
    p = Path(d) / "a.pcm"
    x = np.asarray(claps([960, 1800], 3), "float32")
    x[int(1.4 * SR) :] *= 0.4
    p.write_bytes(x.astype("<i2").tobytes())
    t = {"cues": [line(1000, 2900, "깨지는 소리") | {"heard": [[1000, 2000]]}]}
    B.add_beats(t, p)
    assert t["cues"][0]["beats"] == [1000], t
assert B.strikes(np.zeros(100, "<i2"), True) == [] and B.strikes(np.zeros(SR, "<i2"), True) == [] == B.strikes(np.zeros(SR, "<i2"), False)
print("통과")
