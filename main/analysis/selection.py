"""Fee-optimal frontier and robust selection over prices, Ethereum rules and gas models.

Usage : python main/analysis/selection.py           (from the repository root)
Input : results/explore/candidates.csv, results/bigquery/50_prices.csv, 51_l2_prices.csv,
        gasbench/results/onchain_pfp.csv and gasbench/vectors/pfp_*.json (measured PORS+FP gas)
Output: results/selection/
  pfp_gas.csv          measured PORS+FP execution gas per set against the extrapolated model, and the fit
  hull.csv             frontier per class: the sets that are optimal for some price ratio rho, with
                       their rho interval (fee = bytes + rho * verification execution gas)
  chain_rho.csv        rho of each chain at the 10th, 50th and 90th percentile prices of the window
  regret.csv           maximum regret of the median-optimal set and of the minimax-regret set per
                       chain and scenario family

Two gas models: "extrapolated" applies the SLH-DSA fit (G0 + g * c_v + c * chains) to every family;
"measured" replaces it for PORS+FP by the fit to the PORS+FP verifier measured in gasbench/.
"""
import json
import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
RES = ROOT / "results"
OUT = RES / "selection"
OUT.mkdir(exist_ok=True)

cand = pd.read_csv(RES / "explore" / "candidates.csv")
# explore.py keeps the smallest k that reaches 128 bits at mq; where that k misses 100 bits at 10 mq,
# explore/check_larger_k.py adds the smallest k that meets both conditions (a larger k is otherwise dominated)
_lk = RES / "checks" / "larger_k.csv"
if _lk.exists():
    cand = pd.concat([cand, pd.read_csv(_lk)], ignore_index=True)
p1 = pd.read_csv(RES / "bigquery" / "50_prices.csv")
p2 = pd.read_csv(RES / "bigquery" / "51_l2_prices.csv")
OPB, OPBLOB, OPC = 5227e-6, 1_014_213e-6, 0.8365
PK = 32
EVM = {"sha256": (37_906, 363.2, 70.1), "keccak": (38_081, 165.7, 116.7)}
EXT = ["W+C", "W+C_F+C", "W+C_P+FP"]
CLASSES = ["ordinary", "high", "extreme"]


def px(df, chain, item, q="p50"):
    return float(df[(df.chain == chain) & (df["item"] == item)][q].iloc[0])


# ---------------------------------------------------------------- measured PORS+FP gas
import pfp_gas as PG
oc, vec = PG.M, PG.VEC
PF = PG.COEF
g0, g, c = EVM["sha256"]
rows = []
for n, grp in oc.groupby("set", sort=False):
    v = vec[n]
    ext = g0 + g * v["model_sv"] + c * v["d"] * v["l"]
    fit = PF[0] + PF[1] * v["model_sv"] + PF[2] * v["d"] * v["l"] + PF[3] * v["mmax"]
    rows.append(dict(set=n, h=v["h"], d=v["d"], a=v["a"], k=v["k"], w=v["w"], mmax=v["mmax"], source=grp.source.iloc[0],
                     signatures=len(grp), sha_calls=round(float(np.mean(v["verify_sha_calls"])), 1), model_sv=v["model_sv"],
                     exec_measured=round(grp.exec_gas.mean(), 1), exec_sd=round(grp.exec_gas.std(), 1),
                     exec_extrapolated=round(ext, 1), ratio=round(grp.exec_gas.mean() / ext, 4),
                     exec_fit=round(fit, 1), loo_max_error=round(PG.loo_errors()[n], 4)))
pfg = pd.DataFrame(rows)
pfg.to_csv(OUT / "pfp_gas.csv", index=False)
print(f"PORS+FP fit: exec = {PF[0]:.1f} + {PF[1]:.1f} * c_v + {PF[2]:.1f} * chains + {PF[3]:.1f} * mmax "
      f"(max error {PG.FIT_ERR:.2%}, leave-one-set-out {max(PG.loo_errors().values()):.2%}); "
      f"measured / extrapolated {pfg.ratio.min():.3f} to {pfg.ratio.max():.3f}")


