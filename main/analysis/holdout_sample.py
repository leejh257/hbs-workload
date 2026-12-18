"""Random hold-out sets for the gas fits (Sect. 4.4; Online Resource 1, Table S4b): admissible sets of the three
classes whose fitted Ethereum fee (one ERC-4337 operation, floor 64) is at least 10% above the class optimum and
whose gas is not measured and k <= 40 (the FORS(+C) verifier's limit), drawn at random (seed 2026), 15 per family (W+C, W+C_F+C, W+C_P+FP), 5 per class.
Writes results/selection/holdout_sample.csv with the fitted gas of each set; tools in gasbench/ then measure them
(results/holdout_evm_gas.csv) and analysis/holdout.py compares. The hold-out sets are not used by any fit."""
import contextlib, io
import numpy as np, pandas as pd
with contextlib.redirect_stdout(io.StringIO()):
    import selection as S
rng = np.random.default_rng(2026)
feas = S.cand[S.cand.sec_at_10x >= 100].copy()
feas["fee"] = S.evm_gas(feas, 64, bundle="op")
feas["extra_pct"] = 100 * (feas.fee / feas.groupby("class").fee.transform("min") - 1)
pool = feas[(feas.extra_pct >= 10) & (~feas._meas.astype(bool)) & feas.family.isin(["W+C", "W+C_F+C", "W+C_P+FP"])
            & (feas.variant == "main search") & (feas.k <= 40)]   # our FORS(+C) verifier takes k <= 40
pool = pool[S.exec_gas(pool) <= 4e6]
rows = []
for fam in ("W+C", "W+C_F+C", "W+C_P+FP"):
    for cl in ("ordinary", "high", "extreme"):
        P = pool[(pool.family == fam) & (pool["class"] == cl)]
        idx = rng.choice(P.index.values, size=min(5, len(P)), replace=False)
        for i in idx:
            r = P.loc[[i]]
            rows.append(dict(cls=cl, family=fam, label=S.label(P.loc[i]), h=int(r.h.iloc[0]), d=int(r.d.iloc[0]),
                             a=int(r.a.iloc[0]), k=int(r.k.iloc[0]), w=int(r.w.iloc[0]),
                             swn=int(S.FG.swn_of(r).iloc[0]), forced=int(S.FG.forced_of(r).iloc[0]),
                             mmax=int(S.PG.mmax_of(r).round().iloc[0]), size=int(r["size"].iloc[0]),
                             sv=int(r.sv.iloc[0]), fit_gas=float(S.exec_gas(r).iloc[0]),
                             extra_pct=float(r.extra_pct.iloc[0]), pool=len(P)))
out = pd.DataFrame(rows)
out.to_csv(S.OUT / "holdout_sample.csv", index=False)
print(out.to_string())
