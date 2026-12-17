"""Measured verification gas of the W+C_P+FP verifier (SHA-256 precompile) and its fit.

Measurements: gasbench/results/onchain_pfp.csv (receipt gas on a local anvil chain minus base and
calldata cost) and gasbench/results/pfp_evm_gas.csv (execution gas of the same verifier in the
EthereumJS EVM, tools/gas_pfp_evm.cjs; identical to the anvil figures for the sets measured both ways).

Fit: exec = c0 + c1 * c_v + c2 * chains + c3 * mmax + c4 * k, where c_v is the model's verification
compressions, chains = d * l the WOTS+C chains, mmax the Octopus node slots, which the verifier
reads and, where unused, zero-checks whether or not a signature uses them, and k the revealed indices, each of which is
sampled, checked against the earlier ones and inserted in sorted order.
"""
import json
import os
import math
import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
G = ROOT / "gasbench"


def measurements():
    if os.environ.get("PFP_IMPL") == "opt":
        # the leaner verifier of src/PorsFpVerifierShaOpt.sol (Sect. 8 and Online Resource 1, Table S20)
        m = pd.read_csv(G / "results" / "pfp_opt_evm_gas.csv")[["set", "i", "exec_gas"]].assign(source="ethereumjs-opt")
    else:
        a = pd.read_csv(G / "results" / "onchain_pfp.csv")[["set", "i", "exec_gas"]].assign(source="anvil")
        b = pd.read_csv(G / "results" / "pfp_evm_gas.csv")
        b = b[~b.set.isin(a.set)][["set", "i", "exec_gas"]].assign(source="ethereumjs")
        m = pd.concat([a, b], ignore_index=True)
    vec = {n: json.load(open(G / "vectors" / f"{n}.json")) for n in m.set.unique()}
    m["sv"] = [vec[s]["model_sv"] for s in m.set]
    m["chains"] = [vec[s]["d"] * vec[s]["l"] for s in m.set]
    m["mmax"] = [vec[s]["mmax"] for s in m.set]
    m["k"] = [vec[s]["k"] for s in m.set]
    return m, vec


def _design(df):
    return np.c_[np.ones(len(df)), df["sv"], df["chains"], df["mmax"], df["k"]]


M, VEC = measurements()
# The fit is on the set means, each measured set weighing the same however many signatures it has
# (fit_bootstrap.py and Table S3 report the same fit).
SM = M.groupby("set")[["sv", "chains", "mmax", "k"]].first().assign(exec_gas=M.groupby("set").exec_gas.mean())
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


def mmax_of(df):
    """Octopus slots from the signature size of W+C_P+FP rows (columns size, h, d, k, w)."""
    l = np.ceil(128 / np.log2(df["w"].astype(float)))
    return (df["size"] - 16 - df["d"] * (4 + 16 * l + 16 * (df["h"] // df["d"]))) / 16 - df["k"]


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


# key: h, d, a, k, w, WOTS+C target sum, Octopus bound
MEASURED = {(v["h"], v["d"], v["a"], v["k"], v["w"], v["swn"], v["mmax"]): float(M[M.set == n].exec_gas.mean())
            for n, v in VEC.items()}


def exec_gas(df):
    """Execution gas for W+C_P+FP rows (needs size, h, d, a, k, w, sv, chains): the measured mean for
    the measured sets, the fit otherwise."""
    fit = COEF[0] + COEF[1] * df["sv"] + COEF[2] * df["chains"] + COEF[3] * mmax_of(df) + COEF[4] * df["k"]
    key = list(zip(df["h"], df["d"], df["a"], df["k"], df["w"], swn_of(df), mmax_of(df).round().astype(int)))
    meas = pd.Series([MEASURED.get(tuple(int(x) for x in t), np.nan) for t in key], index=df.index)
    return meas.fillna(fit)
