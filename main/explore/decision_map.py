"""Search for the decision map: the admissible sets of budgets q = 2^12 ... 2^32 with no signing bound.

Runs the search of explore.py (smallest k for 128 bits at m q) and of check_larger_k.py (smallest k for
both conditions where the smallest misses 100 bits at 10 m q) for six budget classes with margin m = 2 and
a signing bound high enough to keep every set, and writes every set with its signing cost sg
(compressions), so that analysis/decision_map.py can apply any signing bound C_s afterwards.

Usage (from main/explore): SPHINCS_PARAMS=... python decision_map.py [--workers N]
Output: ../results/decision_map/candidates.csv
"""
import argparse
import csv
import math
import os
import time
from multiprocessing import Pool

import explore as X
import check_larger_k as LK

QS = (12, 16, 20, 24, 28, 32)
CS_MAX = 2 ** 31                      # compressions; about 100 s on a server core: keeps every set
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "decision_map")


def cfg():
    return {f"q{q}": {"q": q, "m": 2.0, "cs_max": CS_MAX} for q in QS}


def larger(args):
    return LK.task(args)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--hspan", type=int, default=12)
    a = ap.parse_args()
    c = cfg()
    X.set_classes(c)
    tasks = [(cls, fam, h, aa) for cls, cc in c.items() for fam in X.FAMILIES
             for h in range(max(4, cc["q"] - a.hspan), cc["q"] + a.hspan + 1)
             for aa in range(4, (20 if fam == "W+C_P+FP" else 24) + 1)]
    t0 = time.time()
    with Pool(a.workers, initializer=X.set_classes, initargs=(c,)) as pool:
        units = sorted({(cls, "pors" if fam == "W+C_P+FP" else "fors", h, aa) for cls, fam, h, aa in tasks})
        sec_map = dict(pool.map(X.few_time, units, chunksize=1))
        tk = sorted({(v[0] * 2 ** u[3], v[0]) for u, v in sec_map.items()
                     if u[1] == "pors" and v[0] is not None and v[0] * 2 ** u[3] <= 2 ** 20},
                    key=lambda x: -x[0] * x[1])
        tables = dict(pool.map(X.octopus_table, tk, chunksize=1))
    print(f"phase 1: {time.time() - t0:.0f} s", flush=True)
    with Pool(a.workers, initializer=X.init_worker, initargs=(c, tables, sec_map)) as pool:
        rows = [r for res in pool.map(X.task, tasks, chunksize=1) for r in res[1]]
        extra = [r for res in pool.map(larger, tasks, chunksize=1) for r in res]
    for r in extra:
        r["larger_k"] = True
    for r in rows:
        r["larger_k"] = False
    rows += extra
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "candidates.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)
    print(f"{len(rows):,} sets ({len(extra):,} with a larger k) in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
