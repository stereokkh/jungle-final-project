"""음악 자막에 음악이 꺼지는 때와 막대의 높이를 붙인다. 화면은 음악이 흐르는 동안 구석에서 막대를 움직인다.

python music_bars.py <영상> <자막.json> [분류]

"음악" 자막은 5초만 나오고 사라져서, 음악이 이어지는지 꺼졌는지 소리를 듣지 못하면 알 수 없었다.
붙이는 칸은 music: {"endMs": 음악이 꺼지는 때, "stepMs": 막대가 바뀌는 간격, "bars": 숫자 글, "corner": 놓을 구석}이다. 박자를 찾은 음악에는 "beats": [ms, ...]도 붙는다. 영상의 시작부터 센 때다.
bars는 간격마다 숫자 BARS개다. 낮은 소리부터 높은 소리까지의 세기를 0~9로 적었다. 꾸밈이 아니라 그때의 실제 소리다.
corner는 rb, lb, rt, lt(오른쪽·왼쪽, 아래·위) 가운데 하나다. 영상에 박힌 글자를 가리지 않게 네 구석 중 가장 빈 곳을 고른다.
라이브는 끝을 미리 알 수 없어 live_sfx.py가 Live로 0.5초마다 막대를 이어 보내고, 음악이 멎으면 지운다.
sure_sfx.py가 남긴 음악 점수가 있으면 음악 줄을 그것으로 새로 만든다. 얌넷은 말에 덮인 음악을 거의 못 듣는다(말보다 12dB 작은 음악에서 14%, 이 점수는 79%, STILL을 둔 뒤로는 99%).
영상 중간의 음악도 넣는다. "음악" 글자는 시작할 때 5초만 나오고, 그 뒤로는 화면이 막대만 움직인다. 사용자가 정함 (2026-12-29)
묻지 않고 이 PC에서만 셈한다. 음악 자막이 없으면 아무것도 하지 않는다.
"""

import json
import sys
from collections import deque
from pathlib import Path

import quick_sfx as Q

G, N = Q.G, Q.N
HOP = 487.5  # 얌넷 창 사이의 시간(ms)
ALIVE = 0.2  # 음악 점수가 이보다 낮으면 들리지 않는 것으로 본다. 다섯 자리에서 흐를 때는 0.3~1.0, 꺼진 뒤는 0.1 아래였다 (2026-12-26)
REST = 8  # 창이 이만큼(약 4초) 잇달아 조용해야 꺼진 것으로 본다. 말이 겹치면 점수가 잠깐 떨어진다
BARS, STEP = 5, 100  # 막대의 수와 바뀌는 간격(ms)
LOW, HIGH = 60, 6000  # 막대가 나눠 맡는 소리의 높낮이(Hz)

WIDE, TALL, LOOKS = 0.3, 0.17, 8  # 구석에서 살피는 너비와 높이(화면에 대한 비율), 음악이 흐르는 동안 뽑는 화면의 수

GONE = 4  # 라이브에서 음악이 안 들리는 창이 이만큼(약 2초) 이어지면 지운다. 여섯 편에서 3까지 줄여도 음악 도중에 꺼지지 않았다 (2026-12-26)
FADE = 2  # 라이브에서 음악이 안 들리는 창이 이만큼(약 1초) 이어지면 지우기 전에 막대부터 바닥으로 내린다. 그대로 두면 말소리에 맞춰 움직여 음악이 이어지는 것처럼 보인다
PAST = 300  # 라이브가 막대의 꼭대기를 정할 때 돌아보는 칸의 수(약 30초). 앞으로 얼마나 커질지는 모른다
HOLD = 1500  # 라이브 막대가 새 소식 없이 떠 있는 시간(ms). 서버가 멈추면 막대도 사라진다


def until(music: list, start: int, end: int) -> int:
    """음악이 꺼지는 때(ms). start는 자막이 시작한 때, end는 자막이 원래 끝나던 때다. 그보다 일찍 끝내지 않는다."""
    last = first = round(start / HOP)
    for i in range(first, len(music)):
        if (music[i] or 0) >= ALIVE:
            last = i
        elif i - last >= REST:
            break
    return max(end, round((last + 1) * HOP))


