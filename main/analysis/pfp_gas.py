"""Measured verification gas of the W+C_P+FP verifier (SHA-256 precompile) and its fit.

Measurements: gasbench/results/onchain_pfp.csv (receipt gas on a local anvil chain minus base and
calldata cost) and gasbench/results/pfp_evm_gas.csv (execution gas of the same verifier in the
EthereumJS EVM, tools/gas_pfp_evm.cjs; identical to the anvil figures for the sets measured both ways).

Fit: exec = c0 + c1 * c_v + c2 * chains + c3 * mmax, where c_v is the model's verification
compressions, chains = d * l the WOTS+C chains and mmax the Octopus node slots, which the verifier
copies and checks whether or not a signature uses them.
"""
import json
import math
import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
G = ROOT / "gasbench"


def measurements():
    a = pd.read_csv(G / "results" / "onchain_pfp.csv")[["set", "i", "exec_gas"]].assign(source="anvil")
    b = pd.read_csv(G / "results" / "pfp_evm_gas.csv")
    b = b[~b.set.isin(a.set)][["set", "i", "exec_gas"]].assign(source="ethereumjs")
    m = pd.concat([a, b], ignore_index=True)
    vec = {n: json.load(open(G / "vectors" / f"{n}.json")) for n in m.set.unique()}
    m["sv"] = [vec[s]["model_sv"] for s in m.set]
    m["chains"] = [vec[s]["d"] * vec[s]["l"] for s in m.set]
    m["mmax"] = [vec[s]["mmax"] for s in m.set]
    return m, vec


def _design(df):
    return np.c_[np.ones(len(df)), df["sv"], df["chains"], df["mmax"]]


M, VEC = measurements()
COEF = tuple(np.linalg.lstsq(_design(M), M.exec_gas, rcond=None)[0])
FIT_ERR = float(np.max(np.abs(_design(M) @ np.array(COEF) / M.exec_gas - 1)))


def loo_errors():
    """Largest relative error per set when that set is left out of the fit."""
    out = {}
    for s in M.set.unique():
        tr, te = M[M.set != s], M[M.set == s]
        c = np.linalg.lstsq(_design(tr), tr.exec_gas, rcond=None)[0]
        out[s] = float(np.max(np.abs(_design(te) @ c / te.exec_gas - 1)))
    return out


def mmax_of(df):
    """Octopus slots from the signature size of W+C_P+FP rows (columns size, h, d, k, w)."""
    l = np.ceil(128 / np.log2(df["w"].astype(float)))
    return (df["size"] - 16 - df["d"] * (4 + 16 * l + 16 * (df["h"] // df["d"]))) / 16 - df["k"]


MEASURED = {(v["h"], v["d"], v["a"], v["k"], v["w"]): float(M[M.set == n].exec_gas.mean()) for n, v in VEC.items()}


def exec_gas(df):
    """Execution gas for W+C_P+FP rows (needs size, h, d, a, k, w, sv, chains): the measured mean for
    the measured sets, the fit otherwise."""
    fit = COEF[0] + COEF[1] * df["sv"] + COEF[2] * df["chains"] + COEF[3] * mmax_of(df)
    key = list(zip(df["h"], df["d"], df["a"], df["k"], df["w"]))
    meas = pd.Series([MEASURED.get(tuple(int(x) for x in t), np.nan) for t in key], index=df.index)
    return meas.fillna(fit)