def exec_gas(df, model="measured", h="sha256", scale=1.0):
    """Verification execution gas; `scale` multiplies the gas of the families that are still extrapolated."""
    a0, a1, a2 = EVM[h]
    ex = a0 + a1 * df.sv + a2 * df.chains
    still_ext = EXT
    if model == "measured" and h == "sha256":
        ex = ex.where(df.family != "W+C_P+FP", PG.exec_gas(df))
        still_ext = ["W+C", "W+C_F+C"]
    return ex.where(~df.family.isin(still_ext), ex * scale)


def evm_gas(df, floor, model="measured", h="sha256", scale=1.0):
    d = df["size"] + PK
    return np.maximum(16 * d + exec_gas(df, model, h, scale), floor * d)


def l2_fee(df, chain, q, model="measured", scale=1.0):
    d = df["size"] + PK
    base, blob = px(p1, "ethereum", "base_fee", q), px(p1, "ethereum", "blob_base_fee", q)
    l2 = px(p2, "optimism" if chain == "op" else "arbitrum", "gas_price", q)
    gas = evm_gas(df, 40, model, "sha256", scale)
    if chain == "op":
        return OPC * d * (OPB * 16 * base + OPBLOB * blob) + gas * l2
    return d * blob + gas * l2


# ---------------------------------------------------------------- frontier (lower convex hull)
def hull(df):
    pts = df.sort_values(["x", "dd"])
    pf, best = [], np.inf
    for _, r in pts.iterrows():           # Pareto front: x increasing, bytes decreasing
        if r.dd < best:
            pf.append(r)
            best = r.dd
    H = []
    for r in pf:
        while len(H) >= 2:
            (x1, y1), (x2, y2) = (H[-2].x, H[-2].dd), (H[-1].x, H[-1].dd)
            if (x2 - x1) * (r.dd - y1) - (y2 - y1) * (r.x - x1) <= 0:
                H.pop()
            else:
                break
        H.append(r)
    H = pd.DataFrame(H).reset_index(drop=True)
    s = [-(H.dd[i + 1] - H.dd[i]) / (H.x[i + 1] - H.x[i]) for i in range(len(H) - 1)]
    H["rho_to"] = [np.inf] + s
    H["rho_from"] = s + [0.0]
    return H


feas = cand[cand.sec_at_10x >= 100].copy()
feas["dd"] = feas["size"] + PK
rows = []
for model in ("extrapolated", "measured"):
    feas["x"] = exec_gas(feas, model)
    for cl in CLASSES:
        H = hull(feas[feas["class"] == cl])
        for _, r in H.iterrows():
            rows.append(dict(gas_model=model, cls=cl, family=r.family, h=r.h, d=r.d, a=r.a, k=r.k, w=r.w,
                             bytes=int(r.dd), verify_compressions=int(r.sv), exec_gas=round(r.x, 1),
                             rho_from=r.rho_from, rho_to=r.rho_to))
hl = pd.DataFrame(rows)
hl.to_csv(OUT / "hull.csv", index=False)
thr = hl[hl.family == "SPX"].set_index(["gas_model", "cls"]).rho_from
print("rho at which the SLH-DSA construction becomes optimal:", thr.round(4).to_dict())


def rho(q):
    base = px(p1, "ethereum", "base_fee", q)
    blob = px(p1, "ethereum", "blob_base_fee", q)
    op, arb = (px(p2, n, "gas_price", q) for n in ("optimism", "arbitrum"))
    return {"bitcoin": 0.0, "ethereum": 1 / 16, "polygon": 1 / 16,
            "op": op / (OPC * (OPB * 16 * base + OPBLOB * blob) + 16 * op),
            "arbitrum": arb / (blob + 16 * arb)}


