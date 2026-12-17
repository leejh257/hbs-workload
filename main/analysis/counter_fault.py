"""Cost of a forgery after one WOTS+C counter fault (hypothesis H5, ESM Sect. S3; round-7 review).

If a signer releases two different counters for one node, the forger holds chain values at two digit vectors a and b,
both with digit sum S. It can complete the chains for any digit vector v >= min(a, b) componentwise, so one digest
query (a new message or randomizer reaching that node, or a new counter) succeeds when the digest's first l base-w
digits sum to S and dominate min(a, b). For each (w, S): the probability of that event, log2, for 200 random pairs
(a, b) drawn uniformly from the vectors with sum S (median, 10th and 90th percentile over 200 pairs), against about 2^-128 for an
instance with one counter. Output: results/sensitivity/counter_fault.csv
"""
import math
import pathlib
import random

import numpy as np
import pandas as pd

R = pathlib.Path(__file__).resolve().parents[1]


def count_table(l, w, S):
    """N[i][s]: number of vectors of digits i..l-1 in [0, w-1] with sum s"""
    N = [[0] * (S + 1) for _ in range(l + 1)]
    N[l][0] = 1
    for i in range(l - 1, -1, -1):
        for s in range(S + 1):
            N[i][s] = sum(N[i + 1][s - x] for x in range(0, min(w - 1, s) + 1))
    return N


def sample(l, w, S, N, rng):
    v, s = [], S
    for i in range(l):
        r = rng.randrange(N[i][s])
        for x in range(0, min(w - 1, s) + 1):
            c = N[i + 1][s - x]
            if r < c:
                v.append(x)
                s -= x
                break
            r -= c
    return v


def count_dominating(lo, w, S):
    """number of vectors v with v_i in [lo_i, w-1] and sum S"""
    f = {0: 1}
    for m in lo:
        g = {}
        for s, c in f.items():
            for x in range(m, w):
                if s + x <= S:
                    g[s + x] = g.get(s + x, 0) + c
        f = g
    return f.get(S, 0)


rows = []
rng = random.Random(20261216)
for w, S in ((4, 123), (4, 132), (4, 129), (8, 180), (8, 195), (8, 205), (8, 210), (16, 294), (16, 330), (32, 563)):
    l = math.ceil(128 / math.log2(w))
    N = count_table(l, w, S)
    lp = []
    for _ in range(200):
        a, b = sample(l, w, S, N, rng), sample(l, w, S, N, rng)
        lo = [min(x, y) for x, y in zip(a, b)]
        lp.append(math.log2(count_dominating(lo, w, S)) - l * math.log2(w))
    p_sum = math.log2(N[0][S]) - l * math.log2(w)
    rows.append(dict(w=w, l=l, S=S, log2_p_sum=round(p_sum, 1), log2_p_median=round(float(np.median(lp)), 1),
                     log2_p_p10=round(float(np.percentile(lp, 10)), 1), log2_p_p90=round(float(np.percentile(lp, 90)), 1)))
out = pd.DataFrame(rows)
(R / "results" / "sensitivity").mkdir(exist_ok=True)
out.to_csv(R / "results" / "sensitivity" / "counter_fault.csv", index=False)
print(out.to_string(index=False))
