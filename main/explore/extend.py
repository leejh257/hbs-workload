"""Extended parameter search: every combination of hypertree one-time signature and few-time layer.

The base search (explore.py) pairs WOTS+ only with FORS (the SLH-DSA construction, w in {4, 16, 256}) and
WOTS+C only with w >= 16. This script searches the full product
    one-time signature  in {WOTS+ (with checksum), WOTS+C}, w in {2, 4, 8, 16, 32, 64, 128, 256}
    few-time signature  in {FORS, FORS+C, PORS+FP}
for the same budget classes, signing bounds and security rule, and writes the feasible sets in the
format of candidates.csv with family labels "<ots>_<fts>" (ots: W or WC; fts: F, FC or PFP).

Costs follow the SPHINCS-Parameters model (tests/model.py) generalised to the mixed combinations; for
every combination that also exists in the base search the metrics reproduce model.py exactly (checked
at start-up). WOTS+C target sums for w not in the upstream table use the mode l(w-1)/2.

Usage : SPHINCS_PARAMS=... python explore/extend.py [--workers N]
Output: results/explore/candidates_ext.csv
"""
import argparse
import math
import os
import time
from math import ceil
from multiprocessing import Pool

import pandas as pd

import paths  # noqa: F401
import engine as E
import explore as X

M = E.M
N = M.N
WS = [2, 4, 8, 16, 32, 64, 128, 256]


def swn(w):
    if w in M.SWN:
        return M.SWN[w]
    return round(M.wots_len1(w) * (w - 1) / 2)


