"""Stability of the selection under the error of the family gas fits.

Every set whose gas was not measured is priced with its family fit. Here the fitted gas of every unmeasured
set of a family is moved by +/- that family's largest leave-one-set-out error (PORS+FP; W+C and W+C_F+C;
the SLH-DSA fit for the SLH-DSA construction), in all 3^3 combinations of directions, and the selection is
repeated. Measured sets keep their measured gas.

Usage : PYTHONPATH=main/analysis python main/analysis/fit_uncertainty.py   (from the repository root)
Output: results/selection/fit_uncertainty.csv  per perturbation: rho_P per class and the chosen sets
"""
import contextlib
import io
import itertools

import numpy as np
import pandas as pd

with contextlib.redirect_stdout(io.StringIO()):
    import selection as S
    import pfp_gas as PG
    import forsc_gas as FG
    import spx_fit as SF

E_PF = max(PG.loo_errors().values())
E_FC = max(FG.loo_errors().values())
E_SP = max(abs(v) for v in SF.loo().values())   # SLH-DSA fit: largest leave-one-set-out error
base_exec = S.exec_gas


def perturbed(sp, fc, pf):
    def ex(df, model="measured", h="sha256", scale=1.0):
        x = base_exec(df, model, h, scale)
        if model != "measured" or h != "sha256":
            return x
        f = pd.Series(1.0, index=df.index)
        f[df.family == "SPX"] = 1 + sp * E_SP
        f[df.family.isin(["W+C", "W+C_F+C"])] = 1 + fc * E_FC
        f[df.family == "W+C_P+FP"] = 1 + pf * E_PF
        return x.where(S.is_measured(df), x * f)
    return ex


rows = []
cand = S.cand[S.cand.sec_at_10x >= 100]
for sp, fc, pf in itertools.product((-1, 0, 1), repeat=3):
    S.exec_gas = perturbed(sp, fc, pf)
    r = dict(spx=sp, wc=fc, pfp=pf)
    for cl in S.CLASSES:
        C = cand[cand["class"] == cl].copy()
        C["dd"] = S.calldata_units(C)
        C["x"] = S.exec_gas(C)
        H = S.hull(C)
        r[f"rho_P_{cl}"] = float(H[H.family == "W+C_P+FP"].rho_to.max())
        r[f"eth_{cl}"] = S.label(C.loc[S.best(S.eth_ref(C), C)])
        r[f"op_p50_{cl}"] = S.label(C.loc[S.l2_fee(C, "op", "p50").idxmin()])
        M = pd.DataFrame({q: S.l2_fee(C, "op", q) for q in ("p10", "p50", "p90")}, index=C.index)
        reg = (M / M.min() - 1).max(axis=1)
        r[f"op_minimax_{cl}"] = S.label(C.loc[reg.idxmin()])
        r[f"op_regret_{cl}"] = round(float(reg.min()), 4)
    rows.append(r)
S.exec_gas = base_exec
out = pd.DataFrame(rows)
out.to_csv(S.OUT / "fit_uncertainty.csv", index=False)
print(f"LOO errors: PORS+FP {E_PF:.3f}, W+C/W+C_F+C {E_FC:.3f}, SLH-DSA {E_SP:.3f}")
for c in out.columns[3:]:
    v = out[c]
    print(f"{c:22s}", f"{v.min():.4f} to {v.max():.4f}" if not isinstance(v.iloc[0], str) else f"{v.nunique()} distinct: {sorted(v.unique())}")

# Where the Ethereum choice changes under the perturbation, by how much the alternative undercuts the measured choice
gap = []
for sp, fc, pf in itertools.product((-1, 0, 1), repeat=3):
    S.exec_gas = perturbed(sp, fc, pf)
    for cl in S.CLASSES:
        C = cand[cand["class"] == cl]
        f = S.eth_ref(C)
        m = C[S.is_measured(C)]
        fm = f[m.index].min()
        gap.append(dict(cls=cl, spx=sp, wc=fc, pfp=pf, best=S.label(C.loc[S.best(f, C)]), undercut=round(1 - f.min() / fm, 4)))
S.exec_gas = base_exec
gap = pd.DataFrame(gap)
gap.to_csv(S.OUT / "fit_uncertainty_eth.csv", index=False)
print("largest undercut of the best measured Ethereum set by an unmeasured one:", gap.groupby("cls").undercut.max().to_dict())
