"""Sensitivity: the WOTS+C/FORS(+C) gas fit with a term per few-time tree (Sect. 4.4; reviewer request after the
hold-out test showed the fit without it underestimating sets with many trees). Run with FG_KTERM=1 and
SELECTION_DIR=selection_kterm so that no main result is overwritten. Reports the fit, its errors, and whether any
Ethereum choice, rho_P or the regret of the recommended sets changes. Output: results/sensitivity/fit_kterm.json"""
import contextlib, io, json, os
import numpy as np, pandas as pd
assert os.environ.get("FG_KTERM") and os.environ.get("SELECTION_DIR"), "run with FG_KTERM=1 SELECTION_DIR=selection_kterm"
with contextlib.redirect_stdout(io.StringIO()):
    import selection as S
FG = S.FG
feas = S.cand[S.cand.sec_at_10x >= 100]
base = pd.read_csv(S.RES / "selection" / "hull.csv")
base = base[base.gas_model == "measured"]
rhoP_base = base[base.family == "W+C_P+FP"].groupby("cls").rho_to.max().to_dict()
out = dict(coef=list(FG.COEF), max_err=FG.FIT_ERR, max_loo=max(FG.loo_errors().values()))
rec = pd.read_csv(S.RES / "sensitivity" / "recommended.csv").set_index("cls")
rows = {}
for cl in S.CLASSES:
    C = feas[feas["class"] == cl].copy()
    r = {}
    for fl in (64, 40):
        f = S.evm_gas(C, fl, bundle="op")
        r[f"eth_{fl}"] = S.label(C.loc[f.idxmin()])
        rr = rec.loc[cl]
        m = (C.family == rr.family) & (C.h == rr.h) & (C.d == rr.d) & (C.a == rr.a) & (C.k == rr.k) & (C.w == rr.w) & \
            (S.FG.swn_of(C) == int(rr.swn))
        r[f"rec_extra_{fl}"] = float(f[m].min() / f.min() - 1)
        r[f"opt_measured_{fl}"] = bool(C.loc[f.idxmin(), "_meas"])
    rows[cl] = r
out["classes"] = rows
hk = pd.read_csv(S.OUT / "hull.csv"); hk = hk[hk.gas_model == "measured"]
out["rho_P_kterm"] = hk[hk.family == "W+C_P+FP"].groupby("cls").rho_to.max().to_dict()
out["rho_P_base"] = rhoP_base
# change of the fitted gas of the unmeasured WOTS+C/FORS(+C) sets of the ordinary class
o = feas[(feas["class"] == "ordinary") & feas.family.isin(["W+C", "W+C_F+C"]) & ~feas._meas.astype(bool)]
f_no = 31426.78861698561 + 351.6560845091628 * o.sv + 198.23776728512274 * o.chains   # the reference fit (forsc_gas.py without FG_KTERM)
f_k = FG.COEF[0] + FG.COEF[1] * o.sv + FG.COEF[2] * o.chains + FG.COEF[3] * o.k
d = f_k / f_no - 1
out["ordinary_unmeasured_change"] = dict(n=int(len(o)), min=float(d.min()), median=float(d.median()), max=float(d.max()),
                                         k_min=int(o.k.min()), k_max=int(o.k.max()))
json.dump(out, open(S.RES / "sensitivity" / "fit_kterm.json", "w"), indent=1)
print(json.dumps(out, indent=1))
