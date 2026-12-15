"""Decision map: the family threshold rho* as a function of the budget q and the signing bound C_s.

Usage : python main/analysis/decision_map.py      (after explore/decision_map.py)
Input : results/decision_map/candidates.csv (every admissible-by-security set of q = 2^12 ... 2^32 with
        its signing cost), the measured gas models of selection.py
Output: results/decision_map/threshold.csv  one row per (q, C_s): rho*, the vertices adjacent at rho*,
                                             the hull size and the families on it
        results/decision_map/hull.csv       every hull vertex per (q, C_s) with its rho interval

rho_P (column rho_star) is the supremum of the price ratios at which a PORS+FP set is optimal. "contiguous" says
whether the PORS+FP vertices form one run of the hull (if not, a FORS-based vertex lies between two PORS+FP
vertices, and below rho_P PORS+FP is not optimal throughout); "measured_pair" whether both vertices adjacent at
rho_P were measured.
"""
import contextlib
import io
import os
import pathlib
import sys

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
with contextlib.redirect_stdout(io.StringIO()):
    import selection as S                       # gas models (measured, SHA-256 precompile) and hull()
    sys.path.insert(0, str(HERE.parent / "explore"))
    import neighbourhood as NB                  # target-sum, forced-tree and m_max variants

D = S.RES / "decision_map"
T_SERVER = 47.5e-9                              # s per compression, one server core
T_WALLET = (368_575_228 / 106_793) / 168e6      # s per compression, Cortex-M4 at 168 MHz
CS_GRID = [int(round(2 ** e)) for e in np.arange(13, 28.01, 0.5)]


def label(r):
    return f"{r.family}({r.h},{r.d},{r.a},{r.k},{r.w})"


def main():
    c = pd.read_csv(D / "candidates.csv")
    c = c[(c.sec_at_10x >= 100) & (c.w >= S.W_MIN)].copy()
    c["variant"] = "main search"
    rows, hv = [], []
    for cls, C in c.groupby("class"):
        q = int(cls[1:])
        if not os.environ.get("NO_VARIANTS"):          # as in the selection: S, forced trees, m_max (coarser grid)
            V = NB.make_variants(C.rename(columns={"class": "cls"}), lambda _: max(CS_GRID),
                                 mmax_steps=range(-24, 9, 4))
            C = pd.concat([C, V], ignore_index=True)
        C["dd"] = S.calldata_units(C)
        C["x"] = S.exec_gas(C)
        for cs in CS_GRID:
            F = C[C.sg <= cs]
            if F.empty:
                continue
            H = S.hull(F)
            for _, r in H.iterrows():
                hv.append(dict(q=q, cs=cs, set=S.label(r), family=r.family, bytes=int(r.dd), exec_gas=round(r.x, 1),
                               sg=int(r.sg), rho_from=r.rho_from, rho_to=r.rho_to))
            # rho_star: the price ratio up to which a PORS+FP set (smallest signatures) is optimal; above it a
            # FORS-based set (FORS+C, FORS or the SLH-DSA construction) with more bytes and less gas takes over
            pf = H[H.family == "W+C_P+FP"]
            if pf.empty:
                rs, below, above = 0.0, None, label(H.iloc[-1])
            else:
                i = pf.rho_to.idxmax()
                rs = float(pf.rho_to.max())
                below = S.label(H.loc[i])
                above = S.label(H.loc[i - 1]) if np.isfinite(rs) else None
            at_eth = H[(H.rho_from <= 1 / 16) & (H.rho_to > 1 / 16)].iloc[0]
            contiguous = pf.empty or (pf.index.max() - pf.index.min() + 1 == len(pf))
            meas = S.is_measured(H)
            mpair = (not pf.empty) and np.isfinite(rs) and bool(meas.loc[i]) and bool(meas.loc[i - 1])
            rows.append(dict(q=q, cs=cs, server_s=cs * T_SERVER, wallet_s=cs * T_WALLET, n_sets=len(F),
                             rho_star=rs, bytes_per_gas=(1 / rs if rs > 0 else np.inf),
                             below=below, above=above, hull_size=len(H), n_variants=int((F.variant != "main search").sum()),
                             optimum_at_1_16=S.label(at_eth), family_at_1_16=at_eth.family,
                             families=" ".join(sorted(set(H.family))), contiguous=contiguous, measured_pair=mpair))
    th = pd.DataFrame(rows)
    th.to_csv(D / "threshold.csv", index=False)
    pd.DataFrame(hv).to_csv(D / "hull.csv", index=False)
    print(th.pivot(index="cs", columns="q", values="rho_star").round(4).to_string())


if __name__ == "__main__":
    main()
