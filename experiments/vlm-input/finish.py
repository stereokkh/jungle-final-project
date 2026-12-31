"""분석이 끝난 테스트를 돌아볼 수 있게 마무리한다. shelf.py가 켠다.

녹화를 브라우저가 트는 mp4로 옮기고, 화면 글자를 시간표로 묶고, 해설을 목소리로 바꿔 넣을 자리를 정한다.
진행 상황은 한 줄에 하나씩 JSON으로 적는다. 다시 돌리면 이미 만든 목소리는 그대로 쓴다(유료 호출을 되풀이하지 않는다).
"""

import argparse
import json
import statistics
import sys
import time
import wave
from fractions import Fraction
from pathlib import Path

import numpy as np

from common import DATA, HEARD, group_areas, lines, save
from flow import DELAY, THINK
from listen import SR

STATES = {"김": "long", "늦음": "late", "겹침": "overlap"}  # onair.settle의 까닭


def tell(step, **more):
    print(json.dumps({"step": step, **more}, ensure_ascii=False), flush=True)


def read(file, otherwise=None):
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return otherwise


# ---- 원본 영상 ----

def film(folder):
    """video.mkv와 sound.pcm을 video.mp4로 합친다. 화면은 다시 압축하지 않는다."""
    import av

    source, sound, out = folder / "video.mkv", folder / "sound.pcm", folder / "video.mp4"
    if out.is_file() or not source.is_file():
        return
    part = folder / "video.part"
    with av.open(str(source)) as box, av.open(str(part), "w", format="mp4", options={"movflags": "faststart"}) as new:
        picture = new.add_stream_from_template(box.streams.video[0])
        voice = encoder = None
        if sound.is_file() and sound.stat().st_size > SR // 5:
            voice = new.add_stream("aac", rate=48000, layout="mono")
            voice.codec_context.bit_rate = 96000
            encoder = waves(voice, sound)
        wait = next(encoder, None) if encoder else None
        for p in box.demux(video=0):
            if p.dts is None:
                continue
            while wait and wait.dts is not None and wait.dts * wait.time_base <= p.dts * p.time_base:
                new.mux(wait)
                wait = next(encoder, None)
            p.stream = picture
            new.mux(p)
        while wait:
            new.mux(wait)
            wait = next(encoder, None)
    part.replace(out)
    source.unlink()
    sound.unlink(missing_ok=True)


