"""Measured verification gas of the W+C / W+C_F+C verifier (SHA-256 precompile) and its fit.

Measurements: gasbench/results/forsc_evm_gas.csv (execution gas in the EthereumJS EVM, Prague,
tools/gas_forsc_evm.cjs; the same method gives the anvil figures for the PORS+FP sets measured both ways).

Fit: exec = c0 + c1 * c_v + c2 * chains, where c_v is the model's verification compressions and
chains = d * l the WOTS+C chains (one fit for both families, which share the hypertree code).
"""
import json
import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
G = ROOT / "gasbench"


def measurements():
    m = pd.read_csv(G / "results" / "forsc_evm_gas.csv")
    vec = {n: json.load(open(G / "vectors" / f"{n}.json")) for n in m.set.unique()}
    m["family"] = [vec[s]["family"] for s in m.set]
    m["sv"] = [vec[s]["model_sv"] for s in m.set]
    m["chains"] = [vec[s]["d"] * vec[s]["l"] for s in m.set]
    m["k"] = [vec[s]["k"] for s in m.set]
    return m, vec


KTERM = bool(__import__("os").environ.get("FG_KTERM"))   # fit_kterm.py: a term per few-time tree (sensitivity)


def _design(df):
    if KTERM:
        return np.c_[np.ones(len(df)), df["sv"], df["chains"], df["k"]]
    return np.c_[np.ones(len(df)), df["sv"], df["chains"]]


M, VEC = measurements()
# The fit is on the set means, each measured set weighing the same however many signatures it has
# (fit_bootstrap.py and Table S3 report the same fit).
SM = M.groupby("set")[["sv", "chains", "k"]].first().assign(exec_gas=M.groupby("set").exec_gas.mean())
COEF = tuple(float(c) for c in np.linalg.lstsq(_design(SM), SM.exec_gas, rcond=None)[0])
FIT_ERR = float(np.max(np.abs(_design(SM) @ np.array(COEF) / SM.exec_gas - 1)))


def loo_errors():
    """Relative error of each set's mean when that set is left out of the fit."""
    out = {}
    for s in SM.index:
        tr, te = SM[SM.index != s], SM[SM.index == s]
        c = np.linalg.lstsq(_design(tr), tr.exec_gas, rcond=None)[0]
        out[s] = float(np.abs(_design(te) @ c / te.exec_gas - 1).max())
    return out


def swn_default(w):
    """WOTS+C target digit sum used by the main search: the mode round(l (w - 1) / 2), l = ceil(128 / lg w)."""
    lg = int(w).bit_length() - 1
    l = -(-128 // lg)
    return int(round(l * (int(w) - 1) / 2))


def swn_of(df):
    s = df["w"].map(swn_default)
    if "swn" in df:
        s = df["swn"].where(df["swn"].notna(), s)
    return s.astype(int)


def forced_of(df):
    f = (df["family"] == "W+C_F+C").astype(int)
    if "forced" in df:
        f = df["forced"].where(df["forced"].notna(), f)
    return f.astype(int)


# key: family, h, d, a, k, w, WOTS+C target sum, forced FORS+C trees
MEASURED = {(v["family"], v["h"], v["d"], v["a"], v["k"], v["w"], v["swn"], v["forsc"]): float(M[M.set == n].exec_gas.mean())
            for n, v in VEC.items()}


def exec_gas(df):
    """Execution gas for W+C and W+C_F+C rows (needs family, h, d, a, k, w, sv, chains): the measured mean
    for the measured sets, the fit otherwise."""
    fit = COEF[0] + COEF[1] * df["sv"] + COEF[2] * df["chains"] + (COEF[3] * df["k"] if KTERM else 0)
    key = list(zip(df["family"], df["h"], df["d"], df["a"], df["k"], df["w"], swn_of(df), forced_of(df)))
    meas = pd.Series([MEASURED.get((t[0],) + tuple(int(x) for x in t[1:]), np.nan) for t in key], index=df.index)
    return meas.fillna(fit)
