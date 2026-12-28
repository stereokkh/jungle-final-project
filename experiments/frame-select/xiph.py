"""Xiph 시험 영상 6개에서 예상 변화량과 실제 변화량을 비교한다.

사용: python xiph.py     (영상은 out/_xiph_source/<이름>_cif.y4m)
결과: out/_xiph/graph.png, result.json
"""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from frame_select import METHODS, THRESHOLD, extract

plt.rcParams.update({"font.family": "Malgun Gothic", "axes.unicode_minus": False})
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
COLOR = {"A": "#257de0", "B": "#f47230"}
EXPECTED = {"akiyo": "매우 낮음", "news": "낮음", "foreman": "중간",
            "coastguard": "높음", "mobile": "높음", "football": "매우 높음"}
HERE = Path(__file__).parent


def measure(name):
    samples = extract(HERE / "out/_xiph_source" / f"{name}_cif.y4m")
    row = {"expected": EXPECTED[name], "seconds": round(samples[-1].t + 0.2, 1),
           "compared": len(samples)}
    curves = {"t": [s.t for s in samples]}
    for m, select in METHODS.items():
        scores, picked = select(samples, THRESHOLD)
        row[m] = {"mean": round(float(np.mean(scores[1:])), 2),
                  "max": round(float(np.max(scores[1:])), 2),
                  "picked": [round(samples[i].t, 1) for i in picked]}
        curves[m] = (scores, picked)
    # 기준을 바꾸지 않고 첫 프레임과만 비교했을 때(붙여 준 그림 그대로)
    fixed, _ = METHODS["B"](samples, threshold=1000)
    row["B_fixed"] = {"mean": round(float(np.mean(fixed[1:])), 2),
                      "max": round(float(np.max(fixed[1:])), 2)}
    return name, row, curves


def draw(path, results):
    top = max(max(c[m][0]) for _, _, c in results for m in METHODS) * 1.1
    fig, axes = plt.subplots(2, 3, figsize=(13, 6.4), sharex=True, sharey=True, dpi=130)
    for ax, (name, row, c) in zip(axes.flat, results):
        for m in METHODS:
            scores, picked = c[m]
            ax.plot(c["t"], scores, color=COLOR[m], lw=1.8,
                    label={"A": "A. 바로 앞 프레임과 비교", "B": "B. 기준 프레임과 비교"}[m])
            ax.plot([c["t"][i] for i in picked[1:]], [scores[i] for i in picked[1:]], "o",
                    ms=6, color=COLOR[m], mec="white", mew=1.2)
        ax.axhline(THRESHOLD, color=MUTED, lw=1, ls="--")
        ax.set_title(f"{name} · 예상 {row['expected']}\n"
                     f"A {len(c['A'][1])}장, B {len(c['B'][1])}장",
                     loc="left", color=INK, fontsize=11)
        ax.set_ylim(0, top)
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.tick_params(colors=MUTED, length=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
    for ax in axes[:, 0]:
        ax.set_ylabel("변화량 (%)", color=MUTED)
    for ax in axes[1]:
        ax.set_xlabel("영상 시각 (초)", color=MUTED)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", frameon=False, ncol=2, labelcolor=INK)
    fig.suptitle(f"점 = 고른 프레임(첫 장 제외), 점선 = 기준값 {THRESHOLD:g}%",
                 x=0.01, ha="left", color=INK, fontsize=12)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def main():
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(measure, EXPECTED))
    out = HERE / "out/_xiph"
    out.mkdir(parents=True, exist_ok=True)
    draw(out / "graph.png", results)
    (out / "result.json").write_text(
        json.dumps({n: r for n, r, _ in results}, ensure_ascii=False, indent=2), "utf-8")
    for n, r, _ in results:
        print(f"{n:11} 예상={r['expected']:6} {r['seconds']}초 {r['compared']}장 | "
              + " | ".join(f"{m} 평균 {r[m]['mean']} 최대 {r[m]['max']} 고름 {len(r[m]['picked'])}"
                           for m in METHODS)
              + f" | 첫 장 고정 평균 {r['B_fixed']['mean']} 최대 {r['B_fixed']['max']}")


if __name__ == "__main__":
    main()
