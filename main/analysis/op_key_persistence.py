"""Does an OP Mainnet key keep its price ratio between two six-month windows? (sql/56_op_key_persistence.sql)

Input : results/bigquery/56_op_key_persistence.csv: keys active in both windows (W1 Nov 2025 to Apr 2026, W2 May to
        Oct 2026), a 2-D histogram of (log10 rho_eff in W1, in W2) in bins of 0.05 by activity in W2;
        results/bigquery/56_op_min_tip.csv: the ratio of a wallet that pays the base fee only, per window.
Output: results/selection/op_key_persistence.csv: for each class threshold rho_P, the share of keys (and of their W2
        transactions) on the same side of rho_P in both windows, the share above rho_P in both, and the Spearman
        rank correlation of rho_eff between the windows (bin midpoints, ties by bin); results/selection/op_min_tip.csv.
Bins straddling rho_P are assigned by their midpoint.
"""
import json
import pathlib

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

R = pathlib.Path(__file__).resolve().parents[1]
W = 0.05
hull = pd.read_csv(R / "results" / "selection" / "hull.csv")
hull = hull[hull.gas_model == "measured"]
RHO_P = hull[hull.family == "W+C_P+FP"].groupby("cls").rho_to.max().to_dict()

d = pd.read_csv(R / "results" / "bigquery" / "56_op_key_persistence.csv")
x1, x2 = d.log10_rho1_lo + W / 2, d.log10_rho2_lo + W / 2
rows = []
for cls, rp in RHO_P.items():
    t = np.log10(rp)
    a1, a2 = x1 >= t, x2 >= t
    for col in ("keys", "txs2"):
        n = d[col].sum()
        rows.append(dict(cls=cls, rho_P=rp, weight=col, same_side=d[col][a1 == a2].sum() / n,
                         above_both=d[col][a1 & a2].sum() / n, above_w1=d[col][a1].sum() / n, above_w2=d[col][a2].sum() / n,
                         same_side_indep=(d[col][a1].sum() / n) * (d[col][a2].sum() / n)
                         + (1 - d[col][a1].sum() / n) * (1 - d[col][a2].sum() / n)))
out = pd.DataFrame(rows)
# Spearman over keys from the binned data: expand by key counts (bins as ranks)
rep = np.repeat(np.arange(len(d)), d["keys"].values)
rho_s = spearmanr(x1.values[rep], x2.values[rep]).correlation
out["spearman_keys"] = rho_s
out["n_keys"] = int(d["keys"].sum())
out.to_csv(R / "results" / "selection" / "op_key_persistence.csv", index=False)

mt = pd.read_csv(R / "results" / "bigquery" / "56_op_min_tip.csv")
mt["p50"] = mt.rho_min_tip_percentiles.map(lambda s: json.loads(s)[50])
mt["p90"] = mt.rho_min_tip_percentiles.map(lambda s: json.loads(s)[90])
mt[["win", "rho_min_tip_pooled", "p50", "p90"]].to_csv(R / "results" / "selection" / "op_min_tip.csv", index=False)
print(f"{int(d['keys'].sum()):,} keys in both windows, Spearman {rho_s:.3f}")
print(out.round(3).to_string(index=False))
print(mt[["win", "rho_min_tip_pooled", "p50", "p90"]].to_string(index=False))
