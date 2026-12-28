"""한 영상에 방법 A·B를 모두 돌려 그래프, 고른 프레임 모음, 숫자를 남긴다.

사용: python compare.py 영상.mp4 --name 요리 --start 60 --duration 60
결과: out/<name>/graph.png, picked_A.png, picked_B.png, result.json
"""
import argparse
import json
import time
from pathlib import Path

import cv2
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from frame_select import (METHODS, SAMPLE_FPS, THRESHOLD, extract, staleness,
                          threshold_for_count)

plt.rcParams.update({"font.family": "Malgun Gothic", "axes.unicode_minus": False})
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
COLOR = {"A": "#257de0", "B": "#f47230"}
TITLE = {"A": "A. 바로 앞 프레임과 비교", "B": "B. 기준 프레임과 비교"}


def summary(samples, picked, threshold=None):
    stale = staleness(samples, picked)
    return {
        "threshold": threshold,
        "count": len(picked),
        "missed_mean": round(float(np.mean(stale)), 2),
        "missed_max": round(float(np.max(stale)), 2),
        "times": [round(samples[i].t, 2) for i in picked],
    }


def draw_graph(path, samples, runs, name):
    t = [s.t for s in samples]
    top = max(max(scores) for scores, _, _ in runs.values()) * 1.12 + 1
    fig, axes = plt.subplots(2, 1, figsize=(12, 6), sharex=True, dpi=130)
    for ax, (m, (scores, picked, threshold)) in zip(axes, runs.items()):
        ax.plot(t, scores, color=COLOR[m], lw=1.6)
        ax.plot([t[i] for i in picked], [scores[i] for i in picked], "o", ms=6,
                color=COLOR[m], mec="white", mew=1.2)
        ax.axhline(threshold, color=MUTED, lw=1, ls="--")
        ax.set_title(f"{TITLE[m]} · 고른 프레임 {len(picked)}장", loc="left",
                     color=INK, fontsize=12)
        ax.text(1.005, threshold, f"기준값 {threshold:g}%", color=MUTED, va="center",
                fontsize=9, transform=ax.get_yaxis_transform())
        ax.set_ylim(0, top)
        ax.set_xlim(t[0], t[-1])
        ax.set_ylabel("변화량 (%)", color=MUTED)
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.tick_params(colors=MUTED, length=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
    axes[-1].set_xlabel("영상 시각 (초)", color=MUTED)
    fig.suptitle(f"{name} (점 = 고른 프레임)", x=0.01, ha="left", color=INK, fontsize=13)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def grab_colors(video, times, width=320):
    """고른 시각의 컬러 프레임을 앞에서부터 한 번만 훑어 모은다."""
    cap, out, want = cv2.VideoCapture(str(video)), {}, sorted(set(times))
    if want:
        cap.set(cv2.CAP_PROP_POS_MSEC, want[0] * 1000)
    k = 0
    while k < len(want) and cap.grab():
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
        if t + 1e-3 >= want[k]:
            ok, frame = cap.retrieve()
            if ok:
                h = int(frame.shape[0] * width / frame.shape[1])
                out[want[k]] = cv2.resize(frame, (width, h), interpolation=cv2.INTER_AREA)
            k += 1
    cap.release()
    return out


def draw_sheet(path, colors, times, limit=30, cols=6):
    """고른 프레임을 시각과 함께 한 장에 모은다. 많으면 앞에서부터 limit장만 넣는다."""
    tiles = []
    for t in times[:limit]:
        tile = colors[t].copy()
        cv2.rectangle(tile, (0, 0), (92, 26), (0, 0, 0), -1)
        cv2.putText(tile, f"{t:.1f}s", (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(cv2.copyMakeBorder(tile, 3, 3, 3, 3, cv2.BORDER_CONSTANT, value=(255,) * 3))
    while len(tiles) % cols:
        tiles.append(np.full_like(tiles[0], 255))
    rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
    cv2.imencode(".png", np.vstack(rows))[1].tofile(str(path))   # imwrite는 한글 경로를 못 쓴다


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video")
    p.add_argument("--name")
    p.add_argument("--start", type=float, default=0)
    p.add_argument("--duration", type=float, default=60)
    p.add_argument("--fps", type=float, default=SAMPLE_FPS)
    p.add_argument("--threshold", type=float, default=THRESHOLD)
    a = p.parse_args()
    name = a.name or Path(a.video).stem
    out = Path(__file__).parent / "out" / name
    out.mkdir(parents=True, exist_ok=True)

    began = time.perf_counter()
    samples = extract(a.video, a.fps, a.start, a.duration)
    extract_s = time.perf_counter() - began
    if not samples:
        raise SystemExit("뽑힌 프레임이 없습니다. --start가 영상 길이를 넘는지 확인하세요.")

    covered = samples[-1].t - a.start + 1 / a.fps
    if covered < a.duration - 1:
        print(f"경고: {name}은(는) {a.duration:g}초 중 {covered:.1f}초만 읽혔습니다. "
              "영상이 끝났거나, 중간에 영상 데이터가 비어 있습니다.")

    runs, result = {}, {"video": Path(a.video).name, "start": a.start,
                        "duration": a.duration, "sample_fps": a.fps,
                        "covered": round(covered, 1), "compared": len(samples),
                        "same_threshold": {}, "same_count": {}}
    began = time.perf_counter()
    for m, select in METHODS.items():
        scores, picked = select(samples, a.threshold)
        runs[m] = (scores, picked, a.threshold)
    result["seconds"] = {"extract": round(extract_s, 2),
                         "compare": round(time.perf_counter() - began, 3)}
    for m, (_, picked, threshold) in runs.items():
        result["same_threshold"][m] = summary(samples, picked, threshold)

    # 장수가 다르면 많이 고른 쪽이 유리하므로, B의 장수에 맞춰 다시 비교한다.
    count = len(runs["B"][1])
    a_threshold, _ = threshold_for_count(samples, "A", count)
    result["same_count"]["A"] = summary(samples, METHODS["A"](samples, a_threshold)[1], a_threshold)
    result["same_count"]["B"] = result["same_threshold"]["B"]
    even = sorted({int(i) for i in np.linspace(0, len(samples), count, endpoint=False)})
    result["same_count"]["일정 간격"] = summary(samples, even)

    draw_graph(out / "graph.png", samples, runs, name)
    times = {m: [samples[i].t for i in picked] for m, (_, picked, _) in runs.items()}
    colors = grab_colors(a.video, times["A"] + times["B"])
    for m in METHODS:
        draw_sheet(out / f"picked_{m}.png", colors, times[m])
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")


if __name__ == "__main__":
    main()