pd.DataFrame({q: rho(q) for q in ("p10", "p50", "p90", "mean")}).to_csv(OUT / "chain_rho.csv")

# ---------------------------------------------------------------- robust selection


def label(r):
    return f"{r.family}({r.h},{r.d},{r.a},{r.k},{r.w})"


def scenarios(model):
    S = {
        "ethereum SHA-256, floors 40 and 64": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model)) for f in (40, 64)],
        "ethereum SHA-256, floors 40, 64 and 96": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model)) for f in (40, 64, 96)],
        "ethereum Keccak, floors 40 and 64": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model, "keccak")) for f in (40, 64)],
        "op, joint p10/p50/p90": [(q, lambda df, q=q: l2_fee(df, "op", q, model)) for q in ("p10", "p50", "p90")],
        "op, joint p10/p50/p90 and mean": [(q, lambda df, q=q: l2_fee(df, "op", q, model)) for q in ("p10", "p50", "p90", "mean")],
        "arbitrum, joint p10/p50/p90 and mean": [(q, lambda df, q=q: l2_fee(df, "arbitrum", q, model)) for q in ("p10", "p50", "p90", "mean")],
        "arbitrum, joint p10/p50/p90": [(q, lambda df, q=q: l2_fee(df, "arbitrum", q, model)) for q in ("p10", "p50", "p90")],
        "polygon, floors 0 and 40": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model)) for f in (0, 40)],
    }
    if model == "extrapolated":   # stress: extrapolated gas of the search families doubled
        S["op, joint p10/p50/p90, gas x1 and x2"] = [
            (f"{q} x{s}", lambda df, q=q, s=s: l2_fee(df, "op", q, model, s)) for q in ("p10", "p50", "p90") for s in (1, 2)]
    return S


rows = []
for model in ("extrapolated", "measured"):
    for name, S in scenarios(model).items():
        for cl in CLASSES:
            C = cand[(cand["class"] == cl) & (cand.sec_at_10x >= 100)]
            M = pd.DataFrame({n: f(C) for n, f in S}, index=C.index)
            reg = M / M.min() - 1
            mx = reg.max(axis=1)
            ref = S[0][0] if not name.startswith(("op", "arbitrum")) else [n for n, _ in S if n.startswith("p50")][0]
            ib, im = M[ref].idxmin(), mx.idxmin()
            rows.append(dict(gas_model=model, scenarios=name, cls=cl, n=len(S), reference=ref,
                             median_optimum=label(C.loc[ib]), max_regret_median_optimum=round(mx[ib], 4),
                             minimax=label(C.loc[im]), max_regret_minimax=round(mx[im], 4),
                             minimax_extra_cost_at_reference=round(M.loc[im, ref] / M[ref].min() - 1, 4),
                             worst_scenario=reg.loc[ib].idxmax()))
rg = pd.DataFrame(rows)
rg.to_csv(OUT / "regret.csv", index=False)
print(rg[rg.gas_model == "measured"][["scenarios", "cls", "median_optimum", "max_regret_median_optimum",
                                       "minimax", "max_regret_minimax"]].to_string(index=False))


# ---------------------------------------------------------------- rollups at mean prices (transaction-weighted)
rows = []
for ch in ("op", "arbitrum"):
    for cl in CLASSES:
        C = cand[(cand["class"] == cl) & (cand.sec_at_10x >= 100)]
        fm, fa = l2_fee(C, ch, "p50"), l2_fee(C, ch, "mean")
        im, ia = fm.idxmin(), fa.idxmin()
        rows.append(dict(chain=ch, cls=cl, rho_median=rho("p50")[ch], rho_mean=rho("mean")[ch],
                         median_optimum=label(C.loc[im]), mean_optimum=label(C.loc[ia]),
                         median_optimum_excess_at_mean=round(fa[im] / fa[ia] - 1, 4),
                         mean_optimum_excess_at_median=round(fm[ia] / fm[im] - 1, 4)))
