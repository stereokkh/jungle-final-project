"""영상에 나온 글자를 읽어 언제부터 언제까지 떠 있었는지 시간표로 만든다."""

import argparse
import json
import re
import sys
import time
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FPS = 2.0
GAP = 1.0  # 이만큼까지는 잠깐 못 읽어도 계속 떠 있던 것으로 본다
SAME = 0.6  # 글자가 이만큼 비슷하면 같은 글자로 본다
WIDTH = 0.75  # 너비가 이보다 많이 달라지면 다음 자막으로 바뀐 것이다("야야 끊지마" → "끊지 마")
FIXED = 0.5  # 영상의 이 비율 넘게 같은 자리에 있으면 로고처럼 늘 떠 있는 글자다
FIXED_MIN = 20.0  # 이보다 짧은 영상은 늘 떠 있는 글자인지 가리지 않는다


def frames(path, fps):
    """(시각, BGR 이미지)를 1초에 fps장씩 준다."""
    import av
    import numpy as np

    with av.open(str(path)) as box:
        if not box.streams.video:
            raise ValueError("화면이 없는 파일입니다.")
        stream = box.streams.video[0]
        start = (box.start_time or 0) / av.time_base
        want = 0.0
        for frame in box.decode(stream):
            if frame.time is None or (t := frame.time - start) < want - 1e-3:
                continue
            want = (int(t * fps + 1e-3) + 1) / fps
            yield t, np.ascontiguousarray(np.rot90(frame.to_ndarray(format="bgr24"), round(frame.rotation / 90) % 4))


def letters(text):
    return re.sub(r"[\W_]", "", text.lower())


def alike(a, b):
    return SequenceMatcher(None, letters(a), letters(b), autojunk=False).ratio() >= SAME


def near(a, b):
    """두 글자 상자가 거의 같은 자리인가. 줄 높이만큼은 움직여도 된다."""
    room = max(a[3] - a[1], b[3] - b[1])
    return abs(a[1] + a[3] - b[1] - b[3]) / 2 <= room and a[0] - room <= b[2] and b[0] - room <= a[2]


def as_wide(a, b):
    a, b = a[2] - a[0], b[2] - b[0]
    return min(a, b) >= WIDTH * max(a, b)


def best_text(seen):
    votes = defaultdict(float)
    for n in seen:
        votes[n["text"]] += n["score"]
    return max(votes, key=votes.get)


def group(shots, step, length):
    """[(시각, 줄 목록)]에서 이어진 같은 글자를 하나로 묶는다."""
    done, live = [], []
    for t, lines in shots:
        done += [k for k in live if t - k["last"] > GAP + step / 2]
        live = [k for k in live if t - k["last"] <= GAP + step / 2]
        free = list(live)
        for line in lines:
            if not letters(line["text"]):
                continue
            same = [k for k in free if near(k["seen"][-1]["box"], line["box"])
                    and as_wide(k["seen"][-1]["box"], line["box"]) and alike(best_text(k["seen"]), line["text"])]
            if same:
                k = max(same, key=lambda k: k["last"])
                free = [f for f in free if f is not k]
            else:
                k = {"start": t, "seen": []}
                live.append(k)
            k["last"] = t
            k["seen"].append(line)
    tracks = [{**k, "text": best_text(k["seen"]), "fixed": False} for k in done + live]
    # 배경 무늬를 G, N 같은 영문 한 글자로 읽는 일이 잦다. 한 번만 보였으면 버린다
    tracks = [k for k in tracks if len(k["seen"]) > 1 or not re.fullmatch("[a-z]", letters(k["text"]))]

    # 로고는 배경에 묻혀 자주 끊긴다. 같은 자리의 조각을 모아 전체 시간으로 판단한다
    places = []
    for k in sorted(tracks, key=lambda k: -len(k["seen"])):
        for p in places:
            if near(p[0]["seen"][0]["box"], k["seen"][0]["box"]) and alike(p[0]["text"], k["text"]):
                p.append(k)
                break
        else:
            places.append([k])
    if length >= FIXED_MIN:
        for p in places:
            if sum(len(k["seen"]) for k in p) * step >= length * FIXED:
                seen = [n for k in p for n in k["seen"]]
                whole = {"start": min(k["start"] for k in p), "last": max(k["last"] for k in p),
                         "seen": seen, "text": best_text(seen), "fixed": True}
                tracks = [k for k in tracks if not any(k is q for q in p)] + [whole]

    return [{
        "start": round(k["start"], 2),
        "end": round(min(length, k["last"] + step), 2),
        "text": k["text"],
        "score": round(sum(n["score"] for n in k["seen"]) / len(k["seen"]), 3),
        "box": next(n["box"] for n in k["seen"] if n["text"] == k["text"]),
        "shots": len(k["seen"]),
        "fixed": k["fixed"],
    } for k in sorted(tracks, key=lambda k: (k["start"], k["seen"][0]["box"][1]))]


def clock(t):
    return f"{int(t // 60):02d}:{t % 60:04.1f}"


def analyze(path, fps=FPS):
    from ocr import Reader

    began, reader, shots, size, t = time.perf_counter(), Reader(), [], (0, 0), 0.0
    for t, image in frames(path, fps):
        size = image.shape[1], image.shape[0]
        shots.append((t, reader.read(image)))
    length = t + 1 / fps
    return {"video": Path(path).name, "width": size[0], "height": size[1], "duration": round(length, 2), "fps": fps,
            "took": round(time.perf_counter() - began, 1), "texts": group(shots, 1 / fps, length)}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("--fps", type=float, default=FPS, help="1초에 읽을 장수")
    p.add_argument("--out", type=Path, default=ROOT / "out")
    a = p.parse_args()
    if not a.fps > 0:
        p.error("--fps는 0보다 커야 합니다.")
    result = analyze(a.video, a.fps)
    lines = [f"{clock(n['start'])}~{clock(n['end'])}  {'[늘 떠 있음] ' if n['fixed'] else ''}{n['text']}" for n in result["texts"]]
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"{a.video.stem}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (a.out / f"{a.video.stem}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\n{result['duration']:.0f}초 영상, {result['took']:.0f}초 걸림")


if __name__ == "__main__":
    main()
