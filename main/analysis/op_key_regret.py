"""Regret of single recommended sets over the OP Mainnet distribution of per-key effective price ratios.

Input : results/bigquery/52_op_key_rho*.csv (sql/52_op_key_rho.sql), results/selection/hull.csv (measured gas).
Each budget class is evaluated on the keys whose activity matches it (transactions per 184-day window: ordinary
1 to 999, high-volume 1,000 or more, extreme 10,000 or more) and on all keys. For each hull vertex the fee
b + rho*g is compared with the lower envelope of the hull at each key's ratio (bin midpoints), and the regret is
averaged with each key weighted equally ("keys") and with each key weighted by its transactions ("txs").
Restricting candidates to hull vertices is exact: mean regret is linear in (b, g) with positive weights, so it is
minimised by the vertex optimal at the ratio B/A, A = mean(w/env), B = mean(w*rho/env).
Output: results/selection/op_key_regret.csv and op_key_regret_best.csv.
"""
import pathlib
import numpy as np
import pandas as pd

R = pathlib.Path(__file__).resolve().parents[1]
H = pd.read_csv(R / "results" / "selection" / "hull.csv")
H = H[H.gas_model == "measured"]
POP = {"ordinary": ["a) 1-9", "b) 10-99", "c) 100-999"],
       "high": ["d) 1000-9999", "e) >=10000"],
       "extreme": ["e) >=10000"]}
REC = pd.read_csv(R / "results" / "sensitivity" / "recommended.csv").set_index("cls")   # analysis/robustness.py
rows = []
for win, fn in (("2025-11 to 2026-04", "52_op_key_rho_prev.csv"), ("2026-05 to 2026-10", "52_op_key_rho.csv")):
    D0 = pd.read_csv(R / "results" / "bigquery" / fn)
    for cl, h in H.groupby("cls"):
        for popname, acts in (("matching", POP[cl]), ("all keys", None)):
            D = D0 if acts is None else D0[D0.activity.isin(acts)]
            D = D.groupby("log10_rho_lo", as_index=False)[["keys", "txs"]].sum()
            rho = 10 ** (D.log10_rho_lo.values + 0.01)
            F = h.bytes.values[:, None] + rho[None, :] * h.exec_gas.values[:, None]
            env = F.min(0)
            reg = F / env - 1
            for wname in ("keys", "txs"):
                w = D[wname].values.astype(float)
                rstar = np.sum(w * rho / env) / np.sum(w / env)
                for i, r in enumerate(h.itertuples()):
                    rows.append(dict(window=win, cls=cl, population=popname, weight=wname, label=r.label,
                                     family=r.family, measured=r.measured, mean_regret=np.average(reg[i], weights=w),
                                     rho_star=rstar, keys=int(D["keys"].sum()), txs=int(D.txs.sum())))
                k_ = REC.loc[cl]                    # the recommended Ethereum set, not a hull vertex in general
                rr = (k_.bytes + rho * k_.exec_gas) / env - 1
                rows.append(dict(window=win, cls=cl, population=popname, weight=wname, label=k_.label,
                                 family=k_.family, measured=True, mean_regret=np.average(rr, weights=w),
                                 rho_star=rstar, keys=int(D["keys"].sum()), txs=int(D.txs.sum()), recommended=True))
out = pd.DataFrame(rows)
out.to_csv(R / "results" / "selection" / "op_key_regret.csv", index=False)
out["recommended"] = out.get("recommended", False)
out["recommended"] = out["recommended"].fillna(False).astype(bool)
best = (out[~out.recommended].sort_values("mean_regret").groupby(["window", "cls", "population", "weight"], as_index=False).first())
eth = {cl: REC.loc[cl, "label"] for cl in ("ordinary", "high", "extreme")}
_rg = pd.read_csv(R / "results" / "selection" / "regret.csv")    # the set optimal at OP Mainnet's median prices
_rg = _rg[(_rg.gas_model == "measured") & (_rg.scenarios == "op, joint p10/p50/p90")].set_index("cls")
med = {cl: _rg.loc[cl, "median_optimum"] for cl in ("ordinary", "high", "extreme")}
def get(r, lab):
    m = out[(out.window == r.window) & (out.recommended == (lab in eth.values())) & (out.cls == r.cls) & (out.population == r.population) & (out.weight == r.weight) & (out.label == lab)]
    return m.mean_regret.iloc[0] if len(m) else np.nan
best["eth_set_regret"] = [get(r, eth[r.cls]) for r in best.itertuples()]
best["op_median_set_regret"] = [get(r, med[r.cls]) for r in best.itertuples()]
best.to_csv(R / "results" / "selection" / "op_key_regret_best.csv", index=False)
pd.set_option("display.width", 250)
print(best[["window", "cls", "population", "weight", "label", "mean_regret", "rho_star", "eth_set_regret", "op_median_set_regret", "keys"]].round(4).to_string(index=False))
