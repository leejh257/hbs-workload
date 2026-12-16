"""Fees of published parameter sets under the same measured gas models and fee rules.

Compares, per budget class, the selected set with: SLH-DSA-SHA2-128s (FIPS 205, 2^64), SLH-DSA-SHA2-128-24
(SP 800-230 ipd, 2^24), the Kudinov-Nick sets for 2^20 signatures (their Table 2), the SPHINCS- C13 and C12
sets (ethresear.ch, Keccak in the original; priced here with the SHA-256 verifiers), the size-optimal set
of the class and the cheapest FIPS 205-structured set (SLH-DSA construction, any w) of the class.
For each: bytes, model verification and signing compressions, security at q and 10 q under the class margin,
whether it meets the class signing bound, and the fee relative to the selected set on Ethereum (floor 40),
OP Mainnet (median) and a bytes-only chain.

Usage : SPHINCS_PARAMS=... PYTHONPATH=main/analysis python main/analysis/baselines.py   (from the repository root)
Output: results/selection/baselines.csv
"""
import contextlib
import io
import math
import os
import sys

import pandas as pd

with contextlib.redirect_stdout(io.StringIO()):
    import selection as S
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "explore"))
import paths  # noqa: E402,F401
import engine as E  # noqa: E402
import explore as X  # noqa: E402

M = E.M
PUB = [  # name, family, h, d, a, k, w, budget (log2)
    ("SLH-DSA-SHA2-128s", "SPX", 63, 7, 12, 14, 16, 64),
    ("SLH-DSA-SHA2-128-24 (SP 800-230)", "SPX", 22, 1, 24, 6, 4, 24),
    ("Kudinov-Nick W+C (2^20)", "W+C", 24, 2, 16, 8, 16, 20),
    ("Kudinov-Nick W+C F+C (2^20)", "W+C_F+C", 24, 2, 16, 8, 16, 20),
    ("Kudinov-Nick W+C P+FP (2^20)", "W+C_P+FP", 24, 2, 16, 8, 16, 20),
    ("Kudinov-Nick W+C F+C w=256 (2^20)", "W+C_F+C", 20, 2, 15, 10, 256, 20),
    ("SPHINCS- C13", "W+C_F+C", 24, 2, 16, 8, 8, 20),
    ("SPHINCS- C12", "SPX", 20, 5, 7, 20, 8, 20),
]
CS = {"ordinary": 97_354, "high": 1_052_631, "extreme": 1_052_631}
Q = {"ordinary": 16, "high": 20, "extreme": 24}


def row(name, fam, h, d, a, k, w):
    m = (M.spx_metrics(h, d, k, a, w) if fam == "SPX" else M.scheme_metrics(fam, h, d, k, a, w, X.swn(w)))
    return dict(name=name, family=fam, h=h, d=d, a=a, k=k, w=w, size=m["size"], sv=m["sv"], sg=m["sg"],
                chains=X.wots_chains(fam, d, w), variant="main search")


def from_cand(name, r):
    keep = ["family", "h", "d", "a", "k", "w", "size", "sv", "sg", "chains", "variant", "swn", "forced", "mmax"]
    return dict(name=name, **{c: r[c] for c in keep if c in r.index})


REC = pd.read_csv(S.ROOT / "results" / "sensitivity" / "recommended.csv").set_index("cls")   # analysis/robustness.py
rows = []
for cl in S.CLASSES:
    C = S.cand[(S.cand["class"] == cl) & (S.cand.sec_at_10x >= 100)]
    fe, fo = S.eth_ref(C), S.l2_fee(C, "op", "p50")
    sel, selop = C.loc[S.best(fe, C)], C.loc[S.best(fo, C)]
    so = C.sort_values(["size", "sv"]).iloc[0]
    fips = C[C.family == "SPX"]
    fips = fips.loc[S.best(S.eth_ref(fips), fips)]
    k_ = REC.loc[cl]
    rec = C[(C.family == k_.family) & (C.h == k_.h) & (C.d == k_.d) & (C.a == k_.a) & (C.k == k_.k) & (C.w == k_.w)
            & (C.swn == k_.swn)]
    assert len(rec) == 1 and S.label(rec.iloc[0]) == k_.label, (cl, len(rec))
    rec = rec.iloc[0]
    df = pd.DataFrame([from_cand("recommended for Ethereum", rec), from_cand("selected for Ethereum", sel), from_cand("selected for OP Mainnet (median)", selop),
                       from_cand("smallest admissible set", so), from_cand("cheapest SLH-DSA construction", fips)]
                      + [row(n, f, h, d, a, k, w) for n, f, h, d, a, k, w, _ in PUB])
    df["label"] = [S.label(r) for _, r in df.iterrows()]
    qlog = Q[cl] + 1                                       # margin m = 2
    df["sec_at_mq"] = [round((E.sec_pors if r.family == "W+C_P+FP" else E.sec_fors)(r.h, r.a, r.k, qlog), 1) for r in df.itertuples()]
    df["sec_at_10mq"] = [round((E.sec_pors if r.family == "W+C_P+FP" else E.sec_fors)(r.h, r.a, r.k, qlog + math.log2(10)), 1)
                         for r in df.itertuples()]
    df["meets_signing_bound"] = df.sg <= CS[cl]
    df["admissible"] = (df.sec_at_mq >= 128) & (df.sec_at_10mq >= 100) & df.meets_signing_bound
    df["measured"] = S.is_measured(df).values
    eth, op = S.eth_ref(df), S.l2_fee(df, "op", "p50")
    df["eth_vs_selected"] = (eth / eth.iloc[0]).round(3)           # relative to the recommended Ethereum set
    df["op_p50_vs_selected"] = (op / op.iloc[2]).round(3)          # relative to the OP Mainnet (median) choice
    df["bytes_vs_selected"] = ((df["size"]) / df["size"].iloc[0]).round(3)
    df.insert(0, "cls", cl)
    rows.append(df)
out = pd.concat(rows, ignore_index=True)
out.to_csv(S.OUT / "baselines.csv", index=False)
print(out[["cls", "name", "label", "size", "sg", "sec_at_mq", "sec_at_10mq", "admissible", "measured",
           "eth_vs_selected", "op_p50_vs_selected"]].to_string(index=False))
