"""One robustness table for the recommended sets (reviewer request, round 7).

The recommended set of each class is the minimax set over the calldata floors 64 (EIP-7976) and 40 (EIP-7623) at
the reference E (one ERC-4337 user operation, E = 25,000); it is a w = 8 WOTS+C hypertree with FORS+C, PORS+FP or
FORS+C below it. This script reports, for every class and scenario, the extra fee of that set over the optimum of
the scenario, the optimum's family, and the best set of the recommended set's family (w = 8 WOTS+C hypertree with
any few-time scheme), so that the reader sees which part of the recommendation is robust.

Scenarios:
  floor 40, 64, 96 (EIP-8311 draft) at the reference E;
  E from 25,000 to 400,000 for one operation, and the whole steady-state transaction, under floors 64 and 96
      (the floor stops binding for the recommended set at the E reported in column floor_binds);
  PORS+FP gas x gamma (0.90, 0.95) under floors 64 and 40;
  a KECCAK256 verifier (per-compression saving measured by analysis/keccak_measured.py) under floors 64 and 40.
Also the minimax set over all three floors (64, 40, 96).
Output: results/sensitivity/robustness.csv, robustness_minimax3.csv, recommended.csv (the recommended sets)
"""
import numpy as np
import pandas as pd
import selection as S

R = S.ROOT
feas = S.feas.copy()
base = S.exec_gas(feas, "measured").values
pfp = (feas.family == "W+C_P+FP").values
import json as _json   # gas saved per compression, measured on nine sets (keccak_measured.py)
D_KECCAK = _json.load(open(S.RES / "sensitivity" / "keccak_D.json"))["D"]
d = (feas["size"] + S.PK).values
z = S.zero_bytes(feas).values
feas = feas.reset_index(drop=True)


class _Lab:                       # positional labels, computed on demand
    def __getitem__(self, i):
        return S.label(feas.iloc[int(i)])


lab = _Lab()
fam = feas.family.values
w8 = (feas.w.values == 8) & np.isin(fam, ["W+C_F+C", "W+C_P+FP", "W+C"])   # w = 8 WOTS+C hypertree, any few-time
cls = feas["class"].values


def fee(E, floor, x=base, whole=False):
    b2, z2 = (S.AA_B - S.PK, S.AA_Z) if whole else (S.AA_OP_B - S.PK, S.AA_OP_Z)
    D, Z = d + b2, z + z2
    cd = 16 * (D - Z) + 4 * Z
    fl = 40 * (D - Z) + 10 * Z if floor == 40 else floor * D
    return np.maximum(cd + x + E, fl), cd + x + E >= fl


def argmin(v, mask):
    i = np.where(mask)[0]
    return i[np.argmin(v[i])]


rec, mm3 = {}, {}
for c in S.CLASSES:
    m = cls == c
    f64, f40, f96 = (fee(S.AA_OP_E, fl)[0] for fl in (64, 40, 96))
    r2 = np.maximum(f64 / f64[m].min(), f40 / f40[m].min())
    r3 = np.maximum(r2, f96 / f96[m].min())
    rec[c], mm3[c] = argmin(r2, m), argmin(r3, m)

scen = [(f"floor {fl}", dict(E=S.AA_OP_E, floor=fl)) for fl in (40, 64, 96)]
for fl in (64, 96, 40):
    for e in (35_000, 45_000, 65_000, 100_000, 150_000, 200_000, 300_000, 400_000):
        scen.append((f"E={e // 1000}k, floor {fl}", dict(E=e, floor=fl)))
    scen.append((f"whole transaction, floor {fl}", dict(E=S.AA_E, floor=fl, whole=True)))
for g in (0.95, 0.90):
    for fl in (64, 40):
        scen.append((f"PORS+FP gas x{g}, floor {fl}", dict(E=S.AA_OP_E, floor=fl, x=np.where(pfp, base * g, base))))
for fl in (64, 40):
    scen.append((f"KECCAK256, floor {fl}", dict(E=S.AA_OP_E, floor=fl, x=base - D_KECCAK * feas.sv.values)))

rows = []
for name, kw in scen:
    f, unfloored = fee(**kw)
    for c in S.CLASSES:
        m = cls == c
        o, b8, r = argmin(f, m), argmin(f, m & w8), rec[c]
        rows.append(dict(scenario=name, cls=c, rec_set=lab[r], rec_extra=round(f[r] / f[o] - 1, 4),
                         rec_floored=not unfloored[r], optimum=lab[o], optimum_family=fam[o],
                         best_w8=lab[b8], best_w8_family=fam[b8], best_w8_extra=round(f[b8] / f[o] - 1, 4),
                         minimax3_extra=round(f[mm3[c]] / f[o] - 1, 4)))
out = pd.DataFrame(rows)
(R / "results" / "sensitivity").mkdir(exist_ok=True)
out.to_csv(R / "results" / "sensitivity" / "robustness.csv", index=False)
pd.DataFrame([dict(cls=c, label=lab[rec[c]], family=fam[rec[c]], h=feas.h.values[rec[c]], d=feas.d.values[rec[c]],
                   a=feas.a.values[rec[c]], k=feas.k.values[rec[c]], w=feas.w.values[rec[c]], swn=feas.swn.values[rec[c]], bytes=d[rec[c]],
                   exec_gas=base[rec[c]]) for c in S.CLASSES]).to_csv(R / "results" / "sensitivity" / "recommended.csv",
                                                                       index=False)
m3 = pd.DataFrame([dict(cls=c, rec_set=lab[rec[c]], minimax3_set=lab[mm3[c]], minimax3_family=fam[mm3[c]])
                   for c in S.CLASSES])
m3.to_csv(R / "results" / "sensitivity" / "robustness_minimax3.csv", index=False)
pd.set_option("display.width", 300)
print(out.to_string(index=False))
print(m3.to_string(index=False))
