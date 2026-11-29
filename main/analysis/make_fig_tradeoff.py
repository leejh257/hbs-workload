"""Figure for Section 7.2: why the fee-optimal set differs by chain.

Usage : python main/analysis/make_fig_tradeoff.py   (run from the repository root)
Input : main/results/explore/candidates.csv and the price tables used by sensitivity.py
Output: main/figures/fig_tradeoff.{svg,pdf}

Every feasible set that keeps 100 bits at ten times its budget is drawn by signature size and
verification compressions. For each chain the line is the set of points with the same fee as that
chain's optimum (the WOTS chain count is held at the optimum's value); all feasible sets lie on or
above it, and the optimum is where the cloud touches it.
"""
import contextlib
import io
import pathlib
import runpy

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent / "figures"
with contextlib.redirect_stdout(io.StringIO()):
    ns = runpy.run_path(str(HERE / "sensitivity.py"))
base, pick, fees, f50 = ns["base"], ns["pick"], ns["fees"], ns["f50"]

C = {"eth": "#257de0", "op": "#00b894", "btc": "#ee7fac"}
INK, INK2, GRID, DOT = "#191919", "#666666", "#e6e6e6", "#c4c4c4"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8, "axes.titlesize": 8.5,
    "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
    "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.linewidth": 0.6, "svg.fonttype": "none", "pdf.fonttype": 42,
})

XMAX, YMIN, YMAX = 12_000, 150, 60_000
xs = np.linspace(3_000, XMAX, 400)
ys = np.geomspace(YMIN, YMAX, 400)
X, Y = np.meshgrid(xs, ys)
LABEL = {"btc": "Bitcoin", "op": "OP Mainnet", "eth": "Ethereum, Arbitrum One, Polygon PoS"}
REF = {"SLH-DSA-128s": (7856, 2193), "SLH-DSA-128-24 (too slow to sign)": (3856, 298)}
TITLE = {"ordinary": "Ordinary ($2^{16}$)", "high": "High-volume ($2^{20}$)", "extreme": "Extreme ($2^{24}$)"}

fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.8), sharey=True)
for ax, cl in zip(axes, ["ordinary", "high", "extreme"]):
    c = base[(base["class"] == cl) & (base.sec_at_10x >= 100)]
    ax.scatter(c["size"], c.sv, s=3, color=DOT, lw=0, zorder=1, rasterized=True)
    for ch in ["btc", "op", "eth"]:
        p = pick(base, ch, cl, f50)
        if ch == "btc":
            ax.axvline(p["size"], color=C[ch], lw=1.0, zorder=2)
        else:
            grid = pd.DataFrame({"size": X.ravel(), "sv": Y.ravel(), "chains": p["chains"]})
            fz = fees(grid)[ch].to_numpy().reshape(X.shape)
            ax.contour(X, Y, fz, levels=[f50.loc[p.name, ch]], colors=[C[ch]], linewidths=1.0, zorder=2)
        ax.scatter(p["size"], p.sv, s=34, color=C[ch], edgecolor="white", lw=0.8, zorder=4,
                   marker={"btc": "o", "op": "s", "eth": "D"}[ch])
    for lab, (sx, sv) in REF.items():
        hollow = "24" in lab
        if hollow:
            ax.scatter(sx, sv, s=26, marker="o", facecolor="none", edgecolor=INK2, lw=0.9, zorder=3)
        else:
            ax.scatter(sx, sv, s=26, marker="x", color=INK2, lw=0.9, zorder=3)
        if cl == "ordinary":
            ax.annotate(lab, (sx, sv), xytext=(4, -6) if hollow else (5, 5), textcoords="offset points",
                        fontsize=6.3, color=INK2, va="top" if hollow else "bottom")
    ax.set_title(TITLE[cl], color=INK)
    ax.set_yscale("log")
    ax.set_xlim(3_000, XMAX)
    ax.set_ylim(YMIN, YMAX)
    ax.set_xticks([4_000, 6_000, 8_000, 10_000, 12_000])
    ax.set_xticklabels(["4", "6", "8", "10", "12"])
    ax.grid(True, which="major", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.set_xlabel("Signature size (kB)")
axes[0].set_ylabel("Verification compressions")
handles = [plt.Line2D([], [], color=C[ch], lw=1.0, marker={"btc": "o", "op": "s", "eth": "D"}[ch],
                      ms=5, mec="white", label=LABEL[ch] + " optimum and equal-fee line")
           for ch in ["btc", "op", "eth"]]
handles.append(plt.Line2D([], [], color=DOT, lw=0, marker="o", ms=3, label="Feasible sets"))
fig.legend(handles=handles, loc="lower center", ncol=2, frameon=False, fontsize=7,
           bbox_to_anchor=(0.5, -0.12))
fig.tight_layout()
for ext in ("svg", "pdf"):
    fig.savefig(OUT / f"fig_tradeoff.{ext}", bbox_inches="tight", dpi=300)
