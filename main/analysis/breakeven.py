"""Implementation-independent break-even of PORS+FP on Ethereum (reviewer request).

For each class and each Ethereum fee rule for one ERC-4337 operation (Glamsterdam: EIP-7976 floor of 64 gas per
byte, the reference; Prague: EIP-7623 floor of 40), with the gas of every other family as measured or fitted:
  gamma*    the factor on the verification gas of every PORS+FP set below which a PORS+FP set becomes the
            cheapest (1 means our verifier is exactly at break-even; above 1 PORS+FP already wins);
  theta*    the share of the measured bookkeeping excess of PORS+FP over FORS (analysis/phase_gas.py: index
            sampling and sorting, and the non-hash work per few-time hash above the FORS verifier's) that a verifier
            would have to remove for PORS+FP to become the cheapest; above 1: removing all of it is not enough;
  fl        the fee ratio with all of that excess removed (a PORS+FP verifier whose bookkeeping costs no more than
            our FORS verifier's);
  bound     the fee of the best PORS+FP set with hashing only (our fit without the per-index and per-slot terms)
            relative to the best other set: below 1 means a PORS+FP verifier that handles indices for free would win;
  leaner    the same for our leaner verifier (gasbench/results/pfp_opt_evm_gas.csv), via its mean gas ratio.
Output: results/sensitivity/breakeven.csv
"""
import numpy as np
import pandas as pd
import json
import selection as S

R = S.ROOT
feas = S.feas.copy()
x0 = S.exec_gas(feas, "measured")
pfp = feas.family == "W+C_P+FP"
c0, c_sv, c_ch, c_m, c_k = S.PG.COEF
mmax = S.PG.mmax_of(feas)
x_lb = (c0 + c_sv * feas.sv + c_ch * feas.chains)            # hashing and chains only, no index or slot handling
a = pd.read_csv(R / "gasbench/results/pfp_evm_gas.csv").groupby("set").exec_gas.mean()
b = pd.read_csv(R / "gasbench/results/pfp_opt_evm_gas.csv").groupby("set").exec_gas.mean()
LEAN = float((b / a).dropna().mean())
PC = json.load(open(R / "results" / "sensitivity" / "phase_constants.json"))
e0, e1, e2, e3 = PC["excess_coef"]
excess = (e0 + e1 * feas.k + e2 * feas.k * feas.a + e3 * mmax).clip(lower=0)

d = feas["size"] + S.PK
z = S.zero_bytes(feas)
D, Z = d + (S.AA_OP_B - S.PK), z + S.AA_OP_Z
RULES = {"glamsterdam": lambda: 64 * D, "prague": lambda: 40 * (D - Z) + 10 * Z}


def fee(x, rule):
    return np.maximum(16 * (D - Z) + 4 * Z + x + S.AA_OP_E, RULES[rule]())


def pfp_wins(x, rule, idx):
    f = fee(x, rule)[idx]
    p = pfp[idx]
    return f[p].min() < f[~p].min() * (1 - 1e-9), f[p].min() / f[~p].min()


rows = []
for rule in RULES:
    for cl in S.CLASSES:
        idx = feas["class"] == cl
        win0, r0 = pfp_wins(x0, rule, idx)
        lo, hi = 0.0, 3.0                                 # bisection on the PORS+FP gas factor
        for _ in range(50):
            g = (lo + hi) / 2
            if pfp_wins(x0.where(~pfp, x0 * g), rule, idx)[0]:
                lo = g
            else:
                hi = g
        lo2, hi2 = 0.0, 2.0                               # bisection on the share of the bookkeeping excess removed
        for _ in range(50):
            th = (lo2 + hi2) / 2
            if pfp_wins(x0.where(~pfp, x0 - th * excess), rule, idx)[0]:
                hi2 = th
            else:
                lo2 = th
        _, rfl = pfp_wins(x0.where(~pfp, x0 - excess), rule, idx)
        _, rlb = pfp_wins(x0.where(~pfp, x_lb), rule, idx)
        _, rle = pfp_wins(x0.where(~pfp, x0 * LEAN), rule, idx)
        rows.append(dict(rule=rule, cls=cl, pfp_wins_now=win0, best_pfp_over_best_other=round(r0, 4),
                         gamma_star=round(lo, 4), theta_star=round(hi2, 3), fors_like_ratio=round(rfl, 4),
                         hash_only_bound_ratio=round(rlb, 4), leaner_factor=round(LEAN, 4), leaner_ratio=round(rle, 4)))
out = pd.DataFrame(rows)
out.to_csv(R / "results" / "sensitivity" / "breakeven.csv", index=False)
print(out.to_string(index=False))
