"""Figures 2 to 5 of the JCE manuscript (vector PDF, 84 or 174 mm wide, Liberation Sans, text at least 8 pt).

Usage : SPHINCS_PARAMS=... PYTHONPATH=main/analysis python main/analysis/make_figures.py OUTDIR
Each make_* function returns the figure; main() saves Fig2.pdf ... Fig5.pdf in OUTDIR.
Inputs: results/selection/measured_all.csv, results/decision_map/threshold.csv, results/selection/chain_rho.csv
        and the gas models of selection.py.
"""
import contextlib
import io
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np
from adjustText import adjust_text  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import NullFormatter  # noqa: E402

with contextlib.redirect_stdout(io.StringIO()):
    import selection as S

R = pathlib.Path(__file__).resolve().parents[1]
W1, W2 = 84 / 25.4, 174 / 25.4
plt.rcParams.update({"font.family": "Liberation Sans", "font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8,
                     "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8, "legend.frameon": False,
                     "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42,
                     "savefig.bbox": "tight", "savefig.pad_inches": 0.02, "mathtext.fontset": "custom",
                     "mathtext.rm": "Liberation Sans", "mathtext.it": "Liberation Sans:italic"})
STY = {"SPX": ("o", "#4d4d4d", "SLH-DSA construction"), "W+C": ("s", "#4472c4", "WOTS+C/FORS"),
       "W+C_F+C": ("D", "#70ad47", "WOTS+C/FORS+C"), "W+C_P+FP": ("^", "#c55a11", "WOTS+C/PORS+FP")}
FAM_T4 = {"SLH-DSA construction": "SPX", "WOTS+C, FORS": "W+C", "WOTS+C, FORS+C": "W+C_F+C", "WOTS+C, PORS+FP": "W+C_P+FP"}


def cand():
    c = S.cand[S.cand.sec_at_10x >= 100].copy()
    c["dd"] = S.calldata_units(c)
    c["x"] = S.exec_gas(c)
    return c


def pick(C, fam, h, d, a, k, w, swn=None, variant=None):
    m = (C.family == fam) & (C.h == h) & (C.d == d) & (C.a == a) & (C.k == k) & (C.w == w)
    if swn is not None:
        m &= C.swn == swn
    else:
        m &= C.variant == (variant or "main search")
    return C[m].iloc[0]


def make_fig2():
    """Measured gas over the extrapolation from the SLH-DSA fit, per measured set."""
    T = pd.read_csv(R / "results" / "selection" / "measured_all.csv").dropna(subset=["ratio"])
    fig, ax = plt.subplots(figsize=(W1, 2.7))
    ax.axhline(1, color="0.6", lw=0.7, zorder=1)
    for f, key in FAM_T4.items():
        mk, col, lab = STY[key]
        s = T[T.family == f]
        ax.plot(s["mean"] / 1e6, s.ratio, mk, ms=4.5, mfc=col, mec="white", mew=0.4, ls="",
                label=f"{lab} ({len(s)})", zorder=3)
    ax.set_xscale("log")
    ax.set_xlim(0.18, 5)
    ax.set_ylim(0.94, 1.36)
    ax.set_xticks([0.2, 0.5, 1, 2, 4])
    ax.set_xticklabels(["0.2", "0.5", "1", "2", "4"])
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.set_xlabel("Measured execution gas (Mgas)")
    ax.set_ylabel("Measured / hash-count model")
    ax.legend(loc="upper right", handletextpad=0.3, borderaxespad=0.2)
    fig.tight_layout()
    return fig