def metrics(ots, fts, h, d, k, a, w):
    hp = h // d
    wc = ots == "WC"
    l = M.wots_len(w, wc=wc)
    thl = M.compute_th(l)
    c_merkle = 2 ** hp * (l * M.C_PRF + l * (w - 1) * M.C_TH1 + thl) + (2 ** hp - 1) * M.C_TH2
    if wc:
        s = swn(w)
        nu = M._nu(l, s, w)
        d_search = d * (-(-(w ** l) // nu))
        layer = hp * N + l * N + M.C_SIZE
        c_wots = d * (((w - 1) * l - s) * M.C_TH1 + M.C_TH1C + thl)
    else:
        d_search = 0
        layer = hp * N + l * N
        c_wots = M.wots_tw_mean_steps(w, d) * M.C_TH1 + d * thl
    c_hyper = d * c_merkle + d_search * M.C_TH1C
    c_msg = M.C_HMSG + M.C_PRFMSG
    mmax = 0
    if fts == "F":
        fsize = k * N * (a + 1)
        sg_f = (k * 2 ** a * M.C_PRF + k * 2 ** a * M.C_TH1 + k * (2 ** a - 1) * M.C_TH2
                + M.compute_th(k)) + c_msg
        c_fts = k * M.C_TH1 + k * a * M.C_TH2 + M.compute_th(k)
    elif fts == "FC":
        fsize = (k - 1) * N * (a + 1)
        sg_f = ((k - 1) * 2 ** a * M.C_PRF + (k - 1) * 2 ** a * M.C_TH1
                + (k - 1) * (2 ** a - 1) * M.C_TH2 + M.compute_th(k - 1)) + 2 ** a * c_msg
        c_fts = (k - 1) * M.C_TH1 + (k - 1) * a * M.C_TH2 + M.compute_th(k - 1)
    else:
        mmax = M._compute_mmax(hp, l, w, d_search, d, k, a)
        fsize = (k + mmax) * N
        t, sub, extra = M._pors_geometry(k, a)
        attempts = ceil(2.0 ** M._log2_exp_work(t, k, mmax))
        sg_f = t * M.C_PRF + t * M.C_TH1 + ((2 ** sub - 1) + extra) * M.C_TH2 + attempts * c_msg
        c_fts = k * M.C_TH1 + mmax * M.C_TH2
    size = d * layer + fsize + M.R_SIZE
    sv = M.C_HMSG + c_fts + c_wots + h * M.C_TH2
    return {"size": size, "sg": c_hyper + sg_f, "sv": sv, "mmax": mmax, "chains": d * l}


def selfcheck():
    for (h, d, k, a, w) in [(18, 3, 18, 9, 4), (63, 7, 14, 12, 16), (20, 2, 14, 12, 4)]:
        ref = M.spx_metrics(h, d, k, a, w)
        mine = metrics("W", "F", h, d, k, a, w)
        assert (ref["size"], ref["sg"], ref["sv"]) == (mine["size"], mine["sg"], mine["sv"]), (ref, mine)
    for fam, fts in (("W+C", "F"), ("W+C_F+C", "FC")):
        for (h, d, k, a, w) in [(27, 3, 12, 12, 16), (20, 4, 17, 9, 16)]:
            ref = M.scheme_metrics(fam, h, d, k, a, w, M.SWN[w])
            mine = metrics("WC", fts, h, d, k, a, w)
            assert (ref["size"], ref["sg"], ref["sv"]) == (mine["size"], mine["sg"], mine["sv"]), (fam, ref, mine)


COMBOS = [(o, f) for o in ("W", "WC") for f in ("F", "FC", "PFP")]


def task(args):
    cls, ots, fts, h, a = args
    c = X.CLASSES[cls]
    layer = "pors" if fts == "PFP" else "fors"
    k, s_b, s_10, s_100 = X.SEC[(cls, layer, h, a)]
    out = []
    if k is None or (fts == "PFP" and k * 2 ** a > 2 ** 20) or (fts == "FC" and k < 2):
        return out
    for d in range(1, h + 1):
        if h % d or h // d > 22:
            continue
        for w in WS:
            try:
                m = metrics(ots, fts, h, d, k, a, w)
            except Exception:
                continue
            if m["sg"] > c["cs_max"]:
                continue
            d_b = m["size"] + X.N_PK
            out.append({"class": cls, "family": f"{ots}_{fts}", "h": h, "d": d, "a": a, "k": k, "w": w,
                        "size": m["size"], "sg": m["sg"], "sv": m["sv"], "mmax": m["mmax"],
                        "chains": m["chains"], "cpb": round(m["sv"] / d_b, 4),
                        "btc_ok": m["sv"] / d_b <= X.BTC_CPB_MAX,
                        "sec_at_budget": s_b, "sec_at_10x": s_10, "sec_at_100x": s_100})
    return out


def init_worker(cfg, tables, sec_map):
    X.set_classes(cfg)
    M._INTERLEAVE_CACHE.update(tables)
    X.SEC.update(sec_map)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--hspan", type=int, default=12)
    a = ap.parse_args()
    selfcheck()
    t_emb = (368_575_228 / 106_793) / 168e6
    cfg = {}
    for name, c in X.CLASSES.items():
        c = dict(c)
        c["cs_max"] = int(2.0 / t_emb) if name == "ordinary" else int(0.05 / 47.5e-9)
        cfg[name] = c
    X.set_classes(cfg)
    tasks = [(cls, o, f, h, aa) for cls, c in cfg.items() for o, f in COMBOS
             for h in range(max(4, c["q"] - a.hspan), c["q"] + a.hspan + 1)
             for aa in range(4, (20 if f == "PFP" else 24) + 1)]
    t0 = time.time()
    units = sorted({(cls, "pors" if f == "PFP" else "fors", h, aa) for cls, o, f, h, aa in tasks})
    with Pool(a.workers, initializer=X.set_classes, initargs=(cfg,)) as pool:
        sec_map = dict(pool.map(X.few_time, units, chunksize=1))
        tk = sorted({(v[0] * 2 ** u[3], v[0]) for u, v in sec_map.items()
                     if u[1] == "pors" and v[0] is not None and v[0] * 2 ** u[3] <= 2 ** 20},
                    key=lambda x: -x[0] * x[1])
        tables = dict(pool.map(X.octopus_table, tk, chunksize=1))
    with Pool(a.workers, initializer=init_worker, initargs=(cfg, tables, sec_map)) as pool:
        res = pool.map(task, tasks, chunksize=4)
    rows = [r for rr in res for r in rr]
    df = pd.DataFrame(rows)
    out = os.path.join(os.path.dirname(__file__), "..", "results", "explore", "candidates_ext.csv")
    df.to_csv(out, index=False)
    print(f"{len(tasks)} tasks, {len(df):,} feasible sets in {time.time() - t0:.0f} s")
    print(df.groupby(["class", "family"]).size().unstack(fill_value=0))


if __name__ == "__main__":
    main()
