"""Price ratios of ERC-4337 accounts on OP Mainnet (sql/54_op_erc4337_rho.sql) against the PORS+FP threshold rho_P.

Input : results/bigquery/54_op_erc4337_rho.csv (May to October 2026): histogram of log10 X, X = sum(c)/sum(beta)
        per sender, in bins of 0.02 by activity class, with accounts, operations and the sums of beta and c.
        c is the layer-1 data price per byte (wei), beta the gas price the operation paid (wei/gas).
Model : a bundler that passes the layer-1 data cost of a signature byte on at markup k gives the account
        rho_eff = beta / (16 beta + k c) = 1 / (16 + k X). An account prefers PORS+FP iff rho_eff < rho_P,
        i.e. iff log10 X > log10((1/rho_P - 16) / k).
Output: results/selection/op_erc4337_rho.csv: for k in {1, 1.5, 2}, each budget class (threshold rho_P) and each
        weighting (accounts, operations), the share of ERC-4337 accounts with rho_eff >= rho_P, i.e. that should
        choose WOTS+C/FORS(+C); bins straddling the threshold are split linearly in log10 X. Also the
        population ratio 1/(16 + k sum(c)/sum(beta)) and the median rho_eff by accounts.
"""
import pathlib

import numpy as np
import pandas as pd

R = pathlib.Path(__file__).resolve().parents[1]
W = 0.02
hull = pd.read_csv(R / "results" / "selection" / "hull.csv")
hull = hull[hull.gas_model == "measured"]
RHO_P = hull[hull.family == "W+C_P+FP"].groupby("cls").rho_to.max().to_dict()

d = pd.read_csv(R / "results" / "bigquery" / "54_op_erc4337_rho.csv")


def share_above_x(col, x):
    """Share of `col` in bins with log10 X below x (these accounts have rho_eff above the threshold)."""
    lo = d.log10_x_lo
    s = d.loc[lo + W <= x, col].sum()
    part = d.loc[(lo < x) & (lo + W > x)]
    s += (part[col] * (x - part.log10_x_lo) / W).sum()
    return s / d[col].sum()


def median_x(col):
    e = d.sort_values("log10_x_lo")
    c = e[col].cumsum() / e[col].sum()
    return float(e.log10_x_lo[c >= 0.5].iloc[0]) + W / 2


rows = []
for k in (1.0, 1.5, 2.0):
    pop = 1 / (16 + k * d.sum_c.sum() / d.sum_beta.sum())
    med = 1 / (16 + k * 10 ** median_x("accounts"))
    for cls, rp in RHO_P.items():
        x = np.log10((1 / rp - 16) / k)
        for col in ("accounts", "ops"):
            rows.append(dict(markup=k, cls=cls, rho_P=rp, weight=col, share_fors=share_above_x(col, x),
                             population_rho=pop, median_rho_accounts=med))
out = pd.DataFrame(rows)
out.to_csv(R / "results" / "selection" / "op_erc4337_rho.csv", index=False)
print(f"{int(d.accounts.sum()):,} accounts, {int(d.ops.sum()):,} operations, "
      f"{100 * d.ops_sponsored.sum() / d.ops.sum():.0f}% sponsored")
print(out.pivot_table(index=["markup", "weight"], columns="cls", values="share_fors").round(3))
print(out.groupby("markup")[["population_rho", "median_rho_accounts"]].first().round(4))