def waves(stream, file):
    """16kHz int16 파일을 압축한 조각들."""
    import av

    change, at = av.AudioResampler("fltp", "mono", 48000), 0
    with file.open("rb") as raw:
        while body := raw.read(SR * 2):
            pcm = np.frombuffer(body[:len(body) // 2 * 2], np.int16)
            one = av.AudioFrame.from_ndarray(pcm[None].copy(), "s16", "mono")
            one.sample_rate, one.pts, one.time_base = SR, at, Fraction(1, SR)
            at += len(pcm)
            for f in change.resample(one):
                yield from stream.encode(f)
    for f in change.resample(None):
        yield from stream.encode(f)
    yield from stream.encode(None)


def size_of(video):
    import av

    with av.open(str(video)) as box:
        one = box.streams.video[0].codec_context
        return one.width, one.height


def length_of(video):
    import av

    with av.open(str(video)) as box:
        return round((box.duration or 0) / av.time_base, 2)


# ---- 화면 글자 ----

def share(box, size, whole):
    """읽은 그림의 픽셀 자리를 영상을 1로 본 비율로. 창 크기가 바뀐 뒤의 그림은 영상 가운데에 들어 있다."""
    (w, h), (wide, high) = size, whole
    scale = min(wide / w, high / h)
    left, top = (wide - w * scale) / 2, (high - h * scale) / 2
    return [round(v, 4) for v in ((box[0] * scale + left) / wide, (box[1] * scale + top) / high,
                                  (box[2] * scale + left) / wide, (box[3] * scale + top) / high)]


def tidy(rows, size, whole):
    return [{**{k: r[k] for k in ("start", "end", "text", "score", "area", "order") if k in r},
             "box": share(r["box"], size(r["start"]) if callable(size) else size, whole)} for r in rows]


def texts(folder, video):
    """읽을 때마다 남긴 글자(ocr.jsonl)를 처음과 끝이 있는 글로 묶는다."""
    log, shots, sizes = folder / "ocr.jsonl", [], []
    if not log.is_file():
        return None
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            one = json.loads(line)
        except ValueError:
            continue  # 갑자기 꺼져 반만 적힌 줄
        shots.append((one["t"], one["lines"]))
        sizes.append((one["t"], one["size"]))
    if not shots:  # 갑자기 꺼져 기록이 남지 않았다. 화면은 묶음에 든 글자를 보여 준다
        return None
    times = [t for t, _ in shots]
    step = statistics.median([b - a for a, b in zip(times, times[1:])] or [0.5])
    first = times[0]
    rows = group_areas([(t - first, lines) for t, lines in shots], step, times[-1] - first + step)
    rows = [{**r, "start": round(r["start"] + first, 2), "end": round(r["end"] + first, 2)} for r in rows]
    whole = size_of(video) if video else sizes[0][1]

    def size(t):
        return next((s for at, s in reversed(sizes) if at <= t + 0.01), sizes[0][1])

    return {"boxes": True, "rows": tidy(rows, size, whole)}


# ---- 해설 ----

def load(file):
    with wave.open(str(file)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def keep(file, clip, rate):
    part = file.with_suffix(".part")
    with wave.open(str(part), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(clip, -1, 1) * 32767).astype(np.int16).tobytes())
    part.replace(file)


def patient(speak, every, wait=20.0):
    """유료 목소리는 1분에 부를 수 있는 수가 정해져 있다. 간격을 두고 부르고, 거절되면 쉬었다가 다시 부른다.

    급한 방송과 달리 여기서는 기다려도 된다. 그래도 안 되면 다음 것부터는 한 번만 부른다.
    """
    from vlm import BAD, Failed

    last, tries, dead, good, bad = float("-inf"), 3, None, False, 0

    def call(text):
        nonlocal last, tries, dead, good, bad
        if dead:
            raise dead
        for left in reversed(range(tries)):
            time.sleep(max(0.0, last + every - time.monotonic()))
            last = time.monotonic()
            try:
                clip = speak(text)
                good = True
                return clip
            except Failed as why:
                bad += why.bad
                if why.final or bad >= BAD and not good:  # 키나 모델이 틀렸으면 더 불러도 같다
                    dead = why
                if dead or why.bad:  # 받지 않은 글은 쉬었다가 다시 불러도 같다
                    raise
                if not left:
                    tries = 1
                    raise
                time.sleep(wait)

    return call


def blank(b, answer, k=1, line=None):
    """해설 하나의 기록. 아직 자리를 고르지 않았다. k: 같은 묶음에서 몇 번째 해설인가, want: 말하려던 시각"""
    line = line or {"at": None, "text": ""}
    heard = line.get("heard", False)
    return {"n": b["n"], "k": k, "want": line["at"], "text": line["text"], "state": "heard" if heard else "empty", "why": HEARD if heard else "", "start": None, "end": None, "file": None,
            "slots": b["slots"], "answer_took": answer.get("took") or None, "voice_took": None, "behind": None}


def wav(row):
    return f"{row['n']:03d}{'-%d' % row['k'] if row['k'] > 1 else ''}.wav"


def narrate(folder, buffers, speak, fit=None):
    """해설마다 목소리를 만들고 방송용 onair.py와 같은 규칙으로 자리를 고른다. speak가 없으면 목소리는 만들지 않는다.

    분석하는 동안 이미 넣은 해설(narrator.py)은 시청자 화면에 나간 그대로 둔다.
    """
    import voice
    from onair import REST, settle

    old = {(r["n"], r.get("k", 1)): r for r in read(folder / "narration.json", [])}
    asked, missing = (folder / "asked.json").is_file(), {"error": "답을 받기 전에 분석이 끝났습니다."}
    todo = [(b, a) for b in buffers if (a := read(folder / f"{b['n']:03d}" / "answer.json") or (missing if asked and b.get("asked") else None))]
    rows, free = [], 0.0
    total = sum(not x.get("heard") for _, a in todo for x in lines(a))
    made = 0
    order = [(b, a, sorted(enumerate(lines(a) or [None], 1), key=lambda x: (x[1] or {}).get("at") or 0.0)) for b, a in todo]  # 나오는 대로 받은 답은 말할 차례가 아닐 수 있다
    for b, a, k, line, later in ((b, a, k, line, [x for _, x in some[i:] if x and not x.get("heard")]) for b, a, some in order for i, (k, line) in enumerate(some, 1)):
        row = blank(b, a, k, line)
        before = old.get((b["n"], k), {})
        if before.get("live") and before.get("text") == row["text"]:
            rows.append(before := {"k": 1, "want": None, **before})
            made += before["state"] != "heard"
            if before["state"] == "placed":
                free = before["end"] + REST
            elif before["state"] == "voiceless" and speak:  # 시청자 화면에는 못 나갔지만 결과에서 넣어 볼 수 있게 목소리를 만든다
                tell("해설 목소리 만들기", done=made - 1, total=total)
                try:
                    clip = speak(before["text"])
                    file = folder / "voice" / wav(before)
                    file.parent.mkdir(exist_ok=True)
                    keep(file, clip, voice.RATE)
                    before.update(state="late", file=file.name, length=round(len(clip) / voice.RATE, 2), why=f"분석하는 동안 목소리를 만들지 못했습니다. {before['why']}")
                except voice.Failed as why:
                    before["why"] = str(why)
            continue
        rows.append(row)
        if "error" in a:
            row.update(state="failed", why=a["error"])
        if not row["text"] or row["state"] == "heard":
            continue
        tell("해설 목소리 만들기", done=made, total=total)
        file = folder / "voice" / wav(row)
        clip, tick = None, time.monotonic()
        if file.is_file() and before.get("text") == row["text"]:
            clip, row["voice_took"] = load(file), before.get("voice_took")
        elif speak:
            try:
                clip = speak(row["text"])
                row["voice_took"] = round(time.monotonic() - tick, 2)
                file.parent.mkdir(exist_ok=True)
                keep(file, clip, voice.RATE)
            except voice.Failed as why:
                row.update(state="voiceless", why=str(why))
        else:
            row.update(state="voiceless", why="목소리를 만들지 않도록 골랐습니다.")
        made += 1
        if clip is not None:
            spot, why = settle(b["slots"], line, clip, float("-inf"), free, fit or voice.fit, later)
            row["file"] = file.name
            if spot:
                at, clip = spot
                keep(file, clip, voice.RATE)  # 자리에 맞춰 빠르게 했으면 그 소리를 남긴다
                row.update(state="placed", start=round(at, 2), end=round(at + len(clip) / voice.RATE, 2))
                free = row["end"] + REST
            else:
                row.update(state=STATES[why], why={"long": "해설할 자리보다 깁니다.", "overlap": "다른 해설이 있어 들어갈 자리가 없습니다."}[STATES[why]])
            if row["answer_took"] is not None and row["voice_took"] is not None:
                spent = (b.get("late") or 0) + row["answer_took"] + row["voice_took"]
                # 시청자는 DELAY초 늦게 본다. 그보다 늦게 완성됐으면 라이브에서는 이만큼 늦었을 것이다
                row["behind"] = round(max(0.0, b["sent"] + spent - (DELAY + row["start"]) if spot else spent - THINK), 2)
            row["length"] = round(len(clip) / voice.RATE, 2)
        done = {(r["n"], r["k"]) for r in rows}  # 여기서 꺼져도 다음 묶음의 목소리를 다시 만들지 않게 옛 기록을 함께 둔다
        save(folder / "narration.json", rows + [r for key, r in old.items() if key not in done])
    save(folder / "narration.json", rows)
    if total:
        tell("해설 목소리 만들기", done=total, total=total)
    return rows


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ask = argparse.ArgumentParser(description=__doc__)
    ask.add_argument("--name", required=True)
    ask.add_argument("--voice", choices=("none", "windows", "gemini"), default="none")
    ask.add_argument("--out", type=Path, default=DATA / "out")
    ask = ask.parse_args()
    folder = ask.out / ask.name
    index = read(folder / "index.json")
    if not index:
        raise SystemExit("묶음이 만들어지기 전에 끝났습니다.")
    trouble = ""
    tell("원본 영상 저장")
    try:
        film(folder)
    except Exception as why:  # 영상을 못 만들어도 글자와 해설은 볼 수 있어야 한다
        (folder / "video.part").unlink(missing_ok=True)
        trouble = f"원본 영상을 저장하지 못했습니다: {type(why).__name__}"
        print(f"{type(why).__name__}: {why}", file=sys.stderr, flush=True)
    video = folder / "video.mp4"
    tell("화면 글자 정리")
    if found := texts(folder, video if video.is_file() else None):
        save(folder / "ocr.json", found)
    import voice

    speak = None if ask.voice == "none" else voice.careful(ask.voice)
    if ask.voice == "gemini":
        speak = patient(speak, 6.2)
    narrate(folder, index["buffers"], speak)
    tell("", trouble=trouble)


if __name__ == "__main__":
    main()
