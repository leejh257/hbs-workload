"""Search of the three parameters that the main search fixes: the WOTS+C target sum S, the number of FORS+C
trees forced to zero, and the PORS+FP Octopus bound m_max.

For every admissible W+C, W+C_F+C and W+C_P+FP set of the main search (128 bits at mq, 100 bits at 10 mq),
the variants are
  S      : the mode S0 = round(l (w - 1) / 2) (or the tool's value) moved by j * step, j = -3..12, step about a
           third of the digit-sum standard deviation; a larger S shortens verification and lengthens grinding;
  forced : 2 and 3 FORS+C trees forced to zero (the signer grinds 2^(a f) H_msg calls; the forced trees are
           neither signed nor hashed by the verifier; the few-time security is that of the k-tree FORS bound,
           as for one forced tree in the main search);
  m_max  : m_max0 - 24 .. m_max0 + 8 (a smaller bound means more grinding and a shorter signature).
Each variant must meet the class's signing bound. Variants are priced with the family fits (none is measured).
The frontier, rho_P and the choices are then recomputed with the variants added.

Usage : PYTHONPATH=analysis:explore python explore/neighbourhood.py
Output: results/checks/neighbourhood_sets.csv.gz (all admissible variants), results/checks/neighbourhood.csv
"""
import contextlib
import io
import math
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import explore as X  # noqa: E402

M = X.M
N, R_SIZE, CTR = M.N, M.R_SIZE, M.C_SIZE


