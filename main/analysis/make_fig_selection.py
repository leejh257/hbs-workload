"""Figures for the selection analysis: the fee-optimal family along the price ratio, and the overview.

Usage : python main/analysis/make_fig_selection.py        (after selection.py, from the repository root)
Input : results/selection/hull.csv, results/selection/chain_rho.csv
Output: figures/fig_family_vs_ratio.png, figures/fig_overview.png
"""
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Patch, Rectangle
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
SEL = ROOT / "results" / "selection"
FIG = ROOT / "figures"
FIG.mkdir(exist_ok=True)
plt.rcParams.update({"font.size": 9, "axes.labelsize": 9, "xtick.labelsize": 7, "ytick.labelsize": 8,
                     "legend.fontsize": 7, "savefig.dpi": 400, "savefig.bbox": "tight",
                     "axes.spines.top": False, "axes.spines.right": False})

hull = pd.read_csv(SEL / "hull.csv")
hull = hull[hull.gas_model == "measured"]
rho = pd.read_csv(SEL / "chain_rho.csv", index_col=0)
XMIN, XMAX = 1e-6, 1.0
COL = {"W+C_P+FP": "#2c7fb8", "SPX": "#d95f0e", "W+C_F+C": "#7fbf7b", "W+C": "#999999"}
LAB = {"ordinary": "Ordinary", "high": "High-volume", "extreme": "Extreme"}

fig, ax = plt.subplots(figsize=(3.5, 2.6))
for j, cl in enumerate(["extreme", "high", "ordinary"]):
    H = hull[hull.cls == cl]
    for _, r in H.iterrows():
        lo, hi = max(r.rho_from, XMIN), min(float(r.rho_to), XMAX)
        if hi <= lo:
            continue
        alpha = 0.85 if r.family != "W+C_P+FP" else 0.35 + 0.15 * min(r.w, 64) / 64
        ax.add_patch(Rectangle((lo, j - 0.32), hi - lo, 0.64, color=COL[r.family], alpha=alpha, lw=0.6, ec="white"))
    th = H.loc[H.family == "SPX", "rho_from"].iloc[0]
    ax.plot([th, th], [j - 0.38, j + 0.38], color="k", lw=0.8)
ax.set_xscale("log")
ax.set_xlim(XMIN, XMAX)
ax.set_ylim(-0.9, 3.0)
ax.set_yticks([0, 1, 2])
ax.set_yticklabels([LAB[c] for c in ["extreme", "high", "ordinary"]])
ax.set_xlabel("Price of 1 gas of verification / price of 1 byte")
y = 2.65
ax.plot([rho.loc["op", "p10"], rho.loc["op", "p90"]], [y, y], color="0.4", lw=1)
ax.plot(rho.loc["op", "p50"], y, "v", color="k", ms=4)
ax.text(rho.loc["op", "p10"] / 1.4, y, "OP", ha="right", va="center", fontsize=7)
ax.plot(rho.loc["ethereum", "p50"], y, "v", color="k", ms=4)
ax.text(rho.loc["ethereum", "p50"] * 1.25, y + 0.02, "Arb.,\nEth.,\nPol.", ha="left", va="center", fontsize=7, linespacing=0.9)
ax.text(XMIN * 1.3, -0.65, "Bitcoin: ratio 0", fontsize=7, color="0.3", va="center")
fig.legend(handles=[Patch(color=COL["W+C_P+FP"], alpha=0.6, label="PORS+FP"),
                    Patch(color=COL["SPX"], alpha=0.85, label="SLH-DSA, w = 4")],
           loc="lower left", bbox_to_anchor=(0.22, 0.93), ncol=2, frameon=False)
ax.spines["left"].set_visible(False)
ax.tick_params(axis="y", length=0)
fig.savefig(FIG / "fig_family_vs_ratio.png")
plt.close(fig)

fig, ax = plt.subplots(figsize=(7.2, 1.55))
ax.set_xlim(0, 100)
ax.set_ylim(0, 22)
ax.axis("off")
boxes = [("Workload\nmeasurement", "128M keys, 5 chains,\nmempool replacements", "Sec. 4"),
         ("Enforceable\nbudget", "classes q, margin m,\nsigner-side counter", "Sec. 4"),
         ("Fee model and\nmeasured gas", "bytes α, gas β, floor f;\nPORS+FP verifier", "Sec. 3, 5"),
         ("Frontier and\nthreshold", "two families,\nρ versus ρ*", "Sec. 5"),
         ("Robust\nselection", "regret over prices\nand rules", "Sec. 6")]
W, gap, x0 = 17.2, 3.3, 0.5
for i, (t, sub, sec) in enumerate(boxes):
    x = x0 + i * (W + gap)
    fc = "#deebf7" if i < 2 else ("#fdd0a2" if i == 2 else "#e5f5e0")
    ax.add_patch(FancyBboxPatch((x, 9.5), W, 11, boxstyle="round,pad=0.3,rounding_size=1.2", fc=fc, ec="0.35", lw=0.6))
    ax.text(x + W / 2, 15.0, t, ha="center", va="center", fontsize=8, linespacing=1.0)
    ax.text(x + W / 2, 4.6, sub, ha="center", va="center", fontsize=7, color="0.25", linespacing=1.05)
    ax.text(x + W - 0.3, 10.2, sec, ha="right", va="bottom", fontsize=7, color="0.4")
    if i < 4:
        ax.add_patch(FancyArrowPatch((x + W + 0.5, 15), (x + W + gap - 0.5, 15), arrowstyle="-|>", mutation_scale=8, lw=0.8, color="0.3"))
fig.savefig(FIG / "fig_overview.png")
plt.close(fig)
print("wrote", FIG / "fig_family_vs_ratio.png", "and", FIG / "fig_overview.png")
