"""Completeness check of the search: sets with more few-time trees than the minimum.

explore.py takes, for each (class, few-time layer, h, a), the smallest k that reaches 128 bits
at the effective budget mq, and drops the set later if it has less than 100 bits at 10 mq.
For a given (h, d, a, w) a larger k only adds bytes, verification and signing work, so it can
matter only where the minimal k misses the 10 mq condition. This script finds, for those
(class, layer, h, a), the smallest k that meets both conditions, evaluates every (d, w) under
the same signing bounds, and writes the extra feasible sets to results/checks/larger_k.csv.
selection.py then reports whether any of them changes the frontier or a recommendation.

Usage (from main/explore): SPHINCS_PARAMS=... python check_larger_k.py [--workers N]
"""
import argparse
import csv
import math
import os
from multiprocessing import Pool

import explore as X

E, M = X.E, X.M
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "checks", "larger_k.csv")


def k_both(cls, layer, h, a):
    c = X.CLASSES[cls]
    qlog = c["q"] + math.log2(c["m"])
    fam = "W+C_P+FP" if layer == "pors" else "SPX"
    k0 = E.mink(layer, h, a, qlog)
    if k0 is None:
        return None
    if X.sec(fam, h, a, k0, qlog + math.log2(10)) >= 100:
        return None                      # already handled by explore.py
    for k in range(k0 + 1, 60):
        if layer == "pors" and k * 2 ** a > 2 ** 20:
            return None
        if X.sec(fam, h, a, k, qlog + math.log2(10)) >= 100:
            return (k, round(X.sec(fam, h, a, k, qlog), 2), round(X.sec(fam, h, a, k, qlog + math.log2(10)), 2),
                    round(X.sec(fam, h, a, k, qlog + math.log2(100)), 2))
    return None


def task(args):
    cls, fam, h, a = args
    layer = "pors" if fam == "W+C_P+FP" else "fors"
    r = k_both(cls, layer, h, a)
    if r is None:
        return []
    k, s_b, s_10, s_100 = r
    X.SEC[(cls, layer, h, a)] = (k, s_b, s_10, s_100)
    return X.task((cls, fam, h, a))[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--hspan", type=int, default=12)
    a = ap.parse_args()
    tasks = [(cls, fam, h, aa) for cls, c in X.CLASSES.items() for fam in X.FAMILIES
             for h in range(max(4, c["q"] - a.hspan), c["q"] + a.hspan + 1)
             for aa in range(4, (20 if fam == "W+C_P+FP" else 24) + 1)]
    with Pool(a.workers) as p:
        rows = [row for out in p.imap_unordered(task, tasks, chunksize=4) for row in out]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    keys = list(rows[0].keys()) if rows else ["class", "family", "h", "d", "a", "k", "w"]
    with open(OUT, "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=keys)
        wr.writeheader()
        wr.writerows(rows)
    print(f"{len(rows)} additional feasible sets with a larger k -> {os.path.relpath(OUT)}")


if __name__ == "__main__":
    main()
