"""What selecting with the extrapolated SLH-DSA gas fit, instead of measured gas, would change.

Usage : PYTHONPATH=main/analysis python main/analysis/model_vs_measured.py   (from the repository root)
Output: results/selection/model_vs_measured_op.csv     OP Mainnet minimax set chosen with each gas model, its
                                                        regret as predicted and as realised under measured gas
        results/selection/model_vs_measured_single.csv  set chosen at single prices on every chain
        results/selection/model_vs_measured_rho.csv     rho_P (upper end of the PORS+FP region) under each model
"""
import contextlib
import io

import pandas as pd

with contextlib.redirect_stdout(io.StringIO()):
    import selection as S

rows = []
for qs, name in ((("p10", "p50", "p90"), "p10-p90"), (("p10", "p50", "p90", "mean"), "p10-p90+mean")):
    for cl in S.CLASSES:
        C = S.cand[(S.cand["class"] == cl) & (S.cand.sec_at_10x >= 100)]
        reg = {}
        for m in ("extrapolated", "measured"):
            M = pd.DataFrame({q: S.l2_fee(C, "op", q, m) for q in qs}, index=C.index)
            reg[m] = (M / M.min() - 1).max(axis=1)
        ie, im = reg["extrapolated"].idxmin(), reg["measured"].idxmin()
        rows.append(dict(scen=name, cls=cl, chosen_by_model=S.label(C.loc[ie]),
                         predicted=round(reg["extrapolated"][ie], 4), actual=round(reg["measured"][ie], 4),
                         chosen_by_measurement=S.label(C.loc[im]), best=round(reg["measured"][im], 4)))
op = pd.DataFrame(rows)
op.to_csv(S.OUT / "model_vs_measured_op.csv", index=False)
print(op.to_string(index=False))

rows = []
for cl in S.CLASSES:
    C = S.cand[(S.cand["class"] == cl) & (S.cand.sec_at_10x >= 100)]
    for ch, f in (("ethereum", lambda m: S.eth_ref(C, m)), ("op p50", lambda m: S.l2_fee(C, "op", "p50", m)),
                  ("op mean", lambda m: S.l2_fee(C, "op", "mean", m)), ("op p90", lambda m: S.l2_fee(C, "op", "p90", m)),
                  ("arbitrum p50", lambda m: S.l2_fee(C, "arbitrum", "p50", m))):
        fe, fm = f("extrapolated"), f("measured")
        ie, im = S.best(fe, C), S.best(fm, C)
        rows.append(dict(cls=cl, chain=ch, model_pick=S.label(C.loc[ie]), measured_pick=S.label(C.loc[im]),
                         excess=round(fm[ie] / fm[im] - 1, 4)))
sp = pd.DataFrame(rows)
sp.to_csv(S.OUT / "model_vs_measured_single.csv", index=False)
print(sp.to_string(index=False))

hl = pd.read_csv(S.OUT / "hull.csv")
r = hl[hl.family == "W+C_P+FP"].groupby(["gas_model", "cls"]).rho_to.max().unstack(0)
r["shift"] = r.extrapolated / r.measured - 1
r.to_csv(S.OUT / "model_vs_measured_rho.csv")
print(r.round(4).to_string())
