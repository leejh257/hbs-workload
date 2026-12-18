"""Random hold-out test of the two gas fits (Sect. 4.4; Online Resource 1, Table S-holdout).

The sets of holdout_sample.py (admissible, unmeasured, fitted Ethereum fee at least 10% above the class optimum,
15 per family, drawn at random) are measured (gasbench/results/holdout_{forsc,pfp}_evm_gas.csv) but kept out of
every fit and selection. This script predicts each with the current fits (forsc_gas.py, pfp_gas.py) and reports
the relative error of the predicted set mean. Output: results/selection/holdout.csv and a summary in holdout.json."""
import json, pathlib
import numpy as np, pandas as pd
import forsc_gas as FG, pfp_gas as PG

R = pathlib.Path(__file__).resolve().parents[1]
G = R / "gasbench"
s = pd.read_csv(R / "results" / "selection" / "holdout_sample.csv")
s["set"] = [f"ho_{i:02d}" for i in s.index]
# ho_43, a PORS+FP set with k = 39, is beyond our PORS+FP verifier (k <= 32) and is not measured
s = s[~((s.family == "W+C_P+FP") & (s.k > 32))].copy()
m = pd.concat([pd.read_csv(G / "results" / f"holdout_{f}_evm_gas.csv") for f in ("forsc", "pfp")], ignore_index=True)
assert m.valid.all(), "a hold-out signature was rejected"
s["nsig"] = s.set.map(m.groupby("set").size())
s["measured_gas"] = s.set.map(m.groupby("set").exec_gas.mean())
l = np.ceil(128 / np.log2(s.w.astype(float)))
s["chains"] = s.d * l
pred = []
for i, r in s.iterrows():
    row = s.loc[[i]]
    if r.family == "W+C_P+FP":
        pred.append(PG.COEF[0] + PG.COEF[1] * r.sv + PG.COEF[2] * r.chains + PG.COEF[3] * r.mmax + PG.COEF[4] * r.k)
    else:
        pred.append(FG.COEF[0] + FG.COEF[1] * r.sv + FG.COEF[2] * r.chains)
s["fit_gas"] = pred
s["err"] = s.fit_gas / s.measured_gas - 1
s.to_csv(R / "results" / "selection" / "holdout.csv", index=False)
summ = {}
for fam, g in [("WOTS+C/FORS(+C)", s[s.family != "W+C_P+FP"]), ("WOTS+C/PORS+FP", s[s.family == "W+C_P+FP"]), ("all", s)]:
    summ[fam] = dict(n=int(len(g)), mean_abs=float(g.err.abs().mean()), max_abs=float(g.err.abs().max()),
                     min=float(g.err.min()), max=float(g.err.max()), median_extra=float(g.extra_pct.median()),
                     gas_min=float(g.measured_gas.min()), gas_max=float(g.measured_gas.max()))
summ["signatures"] = int(s.nsig.sum())
json.dump(summ, open(R / "results" / "selection" / "holdout.json", "w"), indent=1)
print(s[["set", "cls", "label", "measured_gas", "fit_gas", "err", "extra_pct"]].to_string()); print(json.dumps(summ, indent=1))