def make_fig3():
    """Admissible sets and the fee-optimal frontier per budget class."""
    c = cand()
    names = {"ordinary": "Ordinary, $q=2^{16}$", "high": "High-volume, $q=2^{20}$", "extreme": "Extreme, $q=2^{24}$"}
    fig, axs = plt.subplots(1, 3, figsize=(W2, 3.0), sharey=True)
    for ax, cl, L in zip(axs, S.CLASSES, "abc"):
        C = c[c["class"] == cl]
        H = S.hull(C)
        V = C[(C.dd <= 8000) & (C.x <= 9e6)]
        V = V.sample(min(len(V), 6000), random_state=1)
        ax.scatter(V.x / 1e6, V.dd, s=1.5, c="0.82", marker="o", lw=0, rasterized=True, zorder=1)
        Hv = H[(H.dd <= 8000) & (H.x <= 9e6)]
        ax.plot(Hv.x / 1e6, Hv.dd, "-", color="0.15", lw=0.9, zorder=2)
        texts = []
        for n, (_, r) in enumerate(Hv.iterrows()):
            mk, col, _ = STY[r.family]
            ax.plot(r.x / 1e6, r.dd, mk, ms=5.5, mfc=col, mec="k", mew=0.5, zorder=3)
            if r.rho_from <= 1 / 16 <= r.rho_to:      # the Ethereum choice (rho = 1/16)
                ax.plot(r.x / 1e6, r.dd, "o", ms=11, mfc="none", mec="k", mew=0.9, zorder=3)
        # vertices numbered in order of decreasing gas (increasing rho), as in Online Resource 1, Table S21
        num = Hv.sort_values("rho_from").reset_index(drop=True)
        prev = None
        for n_, r in num.iterrows():
            # a vertex next to the previous one (bytes within 80, gas within 0.15 Mgas) gets its label below left
            close = prev is not None and abs(r.dd - prev.dd) < 80 and abs(r.x - prev.x) < 1.5e5
            ax.annotate(str(n_ + 1), (r.x / 1e6, r.dd), xytext=(-4, -4) if close else (4, 3), textcoords="offset points",
                        fontsize=7, ha="right" if close else "left", va="top" if close else "bottom", zorder=4)
            prev = r
        # the Glamsterdam choice (EIP-7976 floor, one ERC-4337 operation): a square, on or off the frontier
        rg = pd.read_csv(R / "results" / "selection" / "regret.csv")
        g = rg[(rg.gas_model == "measured") & (rg.scenarios == "ethereum ERC-4337 operation, floors 64, 40 and 96")
               & (rg.cls == cl)].median_optimum.iloc[0]
        fam_g, rest = g.split("(", 1)
        h_, d_, a_, k_, w_ = map(int, rest.split(";")[0].rstrip(")").split(","))
        G = C[(C.family == fam_g) & (C.h == h_) & (C.d == d_) & (C.a == a_) & (C.k == k_) & (C.w == w_)]
        G = G[[S.label(r) == g for _, r in G.iterrows()]]
        if len(G):
            ax.plot(G.x.iloc[0] / 1e6, G.dd.iloc[0], "s", ms=10, mfc="none", mec="k", mew=0.9, zorder=3)
        ax.set_xscale("log")
        ax.set_xlim(0.15, 9)
        ax.set_ylim(3300, 8100)
        ax.set_xticks([0.2, 0.5, 1, 2, 5])
        ax.set_xticklabels(["0.2", "0.5", "1", "2", "5"])
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_xlabel("Verification gas (Mgas)")
        ax.set_title(names[cl], loc="center", pad=4)
        ax.text(-0.04 if L != "a" else -0.3, 1.03, L, transform=ax.transAxes, fontweight="bold", fontsize=9)
    axs[0].set_ylabel("On-chain bytes (non-zero equivalent)")
    hs = [plt.Line2D([], [], marker=m, ls="", mfc=col, mec="k", mew=0.5, ms=5.5, label=lab)
          for k, (m, col, lab) in STY.items() if k != "SPX"]
    hs += [plt.Line2D([], [], marker="o", ls="", mfc="0.82", mec="0.82", ms=3, label="admissible set (sample)"),
           plt.Line2D([], [], color="0.15", lw=0.9, label="frontier"),
           plt.Line2D([], [], marker="o", ls="", mfc="none", mec="k", mew=0.9, ms=9, label="Prague choice"),
           plt.Line2D([], [], marker="s", ls="", mfc="none", mec="k", mew=0.9, ms=8, label="Glamsterdam choice")]
    fig.legend(handles=hs, loc="lower center", ncol=7, bbox_to_anchor=(0.5, -0.01), columnspacing=1.0, handletextpad=0.3)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    return fig