mo = pd.DataFrame(rows)
mo.to_csv(OUT / "rollup_mean_prices.csv", index=False)
print(mo.to_string(index=False))


# ---------------------------------------------------------------- OP minimax: how far the extrapolated search families may be off
rows = []
for qs, name in ((("p10", "p50", "p90"), "p10/p50/p90"), (("p10", "p50", "p90", "mean"), "p10/p50/p90 and mean")):
    for cl in CLASSES:
        C = cand[(cand["class"] == cl) & (cand.sec_at_10x >= 100)]
        first = None
        for s in np.round(np.arange(1.00, 1.51, 0.01), 2):
            M = pd.DataFrame({q: l2_fee(C, "op", q, "measured", s) for q in qs}, index=C.index)
            mx = (M / M.min() - 1).max(axis=1)
            im = mx.idxmin()
            if s == 1.00:
                base = (label(C.loc[im]), round(mx[im], 4), C.loc[im, "family"])
            if C.loc[im, "family"] not in ("W+C", "W+C_F+C"):
                first = (s, label(C.loc[im]), round(mx[im], 4))
                break
        rows.append(dict(scenarios=name, cls=cl, minimax=base[0], max_regret=base[1],
                         search_family=base[2] in ("W+C", "W+C_F+C"),
                         flips_at_gas_scale=first[0] if first else None,
                         minimax_after=first[1] if first else None, max_regret_after=first[2] if first else None))
be = pd.DataFrame(rows)
be.to_csv(OUT / "op_minimax_gas_scale.csv", index=False)
print(be.to_string(index=False))


# ---------------------------------------------------------------- extra few-time trees (explore/check_extra_k.py)
_xk = RES / "checks" / "extra_k.csv.gz"
if _xk.exists():
    xk = pd.read_csv(_xk)
    big = pd.concat([cand, xk], ignore_index=True)
    rows = []
    for nm, df in (("base", cand), ("with 1 to 3 extra trees", big)):
        df = df[df.sec_at_10x >= 100].copy()
        df["dd"] = df["size"] + PK
        df["x"] = exec_gas(df, "measured")
        for cl in CLASSES:
            C = df[df["class"] == cl]
            H = hull(C)
            B = C[C.btc_ok]
            rows.append(dict(sets=nm, cls=cl, n=len(C), hull=" ".join(label(r) for _, r in H.iterrows()),
                             btc=label(B.loc[B["size"].idxmin()]), eth=label(C.loc[evm_gas(C, 40).idxmin()]),
                             op_median=label(C.loc[l2_fee(C, "op", "p50").idxmin()]),
                             op_mean=label(C.loc[l2_fee(C, "op", "mean").idxmin()])))
    ek = pd.DataFrame(rows)
    ek.to_csv(OUT / "extra_k_effect.csv", index=False)
    same = all((ek[ek.sets == "base"].drop(columns=["sets", "n"]).values ==
                ek[ek.sets != "base"].drop(columns=["sets", "n"]).values).ravel())
    print(f"{len(xk)} sets with 1 to 3 extra trees; frontier and optima unchanged: {same}")


# ---------------------------------------------------------------- size-optimal set of the same budget versus the fee-optimal set
rows = []
for cl in CLASSES:
    C = feas[feas["class"] == cl]
    s = C.loc[C["size"].idxmin()]
    fees = {"ethereum": evm_gas(C, 40), "op_median": l2_fee(C, "op", "p50"), "op_mean": l2_fee(C, "op", "mean"),
            "arbitrum": l2_fee(C, "arbitrum", "p50")}
    rows.append(dict(cls=cl, size_optimal=label(s), size=int(s["size"]),
                     **{f"{k}_ratio": round(float(v[s.name] / v.min()), 3) for k, v in fees.items()}))
pd.DataFrame(rows).to_csv(OUT / "size_vs_fee.csv", index=False)
print(pd.DataFrame(rows).to_string(index=False))
