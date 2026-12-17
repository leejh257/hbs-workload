"""Signing work of the release check (hypothesis H5; round-8 review) and its effect on the recommendation.

The release check of tools/keymgmt.py proves that every WOTS+C counter is the least one with digit sum S. Upper-layer
nodes are reused across many signatures, so their counters can be cached in protected storage after one checked
search; the layer-0 node (the few-time root) changes with every signature, so its counter is searched twice. The
check thus adds one counter search, w^l / nu(S) compressions on average, to the signing work of every WOTS+C set.
This script adds that cost, drops the sets that then exceed their class's signing bound, and recomputes the
recommended (minimax over the floors 64 and 40, one ERC-4337 user operation) sets as analysis/robustness.py does.
The pipeline's selection counts the check (analysis/selection.py, RELEASE_CHECK); this script shows what it changes.
Output: results/sensitivity/release_check.csv
"""
import os

os.environ["RELEASE_CHECK"] = "0"          # start from the search without the check and add it here
os.environ.setdefault("SELECTION_DIR", "selection_nocheck")   # keep results/selection/ (with the check) untouched
import numpy as np
import pandas as pd
import selection as S

R = S.ROOT
feas = S.feas.reset_index(drop=True)
CS = {"ordinary": 97_354, "high": 1_052_631, "extreme": 1_052_631}      # explore/explore.py
base = S.exec_gas(feas, "measured").values
d = (feas["size"] + S.PK).values
z = S.zero_bytes(feas).values
cls = feas["class"].values
fam = feas.family.values


def nu(l, w, s):
    f = np.zeros(s + 1, dtype=object)
    f[0] = 1
    for _ in range(l):
        g = np.zeros(s + 1, dtype=object)
        for x in range(w):
            g[x:] += f[:s + 1 - x]
        f = g
    return int(f[s])


_cache = {}


def search(w, swn):
    l = int(np.ceil(128 / np.log2(w)))
    if (w, swn) not in _cache:
        _cache[(w, swn)] = w ** l / nu(l, w, swn)
    return _cache[(w, swn)]


wots_c = np.isin(fam, ["W+C", "W+C_F+C", "W+C_P+FP"])
import forsc_gas as FG
_swn = [int(s) if pd.notna(s) else FG.swn_default(int(w)) for w, s in zip(feas.w.values, feas.swn.values)]
extra = np.array([search(int(w), s) if c else 0.0 for w, s, c in zip(feas.w.values, _swn, wots_c)])
ok = (feas.sg.values + extra) <= np.array([CS[c] for c in cls])


def fee(floor):
    D, Z = d + S.AA_OP_B - S.PK, z + S.AA_OP_Z
    cd = 16 * (D - Z) + 4 * Z
    fl = 40 * (D - Z) + 10 * Z if floor == 40 else floor * D
    return np.maximum(cd + base + S.AA_OP_E, fl)


f64, f40 = fee(64), fee(40)
rows = []
for c in S.CLASSES:
    m = cls == c
    r2 = np.maximum(f64 / f64[m].min(), f40 / f40[m].min())
    i_old = np.where(m)[0][np.argmin(r2[m])]         # the minimax set without the check
    mm = m & ok
    i_new = np.where(mm)[0][np.argmin(r2[mm])]
    rows.append(dict(cls=c, rec_set=S.label(feas.iloc[i_old]), rec_sign_work=int(feas.sg.values[i_old]),
                     check_work=int(round(extra[i_old])), check_share=round(extra[i_old] / feas.sg.values[i_old], 4),
                     bound=CS[c], rec_within_bound_with_check=bool(ok[i_old]),
                     new_rec_set=S.label(feas.iloc[i_new]), new_rec_regret=round(r2[i_new] - 1, 4),
                     old_rec_regret=round(r2[i_old] - 1, 4),
                     new_vs_old_fee_floor64=round(f64[i_new] / f64[i_old] - 1, 4),
                     new_vs_old_fee_floor40=round(f40[i_new] / f40[i_old] - 1, 4),
                     admissible_before=int(m.sum()), admissible_after=int(mm.sum())))
out = pd.DataFrame(rows)
out.to_csv(R / "results" / "sensitivity" / "release_check.csv", index=False)
pd.set_option("display.width", 250)
print(out.T.to_string())
