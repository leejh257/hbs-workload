"""Measured attribution of verification gas to phases (gasbench/tools/phase_gas.cjs, EVM step trace; no regression).

Input : gasbench/results/phase_gas_pfp.csv, phase_gas_fc.csv (all measured WOTS+C/PORS+FP and WOTS+C/FORS(+C) sets)
        and phase_gas_opt.csv (leaner PORS+FP verifier).
Output: results/sensitivity/phase_gas_sets.csv   per set: mean gas of each phase, split into SHA-256 calls and other
                                                 instructions
        results/sensitivity/phase_constants.json  the measured unit costs quoted in the paper, and the coefficients of
                                                 the bookkeeping excess of PORS+FP over FORS used by analysis/breakeven.py
Bookkeeping excess of a PORS+FP set: its non-hash gas in the H_msg phase (index sampling and sorted insertion) above
the FORS verifier's mean, plus its non-hash gas per few-time hash above the FORS verifier's, times its few-time
hashes. It is what a PORS+FP verifier would save if its bookkeeping cost no more than our FORS verifier's; it is
modelled for unmeasured sets as b0 + b1 k + b2 k a + b3 mmax (least squares over the measured sets).
"""
import json
import pathlib

import numpy as np
import pandas as pd

R = pathlib.Path(__file__).resolve().parents[1]
G = R / "gasbench" / "results"


def per_set(f):
    d = pd.read_csv(G / f)
    w = d.pivot_table(index=["name", "family", "impl", "sig", "k", "a", "mmax", "lgw", "total"], columns="phase",
                      values=["calls", "call_gas", "other_gas"]).reset_index()
    w.columns = ["_".join(c for c in col if c) for col in w.columns]
    return w.groupby(["name", "family", "impl", "k", "a", "mmax", "lgw"]).mean(numeric_only=True).reset_index()


pf, fc, op = per_set("phase_gas_pfp.csv"), per_set("phase_gas_fc.csv"), per_set("phase_gas_opt.csv")
sets = pd.concat([pf, fc, op], ignore_index=True)
sets.drop(columns=["sig"]).round(1).to_csv(R / "results" / "sensitivity" / "phase_gas_sets.csv", index=False)

allc = sets.filter(like="call_gas_").sum(axis=1) / sets.filter(like="calls_").sum(axis=1)
fors_hmsg = fc.other_gas_hmsg.mean()
fors_ft = (fc.other_gas_ft / fc.calls_ft).mean()
pfp_ft = (pf.other_gas_ft / pf.calls_ft).mean()
opt_ft = (op.other_gas_ft / op.calls_ft).mean()
pf["excess"] = (pf.other_gas_ft - fors_ft * pf.calls_ft) + (pf.other_gas_hmsg - fors_hmsg)
X = np.c_[np.ones(len(pf)), pf.k, pf.k * pf.a, pf.mmax]
b, *_ = np.linalg.lstsq(X, pf.excess, rcond=None)
err = np.abs(X @ b - pf.excess) / pf.total
C = dict(
    sha_call_gas=round(float(allc.mean()), 1),
    fors_hmsg_other=round(float(fors_hmsg), 0),
    fors_ft_other_per_hash=round(float(fors_ft), 0),
    pfp_ft_other_per_hash=round(float(pfp_ft), 0),
    opt_ft_other_per_hash=round(float(opt_ft), 0),
    pfp_hmsg_other_per_index=round(float((pf.other_gas_hmsg / pf.k).median()), 0),
    opt_hmsg_other_per_index=round(float((op.other_gas_hmsg / op.k).median()), 0),
    ht_other_per_hash_min=round(float((sets.other_gas_ht / sets.calls_ht).min()), 0),
    ht_other_per_hash_max=round(float((sets.other_gas_ht / sets.calls_ht).max()), 0),
    pfp_excess_share_min=round(float((pf.excess / pf.total).min()), 3),
    pfp_excess_share_max=round(float((pf.excess / pf.total).max()), 3),
    pfp_excess_share_median=round(float((pf.excess / pf.total).median()), 3),
    excess_coef=[round(float(v), 2) for v in b],
    excess_fit_max_err_of_total=round(float(err.max()), 4),
    n_pfp=int(len(pf)), n_fc=int(len(fc)), n_opt=int(len(op)),
)
json.dump(C, open(R / "results" / "sensitivity" / "phase_constants.json", "w"), indent=1)
print(json.dumps(C, indent=1))
