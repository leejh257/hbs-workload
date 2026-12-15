"""Set-level uncertainty of the gas fits, propagated to the choices and to rho_P.

fit_uncertainty.py moves every unmeasured set of a family by one common factor, which keeps their order. Here
each unmeasured set gets its own error, as a prediction would:

  for b = 1..B, for each family fit (SLH-DSA construction, W+C and W+C_F+C, PORS+FP):
    1. refit the coefficients on the set means with resampled set-level residuals (residual bootstrap);
    2. price every unmeasured set with the refitted coefficients times (1 + e), e drawn independently per set
       from that family's leave-one-set-out relative errors;
  measured sets keep their measured mean. Then select as in selection.py.

Also reports the coefficients' bootstrap standard errors and the condition number of each design (columns
scaled to unit norm).

Usage : PYTHONPATH=analysis:explore python analysis/fit_bootstrap.py [B]
Output: results/selection/fit_bootstrap.csv (one row per replicate and class),
        results/selection/fit_bootstrap_summary.csv, results/selection/fit_coefficients.csv
"""
import contextlib
import io
import sys

import numpy as np
import pandas as pd

with contextlib.redirect_stdout(io.StringIO()):
    import selection as S
    import pfp_gas as PG
    import forsc_gas as FG
    import spx_fit as SF

B = int(sys.argv[1]) if len(sys.argv) > 1 else 300
rng = np.random.default_rng(20261214)


def set_means(M, cols):
    g = M.groupby("set")
    return g[cols].first().assign(exec_gas=g.exec_gas.mean())


FITS = {
    "SPX": (SF.SETS.set_index("set")[["sv", "chains", "exec_gas"]], ["sv", "chains"]),
    "WC": (set_means(FG.M, ["sv", "chains"]), ["sv", "chains"]),
    "PF": (set_means(PG.M, ["sv", "chains", "mmax", "k"]), ["sv", "chains", "mmax", "k"]),
}


def design(df, cols):
    return np.c_[np.ones(len(df)), df[cols].to_numpy(float)]


def loo_rel(X, y):
    out = []
    for i in range(len(y)):
        m = np.arange(len(y)) != i
        c = np.linalg.lstsq(X[m], y[m], rcond=None)[0]
        out.append(X[i] @ c / y[i] - 1)
    return np.array(out)


info, coef_rows = {}, []
for fam, (D, cols) in FITS.items():
    X, y = design(D, cols), D.exec_gas.to_numpy(float)
    c = np.linalg.lstsq(X, y, rcond=None)[0]
    res = (y - X @ c) * np.sqrt(len(y) / (len(y) - X.shape[1]))   # residuals inflated for the fitted parameters
    Xs = X / np.linalg.norm(X, axis=0)
    info[fam] = dict(X=X, y=y, c=c, res=res, loo=loo_rel(X, y), cols=cols)
    boots = np.array([np.linalg.lstsq(X, X @ c + rng.choice(res, len(y)), rcond=None)[0] for _ in range(2000)])
    for name, v, se in zip(["intercept"] + cols, c, boots.std(axis=0)):
        coef_rows.append(dict(fit=fam, term=name, coef=round(v, 1), boot_se=round(se, 1), sets=len(y),
                              cond_scaled=round(float(np.linalg.cond(Xs)), 1),
                              max_loo=round(float(np.abs(info[fam]["loo"]).max()), 4)))
pd.DataFrame(coef_rows).to_csv(S.OUT / "fit_coefficients.csv", index=False)

cand = S.cand[S.cand.sec_at_10x >= 100].copy()
cand["mmax"] = PG.mmax_of(cand)
meas = S.is_measured(cand)
fam_of = np.where(cand.family == "SPX", "SPX", np.where(cand.family == "W+C_P+FP", "PF", "WC"))
base = S.exec_gas(cand)                    # measured means where measured
Xc = {f: design(cand, info[f]["cols"]) for f in info}


def replicate():
    g = base.copy()
    for f, I in info.items():
        cb = np.linalg.lstsq(I["X"], I["X"] @ I["c"] + rng.choice(I["res"], len(I["y"])), rcond=None)[0]
        sel = (fam_of == f) & ~meas.to_numpy()
        e = rng.choice(I["loo"], sel.sum())
        g[sel] = (Xc[f][sel] @ cb) * (1 + e)
    return g


orig = S.exec_gas
rows = []
for b in range(B + 1):
    g = base if b == 0 else replicate()
    S.exec_gas = lambda df, model="measured", h="sha256", scale=1.0, g=g: g.loc[df.index]
    for cl in S.CLASSES:
        C = cand[cand["class"] == cl].copy()
        C["dd"] = S.calldata_units(C)
        C["x"] = g.loc[C.index]
        H = S.hull(C)
        pf = H[H.family == "W+C_P+FP"]
        fe = S.eth_ref(C)
        ie = S.best(fe, C)
        alt = fe[C.family != C.loc[ie, "family"]].min()
        r = dict(b=b, cls=cl, rho_P=float(pf.rho_to.max()) if len(pf) else 0.0,
                 contiguous=bool(len(pf) == 0 or pf.index.max() - pf.index.min() + 1 == len(pf)),
                 eth=S.label(C.loc[ie]), eth_family=C.loc[ie, "family"], eth_w=int(C.loc[ie, "w"]),
                 eth_margin_other_family=float(alt / fe.min() - 1))
        for q in ("p50", "mean"):
            fo = S.l2_fee(C, "op", q)
            r[f"op_{q}"] = S.label(C.loc[fo.idxmin()])
            r[f"op_{q}_family"] = C.loc[fo.idxmin(), "family"]
        rows.append(r)
S.exec_gas = orig
out = pd.DataFrame(rows)
out.to_csv(S.OUT / "fit_bootstrap.csv", index=False)

bs = out[out.b > 0]
summ = []
for cl in S.CLASSES:
    o, x = out[(out.b == 0) & (out.cls == cl)].iloc[0], bs[bs.cls == cl]
    summ.append(dict(cls=cl, B=len(x), rho_P=round(o.rho_P, 4), rho_P_p05=round(x.rho_P.quantile(.05), 4),
                     rho_P_p95=round(x.rho_P.quantile(.95), 4),
                     eth_choice=o.eth, eth_same_set=round((x.eth == o.eth).mean(), 3),
                     eth_same_family=round((x.eth_family == o.eth_family).mean(), 3),
                     eth_w4=round((x.eth_w == 4).mean(), 3),
                     eth_families=x.eth_family.value_counts(normalize=True).round(3).to_dict(),
                     op_p50_choice=o.op_p50, op_p50_same_family=round((x.op_p50_family == o.op_p50_family).mean(), 3),
                     op_mean_choice=o.op_mean, op_mean_same_family=round((x.op_mean_family == o.op_mean_family).mean(), 3),
                     contiguous=round(x.contiguous.mean(), 3)))
summ = pd.DataFrame(summ)
summ.to_csv(S.OUT / "fit_bootstrap_summary.csv", index=False)
print(pd.DataFrame(coef_rows).to_string(index=False))
print(summ.T.to_string())
