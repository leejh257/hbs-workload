"""Uncapped security of every named set, and the combined bound (reviewer request).

explore/engine.py caps the few-time security at 128 bits because the search only needs to know whether a set
reaches 128. Here the few-time term is computed without the cap, at the effective budget mq and at 10 mq, with the
bound the search uses (FORS with k trees, also for FORS+C) and, for FORS+C, with its exact bound p(r)^(k-1) 2^-a.
The combined bound adds the other terms of the SPHINCS+ proof as in Sect. 3.1: the tweakable-hash and hypertree term
and the WOTS+C term, each at the 2^-128 level set by n = 16 (as for the FIPS 205 category-1 sets), so
    lambda_comb = -log2(2^-lambda_ft + 2 * 2^-128).
Input: results/sensitivity/security_curves.csv (the named sets). Output: results/sensitivity/security_uncapped.csv
"""
import math
import pathlib
import re
import sys

import pandas as pd

R = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "explore"))
import engine as E  # noqa: E402

LOGQ = {"ordinary": 16, "high": 20, "extreme": 24}
M = 2


def ft_bits(fam, h, a, k, qlog2, exact_forsc=False):
    if fam == "W+C_P+FP":
        t = k * 2 ** a

        def pf(r):
            m = min(r * k, t)
            if m < k:
                return 0.0
            return math.exp(math.lgamma(m + 1) - math.lgamma(m - k + 1) - math.lgamma(t + 1) + math.lgamma(t - k + 1))
    else:
        t = 2.0 ** a
        kk = k - 1 if exact_forsc else k

        def pf(r):
            v = (-math.expm1(r * math.log1p(-1 / t))) ** kk
            return v * (2.0 ** -a if exact_forsc else 1.0)
    p = E._sum(h, qlog2, pf)
    return -math.log2(p) if p > 0 else float("inf")


def comb(b):
    return -math.log2(2.0 ** -b + 2 * 2.0 ** -128)


rows = []
cur = pd.read_csv(R / "results" / "sensitivity" / "security_curves.csv")
for r in cur.itertuples():
    fam, rest = r.set.split("(", 1)
    h, d, a, k, w = map(int, rest.split(";")[0].rstrip(")").split(","))
    q = LOGQ[r.cls] + math.log2(M)
    row = dict(cls=r.cls, set=r.set, roles=r.roles)
    for tag, qq in (("mq", q), ("10mq", q + math.log2(10))):
        b = ft_bits(fam, h, a, k, qq)
        row[f"ft_{tag}"] = round(b, 1)
        row[f"comb_{tag}"] = round(comb(b), 1)
        if fam == "W+C_F+C":
            row[f"ft_exact_{tag}"] = round(ft_bits(fam, h, a, k, qq, exact_forsc=True), 1)
    rows.append(row)
out = pd.DataFrame(rows)
out.to_csv(R / "results" / "sensitivity" / "security_uncapped.csv", index=False)
print(out.to_string(index=False))
print("lowest combined bound at mq:", out.comb_mq.min(), " lowest few-time term at mq:", out.ft_mq.min())