def make_fig4():
    """rho_P over the signing bound: range over the budgets q = 2^12 ... 2^32, the three classes with their
    fit-uncertainty ranges, and the chains' ratios. Greyscale-safe: band, line styles and marker shapes."""
    th = pd.read_csv(R / "results" / "decision_map" / "threshold.csv")
    cr = pd.read_csv(R / "results" / "selection" / "chain_rho.csv", index_col=0)
    fb = pd.read_csv(R / "results" / "selection" / "fit_bootstrap_summary.csv").set_index("cls")
    fig, ax = plt.subplots(figsize=(W1, 3.2))
    g = th[th.cs >= 2 ** 14].groupby("cs").rho_star
    lo, hi, md = g.min(), g.max(), g.median()
    ax.fill_between(lo.index, lo.values, hi.values, color="0.80", lw=0, zorder=1, label="range over $q=2^{12}$ to $2^{32}$")
    ax.plot(md.index, md.values, "-", color="0.25", lw=1.0, zorder=2, label="median over $q$")
    ax.axhline(1 / 16, color="0.1", lw=0.8, ls="--", zorder=2)
    ax.text(2 ** 27.9, 1 / 16 + 0.0008, "Ethereum, Polygon (1/16)", ha="right", va="bottom")
    ax.axhline(cr.loc["arbitrum", "p50"], color="0.1", lw=0.6, ls=(0, (1, 1)), zorder=2)
    ax.text(2 ** 27.9, cr.loc["arbitrum", "p50"] - 0.0008, "Arbitrum (median)", ha="right", va="top")
    # OP percentiles: transaction-weighted quantiles of the per-key ratio (op_prices.py); the mean is the population ratio
    close = abs(cr.loc["op", "p90"] - cr.loc["op", "mean"]) < 0.004
    for q, ls, lab in (("mean", (0, (5, 2, 1, 2)), "OP mean" if not close else "OP p90 and mean"), ("p90", (0, (3, 2)), "OP p90"),
                       ("p50", (0, (1, 2)), "OP median")):
        ax.axhline(cr.loc["op", q], color="0.35", lw=0.8, ls=ls, zorder=2)
        if q == "p90" and close:
            continue
        y = max(cr.loc["op", q], cr.loc["op", "p90"]) if q == "mean" and close else cr.loc["op", q]
        ax.text(2 ** 13.15 if q != "p50" else 2 ** 23.2, y + 0.0006, lab, ha="left", va="bottom", color="0.2")
    for cl, cs, mk in (("ordinary", 97354, "o"), ("high", 1052631, "s"), ("extreme", 1052631, "^")):
        r = fb.loc[cl]
        ax.errorbar(cs, r.rho_P, yerr=[[r.rho_P - r.rho_P_p05], [r.rho_P_p95 - r.rho_P]], fmt=mk, ms=5, mfc="white",
                    mec="k", mew=0.9, ecolor="k", elinewidth=0.8, capsize=2, zorder=5,
                    label={"ordinary": "ordinary class", "high": "high-volume class", "extreme": "extreme class"}[cl])
    ax.set_xscale("log", base=2)
    ax.set_xlim(2 ** 13, 2 ** 28)
    ax.set_ylim(0, 0.07)
    ax.set_xticks([2 ** 14, 2 ** 18, 2 ** 22, 2 ** 26])
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.set_xlabel("Signing bound $C_s$ (compressions)")
    ax.set_ylabel(r"Price ratio $\rho$, $\rho_P$ (bytes per gas)")
    ax.legend(ncol=2, loc="upper center", bbox_to_anchor=(0.45, -0.22), handlelength=1.6, columnspacing=0.8)
    fig.tight_layout()
    return fig


