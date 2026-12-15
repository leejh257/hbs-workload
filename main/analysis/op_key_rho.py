"""Per-key effective price ratios on OP Mainnet (sql/52_op_key_rho.sql) against the PORS+FP threshold rho_P.

Input : results/bigquery/52_op_key_rho.csv (May to October 2026) and 52_op_key_rho_prev.csv (November 2025 to
        April 2026): histogram of log10(rho_eff) in bins of 0.02 by activity class, with keys, transactions and
        the sums of beta and alpha per bin.
Output: results/selection/op_key_rho.csv: for each window, activity class and class threshold rho_P, the share
        of keys and of transactions whose key has rho_eff below rho_P (bins straddling rho_P are split
        log-linearly), and the population ratio sum(beta)/sum(alpha); results/selection/op_key_rho_quantiles.csv.
"""
import pathlib

import numpy as np
import pandas as pd

R = pathlib.Path(__file__).resolve().parents[1]
hull = pd.read_csv(R / "results" / "selection" / "hull.csv")
hull = hull[hull.gas_model == "measured"]
RHO_P = hull[hull.family == "W+C_P+FP"].groupby("cls").rho_to.max().to_dict()
W = 0.02


def share_below(d, col, rho):
    x = np.log10(rho)
    lo = d.log10_rho_lo
    full = d.loc[lo + W <= x, col].sum()
    part = d.loc[(lo < x) & (lo + W > x)]
    full += (part[col] * (x - part.log10_rho_lo) / W).sum()
    return full / d[col].sum()


def quantile(d, col, p):
    d = d.sort_values("log10_rho_lo")
    c = d[col].cumsum() / d[col].sum()
    i = np.searchsorted(c.values, p)
    return 10 ** (d.log10_rho_lo.values[i] + W / 2)


rows, qrows = [], []
for win, fn in (("2026-05 to 2026-10", "52_op_key_rho.csv"), ("2025-11 to 2026-04", "52_op_key_rho_prev.csv")):
    D = pd.read_csv(R / "results" / "bigquery" / fn)
    groups = [("all keys", D)] + list(D.groupby("activity"))
    for act, d in groups:
        d = d.groupby("log10_rho_lo", as_index=False)[["keys", "txs", "sum_beta", "sum_alpha"]].sum()
        for cl, rp in RHO_P.items():
            rows.append(dict(window=win, activity=act, cls=cl, rho_P=round(rp, 5),
                             keys=int(d["keys"].sum()), txs=int(d.txs.sum()),
                             share_keys_below=round(share_below(d, "keys", rp), 4),
                             share_txs_below=round(share_below(d, "txs", rp), 4),
                             population_rho=round(d.sum_beta.sum() / d.sum_alpha.sum(), 5)))
        qrows.append(dict(window=win, activity=act, **{f"keys_p{int(100 * p)}": quantile(d, "keys", p) for p in (.1, .25, .5, .75, .9)},
                          **{f"txs_p{int(100 * p)}": quantile(d, "txs", p) for p in (.1, .25, .5, .75, .9)}))
out = pd.DataFrame(rows)
out.to_csv(R / "results" / "selection" / "op_key_rho.csv", index=False)
q = pd.DataFrame(qrows)
q.to_csv(R / "results" / "selection" / "op_key_rho_quantiles.csv", index=False)
pd.set_option("display.width", 250)
print(out.to_string(index=False))
print(q.round(5).to_string(index=False))
