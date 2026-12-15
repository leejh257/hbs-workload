"""Fit of the SLH-DSA-construction verifier's execution gas from its measurements.

Measurements: gasbench/results/spx_evm_gas.csv (execution gas in the EthereumJS EVM, Prague, one call per
signature from an EOA to a warm verifier; tools/gas_spx_evm.cjs). They equal the anvil receipt execution gas
in gasbench/results/onchain.csv to the gas, as for the other families.

Fit: exec = c0 + c1 * sv + c2 * chains, where sv is the model's verification compressions and chains the
WOTS chains of all layers (checksum chains included). This is the "SLH-DSA-calibrated model" of Sect. 4.4:
it has no term for anything that the SLH-DSA construction does not do.

Run: PYTHONPATH=analysis:explore python analysis/spx_fit.py  -> results/checks/spx_fit.csv
"""
import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "explore"))
import explore as X  # noqa: E402

G = ROOT / "gasbench"


def measurements():
    m = pd.read_csv(G / "results" / "spx_evm_gas.csv")
    rows = []
    for s, g in m.groupby("set"):
        v = json.load(open(G / "vectors" / f"{s}.json"))
        w = 1 << v["lgw"]
        met = X.M.spx_metrics(v["h"], v["d"], v["k"], v["a"], w)
        rows.append(dict(set=s, h=v["h"], d=v["d"], a=v["a"], k=v["k"], w=w, n=len(g),
                         exec_gas=float(g.exec_gas.mean()), sv=met["sv"],
                         chains=X.wots_chains("SPX", v["d"], w)))
    return pd.DataFrame(rows)


def _design(df):
    return np.c_[np.ones(len(df)), df["sv"], df["chains"]]


SETS = measurements()
COEF = tuple(float(c) for c in np.linalg.lstsq(_design(SETS), SETS.exec_gas, rcond=None)[0])
ERR = _design(SETS) @ np.array(COEF) / SETS.exec_gas - 1


def loo():
    out = {}
    for i, r in SETS.iterrows():
        tr = SETS.drop(i)
        c = np.linalg.lstsq(_design(tr), tr.exec_gas, rcond=None)[0]
        out[r.set] = float((_design(SETS.loc[[i]]) @ c)[0] / r.exec_gas - 1)
    return out


MEASURED = {(int(r.h), int(r.d), int(r.a), int(r.k), int(r.w)): r.exec_gas for r in SETS.itertuples()}

if __name__ == "__main__":
    L = loo()
    SETS["fit_err"] = ERR
    SETS["loo_err"] = SETS.set.map(L)
    out = ROOT / "results" / "checks" / "spx_fit.csv"
    SETS.to_csv(out, index=False)
    json.dump({"sha256": COEF}, open(out.with_suffix(".json"), "w"))   # read by explore/explore.py
    print("coef", [round(c, 1) for c in COEF])
    print(SETS[["set", "h", "d", "a", "k", "w", "exec_gas", "sv", "chains", "fit_err", "loo_err"]].round(4))
    print("max |fit err| %.4f, max |loo| %.4f" % (np.abs(ERR).max(), max(abs(x) for x in L.values())))
