"""Draw results/fairness/<set>_effort_curve.png from <set>_effort.csv: SWAP difference against routing time.

One point per effort setting, three routers, two time axes. The median time hides CANDOR's completion step, which only
runs on the pairs where the search does not finish, so the mean is shown beside it.
Usage: python scripts/plot_fairness.py development [fresh]
"""
from __future__ import annotations

import csv, os, sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = "results/fairness"
INK, QUIET, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"
SERIES = {"candor": ("CANDOR, k routes completed", "#257de0"), "sabre": ("SABRE, trials", "#f47230"), "tket": ("t|ket⟩, lookahead", "#00b894")}
SETS = {"development": "development set", "fresh": "fresh test set"}


def seconds(x, _):
    return f"{x:g} s" if x >= 1 else f"{1000 * x:g} ms"


def draw(which, folder=OUT):
    with open(f"{folder}/{which}_effort.csv", newline="", encoding="utf-8") as f:
        rows = [{k: v if k in ("set", "router", "setting") else float(v) for k, v in r.items()} for r in csv.DictReader(f)]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.9), sharey=True, facecolor=SURFACE)
    for ax, column, title in zip(axes, ("median_seconds", "mean_seconds"), ("Median time per pair", "Mean time per pair")):
        for router, (name, color) in SERIES.items():
            mine = [r for r in rows if r["router"] == router]
            x, y = [r[column] for r in mine], [r["minus_sabre5"] for r in mine]
            ax.vlines(x, [r["minus_sabre5_low"] for r in mine], [r["minus_sabre5_high"] for r in mine], color=color, lw=1, alpha=0.6, zorder=2)
            ax.plot(x, y, "-", color=color, lw=2, solid_capstyle="round", zorder=3)
            ax.plot(x, y, "o", color=color, ms=9, mec=SURFACE, mew=2, zorder=4, label=name)
            grid = [r for r in mine if "=" in r["setting"]]
            for r, side, up in ((grid[0], -1, 5 if router == "candor" else 0), (grid[-1], -1 if router == "candor" else 1, 0 if router == "candor" else -11)):
                ax.annotate(r["setting"].split("=")[1], (r[column], r["minus_sabre5"]), xytext=(9 * side, up), textcoords="offset points",
                            ha="left" if side > 0 else "right", va="center", fontsize=9, color=INK, zorder=5)
            for r in mine:
                if r["setting"] == "one budget":
                    ax.annotate("same time", (r[column], r["minus_sabre5"]), xytext=(-9, 10 if router == "tket" else -11), textcoords="offset points",
                                ha="right", va="center", fontsize=9, color=INK, zorder=5)
        ax.axhline(0, color=QUIET, lw=1.5, ls=(0, (6, 4)), zorder=1.5)
        ax.set_xscale("log"); ax.margins(x=0.12)
        ax.xaxis.set_major_formatter(seconds)
        ax.set_title(title, loc="left", fontsize=10, color=INK)
        ax.set_xlabel("Routing time, one thread, log scale", fontsize=9, color=QUIET)
        ax.grid(axis="y", color=GRID, lw=1); ax.set_axisbelow(True)
        ax.tick_params(which="both", length=0, colors=QUIET, labelsize=9)
        for side in ax.spines.values():
            side.set_visible(False)
    axes[0].set_ylabel("Mean added SWAPs minus SABRE at 5 trials\n(lower is better)", fontsize=9, color=QUIET)
    axes[0].annotate("SABRE, 5 trials: 0", (0.55, 0), xycoords=("axes fraction", "data"), xytext=(0, 4), textcoords="offset points", ha="center", va="bottom", fontsize=9, color=QUIET)
    fig.suptitle(f"Added SWAPs against routing time, {SETS[which]}, {int(rows[0]['pairs'])} pairs", x=0.01, ha="left", fontsize=12, color=INK)
    handles, names = axes[0].get_legend_handles_labels()
    fig.legend(handles, names, loc="upper left", bbox_to_anchor=(0.0, 0.94), ncol=3, frameon=False, fontsize=9, labelcolor=INK)
    fig.text(0.01, 0.01, "Simulation. All routers start from CANDOR's placement. 1 and 100 are the lowest and highest effort setting of the grid. \"Same time\": as many trials, "
             "or lookahead\nvalues, as fill the median time CANDOR needs. Bars: 95% interval. CANDOR is Python; SABRE and t|ket⟩ are compiled.", fontsize=8, color=QUIET, va="bottom")
    fig.tight_layout(rect=(0, 0.07, 1, 0.9))
    path = f"{folder}/{which}_effort_curve.png"
    fig.savefig(path, dpi=200, facecolor=SURFACE); plt.close(fig)
    return path


if __name__ == "__main__":
    for which in sys.argv[1:] or ["development"]:
        print(draw(which))