def make_fig5():
    """Ordinary class on OP Mainnet: fee above the optimum of four sets over the observed price ratios."""
    c = cand()
    rho = {q: S.rho(q)["op"] for q in ("p10", "p50", "p90", "mean")}
    C = c[c["class"] == "ordinary"]
    grid = np.geomspace(rho["p10"], rho["mean"], 600)
    best = (C.dd.values[:, None] + C.x.values[:, None] * grid).min(0)

    import re

    FN = {"W+C": "WOTS+C/FORS", "W+C_F+C": "WOTS+C/FORS+C", "W+C_P+FP": "WOTS+C/PORS+FP", "SPX": "SLH-DSA constr."}

    def by_label(lab):                   # the sets come from the result files, so the figure follows the selection
        fam, rest = lab.split("(", 1)
        nums = [int(v) for v in rest.split(";")[0].rstrip(")").split(",")]
        m = (C.family == fam) & (C.h == nums[0]) & (C.d == nums[1]) & (C.a == nums[2]) & (C.k == nums[3]) & (C.w == nums[4])
        sv = re.search(r"S=(\d+)", rest)
        mv = re.search(r"mmax=(\d+)", rest)
        if sv:
            m &= C.swn == int(sv.group(1))
        if mv:
            m &= C.mmax == int(mv.group(1))
        if not sv and not mv:
            m &= C.variant == "main search"
        r = C[m].iloc[0]
        return r.dd, r.x

    def nice(lab):
        fam, rest = lab.split("(", 1)
        return f"{FN.get(fam, fam)} ({rest}"
    rg = pd.read_csv(R / "results" / "selection" / "regret.csv")
    rg = rg[(rg.gas_model == "measured") & (rg.scenarios == "op, joint p10/p50/p90") & (rg.cls == "ordinary")].iloc[0]
    rec = pd.read_csv(R / "results" / "sensitivity" / "recommended.csv").set_index("cls").loc["ordinary", "label"]
    j = int(np.argmin(C.dd.values + C.x.values * rho["mean"]))
    mean_lab = None
    sets = [(nice(rg.median_optimum) + ", median-optimal", by_label(rg.median_optimum), "#c55a11", "-"),
            (nice(rg.minimax) + ", minimax p10 to p90", by_label(rg.minimax), "#7030a0", "-."),
            ("mean-optimal set", (C.dd.values[j], C.x.values[j]), "#4d4d4d", ":"),
            (nice(rec) + ", recommended for Ethereum", by_label(rec), "#2e75b6", "--")]
    fig, ax = plt.subplots(figsize=(W1, 3.4))
    for lab, (dd, x), col, ls in sets:
        ax.plot(grid, 100 * ((dd + x * grid) / best - 1), ls, color=col, lw=1.6, label=lab, zorder=3)
    for q in ("p10", "p50", "p90", "mean"):
        ax.axvline(rho[q], color="0.75", lw=0.6, zorder=0)
        ax.text(rho[q] * (1.12 if q == "p10" else (0.93 if q == "p90" else (1.07 if q == "mean" else 1))), 61, q,
                ha={"p10": "left", "p90": "right", "mean": "left"}.get(q, "center"), va="bottom", color="0.35")
    ax.set_xscale("log")
    ax.set_ylim(-1.5, 60)
    ax.axhline(0, color="0.6", lw=0.5, zorder=0)
    ax.set_xlim(rho["p10"] * 0.9, rho["mean"] * 1.1)
    ax.set_xlabel(r"OP Mainnet price ratio $\rho$ (bytes per gas)")
    ax.set_ylabel("Fee above the optimum (%)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.22), ncol=1, handlelength=2.2)
    fig.tight_layout()
    return fig


def main(out):
    out = pathlib.Path(out)
    for i, f in ((2, make_fig2), (3, make_fig3), (4, make_fig4), (5, make_fig5)):
        fig = f()
        fig.savefig(out / f"Fig{i}.pdf", dpi=600)
        plt.close(fig)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