def hyper(h, d, w, swn):
    hp, l = h // d, M.wots_len(w, wc=True)
    thl = M.compute_th(l)
    nu = M._nu(l, swn, w)
    d_search = d * (-(-(w ** l) // nu))
    c_merkle = 2 ** hp * (l * M.C_PRF + l * (w - 1) * M.C_TH1 + thl) + (2 ** hp - 1) * M.C_TH2
    c_hyper = d * c_merkle + d_search * M.C_TH1C
    c_wots = ((w - 1) * l - swn) * M.C_TH1 + M.C_TH1C + thl
    return hp, l, d_search, c_hyper, c_wots


def metrics(fam, h, d, a, k, w, swn, forced=1, mmax=None):
    hp, l, d_search, c_hyper, c_wots = hyper(h, d, w, swn)
    c_msg = M.C_HMSG + M.C_PRFMSG
    if fam == "W+C":
        fts = k * N + k * a * N
        sg = (k * 2 ** a * (M.C_PRF + M.C_TH1) + k * (2 ** a - 1) * M.C_TH2 + M.compute_th(k)) + c_msg + c_hyper
        c_fts = k * M.C_TH1 + k * a * M.C_TH2 + M.compute_th(k)
    elif fam == "W+C_F+C":
        s = k - forced
        fts = s * N + s * a * N
        sg = c_hyper + (s * 2 ** a * (M.C_PRF + M.C_TH1) + s * (2 ** a - 1) * M.C_TH2 + M.compute_th(s)) + 2 ** (a * forced) * c_msg
        c_fts = s * M.C_TH1 + s * a * M.C_TH2 + M.compute_th(s)
    else:
        t, sub, extra = M._pors_geometry(k, a)
        if mmax is None:
            mmax = M._compute_mmax(hp, l, w, d_search, d, k, a)
        fts = (k + mmax) * N
        attempts = math.ceil(2.0 ** M._log2_exp_work(t, k, mmax))
        sg = c_hyper + t * M.C_PRF + t * M.C_TH1 + ((2 ** sub - 1) + extra) * M.C_TH2 + attempts * c_msg
        c_fts = k * M.C_TH1 + mmax * M.C_TH2
    size = d * (hp * N + l * N + CTR) + fts + R_SIZE
    sv = M.C_HMSG + c_fts + d * c_wots + h * M.C_TH2
    return dict(size=size, sg=sg, sv=sv, mmax=mmax or 0)


def make_variants(base, cs_of, s_steps=range(-3, 13), forced=(2, 3), mmax_steps=range(-24, 9)):
    """Variants of the W+C-family rows of base (columns class, family, h, d, a, k, w, chains, sec_at_10x,
    sec_at_100x) that meet the signing bound cs_of(class)."""
    rows = []
    for r in base.itertuples(index=False):
        cl, fam = r.cls, r.family
        if fam not in ("W+C", "W+C_F+C", "W+C_P+FP"):
            continue
        w, l = int(r.w), M.wots_len(int(r.w), wc=True)
        s0 = X.swn(w)
        step = max(1, round(math.sqrt(l * (w * w - 1) / 12) / 3))
        base_m = metrics(fam, r.h, r.d, r.a, r.k, w, s0)
        variants = [("S", dict(swn=s0 + j * step)) for j in s_steps if j and 0 <= s0 + j * step <= l * (w - 1)]
        if fam == "W+C_F+C":
            variants += [("forced", dict(swn=s0, forced=f)) for f in forced if f < r.k]
        if fam == "W+C_P+FP":
            variants += [("mmax", dict(swn=s0, mmax=base_m["mmax"] + j)) for j in mmax_steps if j]
        cs = cs_of(cl)
        for kind, kw in variants:
            try:
                m = metrics(fam, r.h, r.d, r.a, r.k, w, **kw)
            except ValueError:
                continue
            if m["sg"] > cs:
                continue
            rows.append({"class": cl, "family": fam, "h": r.h, "d": r.d, "a": r.a, "k": r.k, "w": w,
                         "variant": kind, "swn": kw["swn"], "forced": kw.get("forced", 1 if fam == "W+C_F+C" else 0),
                         **m, "chains": r.chains, "sec_at_10x": r.sec_at_10x, "sec_at_100x": r.sec_at_100x,
                         "btc_ok": m["sv"] / (m["size"] + 32) <= X.BTC_CPB_MAX})
    return pd.DataFrame(rows)


def main():
    global S, FG, PG
    with contextlib.redirect_stdout(io.StringIO()):
        import selection as S  # noqa: E402
        import forsc_gas as FG  # noqa: E402
        import pfp_gas as PG  # noqa: E402
    main = S.cand[S.cand.variant == "main search"]
    base = main[(main.sec_at_10x >= 100) & main.family.isin(["W+C", "W+C_F+C", "W+C_P+FP"])]
    cs = {c: X.CLASSES[c]["cs_max"] for c in X.CLASSES}
    V = make_variants(base.rename(columns={"class": "cls"}),
                      lambda c: cs[c])
    V.to_csv(ROOT / "results" / "checks" / "neighbourhood_sets.csv.gz", index=False)
    # gas of the variants: the family fits (none of them is measured)
    fit_wc = FG.COEF[0] + FG.COEF[1] * V.sv + FG.COEF[2] * V.chains
    fit_pf = PG.COEF[0] + PG.COEF[1] * V.sv + PG.COEF[2] * V.chains + PG.COEF[3] * V.mmax + PG.COEF[4] * V.k
    V["x_var"] = np.where(V.family == "W+C_P+FP", fit_pf, fit_wc)
    B = main[main.sec_at_10x >= 100].copy()
    B["x_var"] = S.exec_gas(B)
    A = pd.concat([B, V], ignore_index=True)
    A["dd"] = S.calldata_units(A)
    orig = S.exec_gas
    out = []
    try:
        S.exec_gas = lambda df, model="measured", h="sha256", scale=1.0: A.loc[df.index, "x_var"]
        for cl in S.CLASSES:
            for name, D in (("main search", A[(A["class"] == cl) & (A.variant == "main search")]),
                            ("with S, forced trees and m_max", A[A["class"] == cl])):
                D = D.copy()
                D["x"] = D.x_var
                H = S.hull(D)
                pf = H[H.family == "W+C_P+FP"]
                r = dict(cls=cl, sets=name, n=len(D), rho_P=float(pf.rho_to.max()) if len(pf) else 0.0)
                for ch, f in (("eth", lambda Z: S.evm_gas(Z, 40)), ("op_p50", lambda Z: S.l2_fee(Z, "op", "p50")),
                              ("op_mean", lambda Z: S.l2_fee(Z, "op", "mean")), ("arb", lambda Z: S.l2_fee(Z, "arbitrum", "p50"))):
                    fee = f(D)
                    i = fee.idxmin()
                    r[ch] = f"{S.label(D.loc[i])} {D.loc[i, 'variant']} S={D.loc[i, 'swn'] if pd.notna(D.loc[i].get('swn')) else '-'}"
                    r[ch + "_fee"] = float(fee.min())
                out.append(r)
    finally:
        S.exec_gas = orig
    O = pd.DataFrame(out)
    for ch in ("eth", "op_p50", "op_mean", "arb"):
        O[ch + "_gain"] = 1 - O[ch + "_fee"] / O.groupby("cls")[ch + "_fee"].transform("first")
    O.to_csv(ROOT / "results" / "checks" / "neighbourhood.csv", index=False)
    print(len(V), "admissible variants;", V.variant.value_counts().to_dict())
    print(O.drop(columns=[c for c in O if c.endswith("_fee")]).to_string(index=False))


if __name__ == "__main__":
    main()