CELL = 40  # sure_sfx.py가 남긴 점수 한 칸의 길이(ms)
HEARD, MEAN, HOLE, SHORT = 0.3, 3000, 4000, 4000  # 앞뒤 3초 평균이 0.3 이상이면 음악이다. 4초까지 끊긴 것은 잇고, 4초보다 짧은 것은 버린다. 재기 전에 정한 값이고, 음악 종류가 다른 영상으로 확인했다 (2026-12-29, 결과.md)
STILL = 0.15  # 시작한 음악은 평균이 이보다 낮아질 때까지 이어진 것으로 본다. 말에 덮인 잔잔한 음악은 0.15~0.35를 오르내려, 시작과 끝을 같은 값으로 재면 흐르는 도중에 막대가 꺼졌다. 말만 있을 때는 0.01쯤이다
# 진짜 음악을 진짜 말보다 12, 18데시벨 작게 깔고 쟀다 (2027-01-02). 값을 고른 7곡: 77% → 98%, 처음 듣는 10곡: 42% → 70%(3곡은 아직 절반도 못 잡는다). 음악이 아닌 소리 73분에서 헛 막대는 42초 → 84초로 늘었고, 거의 물방울과 세탁기다


def tunes(score: list[float], known: list[tuple[int, int]] = ()) -> list[tuple[int, int]]:
    """0.04초마다의 음악 점수 → 음악이 흐르는 동안들(ms). 예: 10~30초가 0.8이고 20~22초만 0.1이면 → [(10000, 30000)]

    HEARD를 한 번은 넘어야 음악이고, 그 앞뒤로 STILL 이상인 동안을 모두 잇는다. known은 이미 음악이라고 한 동안들(ms)이다. 라이브에서 크게 들린 처음이 지나가 버린 뒤에도 이어지게 한다."""
    import numpy as np

    n, p = MEAN // CELL, np.asarray(score, float)
    if not len(p):
        return []
    even = np.convolve(np.pad(p, (n // 2, n - 1 - n // 2), mode="edge"), np.ones(n) / n, "valid")
    on, out = np.flatnonzero(even >= STILL), []
    for r in np.split(on, np.flatnonzero(np.diff(on) > HOLE // CELL) + 1) if len(on) else []:
        if even[r].max() < HEARD and not any(a < (r[-1] + 1) * CELL and r[0] * CELL < b for a, b in known):
            continue
        real = r[0] + np.flatnonzero(p[r[0] : r[-1] + 1] >= STILL)  # 평균은 앞뒤로 번지므로 점수가 정말 넘은 칸에서 시작하고 끝낸다
        if len(real) and (real[-1] - real[0] + 1) * CELL >= SHORT:
            out.append((int(real[0]) * CELL, int(real[-1] + 1) * CELL))
    return out


def renew(track: dict, spans: list[tuple[int, int]]) -> None:
    """음악 줄을 모두 빼고 spans마다 하나씩 새로 넣는다. 번호도 다시 매긴다"""
    same = {"version": 1, "layer": 1, "cueType": "bgm", "speaker": None, "style": "default", "text": "음악"}
    rows = [same | {"startMs": a, "endMs": min(b, a + 5000)} for a, b in spans]
    track["cues"] = sorted([c for c in track["cues"] if c["cueType"] != "bgm"] + rows, key=lambda c: c["startMs"])
    for i, c in enumerate(track["cues"], 1):
        c["id"] = i


SIZE = 2048  # 막대 한 칸을 셈하는 소리의 길이(약 0.13초)


def loudness(pcm, hop: int):
    """hop칸마다 막대 BARS개의 세기(데시벨). pcm은 16비트 소리다"""
    import numpy as np

    pcm = np.asarray(pcm, "float32") / 32768
    edge, look, rows = np.geomspace(LOW, HIGH, BARS + 1) * SIZE / G.SR, np.hanning(SIZE), []
    for a in range(0, len(pcm) - SIZE, hop):
        power = np.abs(np.fft.rfft(pcm[a : a + SIZE] * look)) ** 2
        rows.append([power[int(edge[k]) : int(edge[k + 1]) + 1].mean() for k in range(BARS)])
    return 10 * np.log10(np.array(rows).reshape(-1, BARS) + 1e-9)


def digits(loud, top) -> str:
    """세기를 0~9로 적는다. top은 막대마다 꼭대기로 볼 세기다. 그보다 24데시벨 작으면 바닥이고, 소리가 없던 높낮이는 0으로 둔다."""
    import numpy as np

    high = np.clip((loud - top + 24) / 24, 0, 1) * (top > -40)
    return "".join(str(int(round(x * 9))) for row in high for x in row)


def heights(pcm, step: int = STEP) -> str:
    """간격마다 막대 BARS개의 높이. 높낮이마다 그 곡에서 가장 셀 때를 9로 본다. 높은 소리는 늘 작아서 함께 견주면 오른쪽 막대가 움직이지 않는다."""
    import numpy as np

    loud = loudness(np.concatenate([np.asarray(pcm, "float32"), np.zeros(SIZE, "float32")]), G.SR * step // 1000)
    return digits(loud, np.percentile(loud, 97, axis=0)) if len(loud) else ""


class Live:
    """방송의 창(0.975초)을 0.4875초마다 하나씩 받아 음악 막대를 이어 준다. 창 하나에서 새로 들은 부분만 막대 다섯 칸으로 바꾼다."""

    def __init__(self) -> None:
        self.past, self.on, self.low = deque(maxlen=PAST), False, 0

    def step(self, pcm: bytes, score: float | None, began: int | None, ready: bool, now: int) -> dict | None:
        """막대를 보여 주는 동안 {"on", "fromMs", "stepMs", "bars"}를 준다. fromMs는 bars의 첫 칸의 때다. 처음에는 음악이 시작한 때부터의 막대를 모두 준다.

        score는 음악 점수(너무 조용하면 None), began은 음악이 들리기 시작한 때(ms, 안 들리면 None), ready는 음악이라고 볼 때, now는 창의 끝(ms)이다.
        on이 False면 음악이 멎은 것이고, 그때는 endMs(마지막으로 들린 때)도 준다.
        """
        import numpy as np

        cell = N.HOP // 5
        if not self.on and began is None:
            self.past.clear()  # 음악이 나오기 전의 말소리를 꼭대기로 삼지 않는다
            return None
        loud = loudness(np.frombuffer(pcm, "<i2")[-(cell * 4 + SIZE + 1) :], cell)
        self.past.extend(loud)
        first = not self.on
        if first:
            if not ready:
                return None
            self.on, self.low, loud = True, 0, np.array(self.past)
        self.low = 0 if (score or 0) >= ALIVE else self.low + 1
        self.on = self.low < GONE
        step, wide = cell * 1000 / G.SR, (cell * 4 + SIZE + 1) * 1000 // G.SR
        bars = "0" * BARS * len(loud) if self.low >= FADE else digits(loud, np.percentile(np.array(self.past), 97, axis=0))
        out = {"on": self.on, "fromMs": round(now - wide - (len(loud) - 5) * step), "stepMs": step, "bars": bars}
        return out if self.on else out | {"endMs": round(now - (self.low + 1) * N.HOP * 1000 / G.SR)}


def emptiest(photos: list) -> str:
    """네 구석 가운데 이웃한 점끼리의 밝기 차이가 가장 작은 곳. 글자와 로고가 있으면 차이가 크다. 같으면 오른쪽 아래다."""
    import numpy as np

    busy = dict.fromkeys(("rb", "lb", "rt", "lt"), 0.0)
    for photo in photos:
        g = np.asarray(photo, "float32")
        h, w = round(g.shape[0] * TALL), round(g.shape[1] * WIDE)
        for k in busy:
            part = g[-h:] if k[1] == "b" else g[:h]
            part = part[:, -w:] if k[0] == "r" else part[:, :w]
            busy[k] += float(np.abs(np.diff(part, axis=0)).mean() + np.abs(np.diff(part, axis=1)).mean())
    return min(busy, key=busy.get)


def photos(video: Path, start: int, end: int) -> list:
    """start~end(ms)에서 고르게 뽑은 작은 흑백 화면들"""
    import av

    out = []
    with av.open(str(video)) as box:
        track = box.streams.video[0]
        track.codec_context.thread_count, track.codec_context.thread_type = 2, "AUTO"
        for i in range(LOOKS):
            at = (start + (end - start) * (i + 0.5) / LOOKS) / 1000 + (box.start_time or 0) / av.time_base  # 0초부터 시작하지 않는 파일이 있다
            box.seek(int(at / track.time_base), stream=track)
            f = next(box.decode(track), None)  # 바로 앞의 온전한 화면이면 된다. 그때까지 풀지 않아 빠르다
            if f:
                out.append(f.reformat(640, 360, "gray").to_ndarray())
    return out


def add_music(track: dict, music: list, sound: Path, look=None, ends: dict[int, int] | None = None) -> int:
    """음악 자막마다 music을 붙이고 그 수를 준다. 앞 음악이 흐르는 동안 시작한 음악 자막은 앞의 것이 맡으므로 붙이지 않는다. look(시작, 끝)은 그동안의 화면들을 준다. ends(시작 → 끝)가 있으면 music을 쓰지 않는다."""
    import numpy as np

    import clap_beats as B  # 라이브는 쓰지 않는다

    count, busy = 0, -1
    for c in track["cues"]:
        c.pop("music", None)
        if c["cueType"] != "bgm" or c["startMs"] < busy:
            continue
        busy = ends[c["startMs"]] if ends else until(music, c["startMs"], c["endMs"])
        with sound.open("rb") as f:
            f.seek(c["startMs"] * G.SR // 1000 * 2)
            pcm = np.frombuffer(f.read((busy - c["startMs"]) * G.SR // 1000 * 2), "<i2")
        busy = min(busy, c["startMs"] + len(pcm) * 1000 // G.SR)  # 영상이 끝나면 음악도 끝난다
        c["music"] = {"endMs": busy, "stepMs": STEP, "bars": heights(pcm), "corner": emptiest(look(c["startMs"], busy)) if look else "rb"}
        if hits := [c["startMs"] + t for t in B.calm(B.beats(pcm, B.thumps)) if c["startMs"] + t < busy]:
            c["music"]["beats"] = hits  # 박자를 찾은 음악만. 화면은 그때마다 막대를 한 번 튀긴다
        count += 1
    return count


def main() -> None:
    import dialogue as D  # 라이브는 쓰지 않는다

    video, path = map(Path, sys.argv[1:3])
    track = json.loads(path.read_text(encoding="utf-8"))
    note, spans = path.with_name(path.name + ".tunes"), None
    if note.exists():
        spans = tunes(json.loads(note.read_text(encoding="utf-8"))) if Q.rule_of(sys.argv[3] if len(sys.argv) > 3 else None).tune else []
        note.unlink()
        renew(track, spans)
    elif not any(c["cueType"] == "bgm" for c in track["cues"]):
        return print("음악 자막 없음")
    with G.sound_file(video) as sound:
        count = add_music(track, D.listen(sound)["music"] if spans is None else [], sound, lambda a, b: photos(video, a, b), dict(spans or []))
    temp = path.with_name(path.name + ".tmp")  # 중간에 꺼져도 반쯤 쓴 파일이 남지 않는다
    temp.write_text(json.dumps(track, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)
    print(f"음악 {count}번:", ", ".join(f"{c['startMs'] / 1000:.1f}~{c['music']['endMs'] / 1000:.1f}초 {c['music']['corner']}" for c in track["cues"] if "music" in c))


if __name__ == "__main__":
    main()
