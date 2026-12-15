"""Every measured parameter set: signature size, signatures measured, mean and SD of execution gas, the
extrapolation from the SLH-DSA fit and measured / extrapolated (manuscript Table 4, ESM Table S1).

Usage : SPHINCS_PARAMS=... PYTHONPATH=main/analysis python main/analysis/measured_table.py
Output: results/selection/measured_all.csv
"""
import contextlib
import io
import json
import os
import pathlib
import sys

import pandas as pd

with contextlib.redirect_stdout(io.StringIO()):
    import selection as S
    import spx_fit as SF
sys.path.insert(0, os.path.join(os.environ["SPHINCS_PARAMS"], "tests"))
import model as M  # noqa: E402

G = pathlib.Path(__file__).resolve().parents[1] / "gasbench"
g0, g1, g2 = S.EVM["sha256"]
rows = []
sp = pd.read_csv(G / "results" / "spx_evm_gas.csv")
for r in SF.SETS.itertuples():
    x = sp[sp.set == r.set].exec_gas
    m = M.spx_metrics(r.h, r.d, r.k, r.a, r.w)
    ext = g0 + g1 * r.sv + g2 * r.chains
    rows.append(dict(set=r.set, family="SLH-DSA construction", h=r.h, d=r.d, a=r.a, k=r.k, w=r.w, layers="",
                     size=m["size"], n=len(x), mean=x.mean(), sd=x.std(), ext=ext, ratio=x.mean() / ext, calibration=True))
for name, fam, grp, vec in ([(n, "WOTS+C, PORS+FP", g, S.PG.VEC[n]) for n, g in S.PG.M.groupby("set", sort=False)]
                            + [(n, {"W+C": "WOTS+C, FORS", "W+C_F+C": "WOTS+C, FORS+C"}[S.FG.VEC[n]["family"]], g, S.FG.VEC[n])
                               for n, g in S.FG.M.groupby("set", sort=False)]):
    ext = g0 + g1 * vec["model_sv"] + g2 * vec["d"] * vec["l"]
    rows.append(dict(set=name, family=fam, h=vec["h"], d=vec["d"], a=vec["a"], k=vec["k"], w=vec["w"], layers="",
                     size=vec["siglen"], n=len(grp), mean=grp.exec_gas.mean(), sd=grp.exec_gas.std(), ext=ext,
                     ratio=grp.exec_gas.mean() / ext, calibration=False))
mx = pd.read_csv(G / "results" / "mixed_evm_gas.csv")
for n, grp in mx.groupby("set", sort=False):
    v = json.load(open(G / "vectors" / f"{n}.json"))
    if len({tuple(x) for x in v["layers"]}) == 1:
        continue                                  # uniform control, same set as a PORS+FP row
    lay = "+".join(("C" if kd == "WOTS+C" else "P") + str(w) for kd, w in v["layers"])
    rows.append(dict(set=n, family="PORS+FP per-layer", h=v["h"], d=v["d"], a=v["a"], k=v["k"], w=0, layers=lay,
                     size=v["siglen"], n=len(grp), mean=grp.exec_gas.mean(), sd=grp.exec_gas.std(), ext=None,
                     ratio=None, calibration=False))
t = pd.DataFrame(rows).drop_duplicates(["set"])
t["published"] = t.set.str.startswith("pub_")
t.to_csv(S.OUT / "measured_all.csv", index=False)
print(len(t), "sets,", int(t.n.sum()), "signatures; measured/extrapolated", round(t.ratio.min(), 3), "to", round(t.ratio.max(), 3))
print(t.to_string(index=False))
