"""Out of sample: does choosing a set from a key's OP Mainnet price ratio in one window pay in the next?
(round-7 review). Keys active in both windows (results/bigquery/56_op_key_persistence.csv, bins of 0.05 in
log10 rho_eff, bin midpoints) choose in W1 (Nov 2025 to Apr 2026) and pay W2's (May to Oct 2026) fee b + rho2*g.
Regret is against the optimum of the measured frontier at rho2 (results/selection/hull.csv). Policies, per class:
  recommended : always the recommended Ethereum set (results/sensitivity/recommended.csv, analysis/robustness.py)
  pfp_median  : always the set optimal at OP Mainnet's median price ratio
  switch_w1   : the frontier optimum at the key's W1 ratio (what "compute your ratio and choose" means)
Mean regret with each key counted once and with keys weighted by their W2 transactions, over all keys, the
keys below rho_P in W1, and each activity group (transactions in W2). Output: results/selection/op_key_oos.csv
"""
import pathlib

import numpy as np
import pandas as pd

R = pathlib.Path(__file__).resolve().parents[1]
W = 0.05
hull = pd.read_csv(R / "results" / "selection" / "hull.csv")
hull = hull[hull.gas_model == "measured"]
rec = pd.read_csv(R / "results" / "sensitivity" / "recommended.csv").set_index("cls")
rho = pd.read_csv(R / "results" / "selection" / "chain_rho.csv", index_col=0)
d = pd.read_csv(R / "results" / "bigquery" / "56_op_key_persistence.csv")
r1, r2 = 10 ** (d.log10_rho1_lo + W / 2).values, 10 ** (d.log10_rho2_lo + W / 2).values


def vertex(H, r):
    """frontier vertex optimal at each ratio r (vectorized): the one with rho_from <= r < rho_to"""
    f = H.bytes.values[None, :] + r[:, None] * H.exec_gas.values[None, :]
    return f.argmin(axis=1)


rows = []
p50 = float(rho.loc["op", "p50"])
for cls, H in hull.groupby("cls"):
    H = H.reset_index(drop=True)
    rp = H[H.family == "W+C_P+FP"].rho_to.max()
    best2 = (H.bytes.values[None, :] + r2[:, None] * H.exec_gas.values[None, :]).min(axis=1)
    fee = lambda b, g: b + r2 * g
    pol = {"recommended": fee(rec.loc[cls, "bytes"], rec.loc[cls, "exec_gas"])}
    j = vertex(H, np.array([p50]))[0]
    pol["pfp_median"] = fee(H.bytes[j], H.exec_gas[j])
    j1 = vertex(H, r1)
    pol["switch_w1"] = H.bytes.values[j1] + r2 * H.exec_gas.values[j1]
    below = r1 < rp
    for name, f in pol.items():
        reg = f / best2 - 1
        for wname, wt in (("keys", d["keys"].values), ("txs2", d["txs2"].values)):
            groups = [("all", np.ones(len(d), bool)), ("below_rho_P_in_W1", below)]
            groups += [(f"activity {a}", (d.activity == a).values) for a in sorted(d.activity.unique())]
            for grp, m in groups:
                rows.append(dict(cls=cls, policy=name, weight=wname, keys=grp,
                                 mean_regret=float((reg[m] * wt[m]).sum() / wt[m].sum())))
out = pd.DataFrame(rows)
out.to_csv(R / "results" / "selection" / "op_key_oos.csv", index=False)
pd.set_option("display.width", 200)
print(out.pivot_table(index=["keys", "weight", "policy"], columns="cls", values="mean_regret").round(4))
