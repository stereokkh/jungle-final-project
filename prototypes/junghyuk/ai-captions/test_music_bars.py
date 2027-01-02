"""music_bars.py 시험. 구글에 보내지 않는다."""

import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
import numpy as np  # noqa: E402

import music_bars as M  # noqa: E402

# 꺼지는 때: 말이 겹쳐 잠깐 떨어진 것은 이어진 것으로 보고, 4초 넘게 조용하면 꺼진 것이다
song = [0.9] * 10 + [0.0] * 5 + [0.8] * 5 + [0.0] * 20 + [0.9] * 5
assert M.until(song, 0, 5000) == round(20 * 487.5) and M.until(song, 0, 12_000) == 12_000
assert M.until([0.9] * 10 + [None] * 3, 0, 1000) == 4875 and M.until([], 0, 5000) == 5000

# 막대: 낮은 소리는 왼쪽, 높은 소리는 오른쪽 막대를 올린다. 조용하면 모두 0이다
t = np.arange(M.G.SR) / M.G.SR
low, high = (np.sin(2 * np.pi * hz * t) * 20000 for hz in (90, 4000))
bars = M.heights(np.concatenate([low, high]))
rows = [bars[i : i + M.BARS] for i in range(0, len(bars), M.BARS)]
assert len(rows) == 20 and rows[5][0] == "9" and rows[5][4] == "0" and rows[15][4] == "9" and rows[15][0] == "0", rows
assert set(M.heights(np.zeros(8000))) == {"0"} and M.heights(np.zeros(0)) == ""

# 구석: 글자처럼 밝기가 자주 바뀌는 곳을 피한다. 모두 비었으면 오른쪽 아래다
blank, text = np.zeros((360, 640)), np.zeros((360, 640))
text[-40:, 300:] = np.indices((40, 340)).sum(0) % 2 * 255
assert M.emptiest([]) == M.emptiest([blank]) == "rb" and M.emptiest([blank, text]) == "lb"

with tempfile.TemporaryDirectory() as d:
    sound = Path(d) / "a.pcm"
    sound.write_bytes(np.concatenate([low] * 12).astype("<i2").tobytes())
    cue = lambda a, b, kind="bgm": {"startMs": a, "endMs": b, "cueType": kind, "text": "음악"}  # noqa: E731
    track = {"cues": [cue(0, 5000), cue(1000, 2000, "sfx"), cue(6000, 11_000)]}
    assert M.add_music(track, [0.9] * 40, sound) == 1  # 앞 음악이 흐르는 동안의 자막에는 다시 붙이지 않는다
    assert track["cues"][0]["music"]["endMs"] == 12_000 and len(track["cues"][0]["music"]["bars"]) == 120 * M.BARS
    assert all("music" not in c for c in track["cues"][1:])

# 라이브: 시작됐다고 할 때부터 내고, 음악이 4창 동안 안 들리면 지운다. 두 창째부터는 막대가 바닥이다
def feed(scores: list) -> list[bool | None]:
    live, out = M.Live(), []
    for i, x in enumerate(scores):
        got = live.step(low[: M.N.WIN].astype("<i2").tobytes(), x, 0, i >= 5 and (x or 0) > 0.5, 1000 * i)
        out.append(got and got["on"])
    return out


assert feed([0.9] * 8 + [0.1] * 3 + [0.9]) == [None] * 5 + [True] * 7
assert feed([0.9] * 8 + [0.1] * 5) == [None] * 5 + [True] * 6 + [False, None]
assert feed([0.9] * 8 + [None] * 5) == [None] * 5 + [True] * 6 + [False, None]
live, tone = M.Live(), low[: M.N.WIN].astype("<i2").tobytes()
seen = [live.step(tone, x, 0, True, 5000)["bars"] for x in (0.9, 0.1, 0.1)]
assert seen[0][0] == seen[1][0] == "9" and seen[2] == "0" * 25, seen
# 알아챈 때가 늦어도 음악이 시작한 때부터의 막대를 한꺼번에 주고, 멎으면 마지막으로 들린 때를 준다
live = M.Live()
rows = [live.step(tone, x, 1000 if x else None, i == 4, 2000 + 500 * i) for i, x in enumerate([0, 0.9, 0.9, 0.9, 0.9, 0.1, 0.1, 0.1, 0.1])]
assert rows[:4] == [None] * 4 and len(rows[4]["bars"]) == 25 * 4 and len(rows[5]["bars"]) == 25 and rows[4]["fromMs"] < rows[5]["fromMs"] - 1900, rows[4]
assert not rows[8]["on"] and abs(rows[8]["endMs"] - (6000 - 5 * 487.5)) <= 1, rows[8]
# sure_sfx.py가 남긴 점수로 음악 줄을 새로 만든다. 짧게 끊긴 것은 잇고, 짧은 것과 약한 것은 버린다
cells = lambda *parts: [v for seconds, v in parts for _ in range(seconds * 1000 // M.CELL)]  # noqa: E731
assert M.tunes(cells((10, 0.0), (10, 0.8), (2, 0.1), (8, 0.8), (10, 0.0))) == [(10_000, 30_000)]
assert len(M.tunes(cells((10, 0.8), (9, 0.0), (10, 0.8)))) == 2
assert M.tunes(cells((10, 0.0), (2, 0.9), (10, 0.0))) == [] == M.tunes(cells((30, 0.2))) == M.tunes([])
# 크게 들린 음악은 말에 덮여 작아져도 이어진다. 처음부터 작기만 한 소리는 음악이 아니고, 이미 음악이라고 한 동안과 이어질 때만 잇는다
near = lambda got, *want: len(got) == len(want) and all(abs(a - b) < 1000 for g, w in zip(got, want) for a, b in zip(g, w))  # noqa: E731  약한 데의 끝은 평균 때문에 조금 앞선다
assert near(M.tunes(cells((10, 0.0), (5, 0.5), (20, 0.2), (10, 0.0))), (10_000, 35_000)) and near(M.tunes(cells((10, 0.0), (20, 0.2), (5, 0.5), (10, 0.0))), (10_000, 35_000))
assert near(M.tunes(cells((30, 0.2), (10, 0.0)), [(-50_000, 1000)]), (0, 30_000)) and M.tunes(cells((10, 0.0), (20, 0.2)), [(-50_000, 1000)]) == []
track = {"cues": [{"cueType": "bgm", "startMs": 0, "endMs": 5000, "text": "음악"}, {"cueType": "dialogue", "startMs": 12_000, "endMs": 13_000, "text": "네"}]}
M.renew(track, [(10_000, 30_000), (50_000, 53_000)])
assert [(c["id"], c["cueType"], c["startMs"], c["endMs"]) for c in track["cues"]] == [(1, "bgm", 10_000, 15_000), (2, "dialogue", 12_000, 13_000), (3, "bgm", 50_000, 53_000)], track
with tempfile.TemporaryDirectory() as folder:
    sound = Path(folder, "s.pcm")
    sound.write_bytes(bytes(16000 * 2 * 60))
    assert M.add_music(track, [], sound, ends={10_000: 30_000, 50_000: 53_000}) == 2
    assert [c["music"]["endMs"] for c in track["cues"] if "music" in c] == [30_000, 53_000]
print("모두 통과")
