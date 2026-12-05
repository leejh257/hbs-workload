"""Empirical check that extra few-time trees do not help: for every (class, family, h, a), evaluate the
admissible sets with 1 to 3 more trees than the smallest k that meets both security conditions.
Writes results/checks/extra_k.csv.gz; analysis/selection.py reports whether any of them enters the
frontier or changes an optimum (results/selection/extra_k_effect.csv).
Usage (from main/explore): SPHINCS_PARAMS=... python check_extra_k.py
"""
import math, os, sys
sys.path.insert(0, os.getcwd())
from multiprocessing import Pool
import explore as X
E = X.E
def task(args):
    cls, fam, h, a = args
    layer = "pors" if fam == "W+C_P+FP" else "fors"
    c = X.CLASSES[cls]; qlog = c["q"] + math.log2(c["m"]); f = "W+C_P+FP" if layer=="pors" else "SPX"
    k0 = E.mink(layer, h, a, qlog)
    if k0 is None: return []
    kb = None
    for k in range(k0, 60):
        if layer=="pors" and k*2**a > 2**20: return []
        if X.sec(f,h,a,k,qlog+math.log2(10)) >= 100: kb = k; break
    if kb is None: return []
    out = []
    for k in range(kb+1, kb+4):
        if layer=="pors" and k*2**a > 2**20: break
        X.SEC[(cls,layer,h,a)] = (k, round(X.sec(f,h,a,k,qlog),2), round(X.sec(f,h,a,k,qlog+math.log2(10)),2), round(X.sec(f,h,a,k,qlog+math.log2(100)),2))
        out += X.task((cls,fam,h,a))[1]
    return out
if __name__ == "__main__":
    tasks = [(cls, fam, h, aa) for cls, c in X.CLASSES.items() for fam in X.FAMILIES
             for h in range(max(4, c["q"]-12), c["q"]+13) for aa in range(4, (20 if fam=="W+C_P+FP" else 24)+1)]
    with Pool(2) as p: rows = [r for o in p.imap_unordered(task, tasks, chunksize=4) for r in o]
    import csv
    import gzip
    with gzip.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "checks", "extra_k.csv.gz"), "wt", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(len(rows))
