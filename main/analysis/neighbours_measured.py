"""Measured gas of the near-optimal sets that the selection priced with the fit (results/selection/neighbours.csv;
measured in gasbench/results/neighbours_evm_gas.csv, EthereumJS EVM, 4 signatures each), and their fee against the
selected set on Ethereum (rho = 1/16, floor 40, which binds for none of them).
Calldata depends only on the bytes, so the fee with measured gas is the fitted fee minus fitted plus measured gas.
The selected set's fee F0 follows from the fitted rows: F_i = F0 (1 + e_i), F_i - g_i = c_i, with c_i - c_0 from the
byte counts (16 gas per byte, 4 per zero byte, a random byte being zero with probability 1/256).
Writes results/selection/neighbours_measured.csv."""
import pathlib
import numpy as np, pandas as pd
R = pathlib.Path(__file__).resolve().parents[1]
CB = 16 - 12 / 256                       # expected calldata gas per random signature byte
g = pd.read_csv(R / "gasbench/results/neighbours_evm_gas.csv"); assert (g.valid == 1).all()
m = g.groupby("set").exec_gas.agg(["mean", "count"])
n = pd.read_csv(R / "results/selection/neighbours.csv")
fam = {"W+C_F+C": "fc", "W+C": "wc"}
n["set"] = [f"nb_{r.cls[:3]}_{fam[r.family]}_{r.h}_{r.d}_{r.a}_{r.k}_{r.w}_S{int(r.swn)}" for r in n.itertuples()]
n["meas_gas"] = n.set.map(m["mean"]); n["n_sig"] = n.set.map(m["count"])
parts = []
for cl, C in n.groupby("cls", sort=False):
    s = C[C.extra_pct == 0].iloc[0]
    o = C[C.extra_pct > 0]
    F0 = np.median((o.gas - s.gas + CB * (o["size"] - s["size"])) / (o.extra_pct / 100))
    C = C.copy()
    C["F0"] = F0
    C.loc[C.extra_pct == 0, "meas_gas"] = s.gas
    C["fit_err_pct"] = 100 * (C.gas / C.meas_gas - 1)
    C["extra_meas_pct"] = 100 * ((F0 * (1 + C.extra_pct / 100) - C.gas + C.meas_gas) / F0 - 1)
    parts.append(C)
o = pd.concat(parts)
o.to_csv(R / "results/selection/neighbours_measured.csv", index=False)
u = o[~o.measured]
print(u[["cls", "label", "gas", "meas_gas", "fit_err_pct", "extra_pct", "extra_meas_pct"]].round(2).to_string())
print("\nunmeasured sets:", len(u), " min extra (measured) per class:")
print(u.groupby("cls").extra_meas_pct.min().round(2))
print("fit error: mean %.2f%%, max |%.2f|%%" % (u.fit_err_pct.mean(), u.fit_err_pct.abs().max()))
print("F0 spread check:", o.groupby("cls").F0.first().round(0).to_dict())
