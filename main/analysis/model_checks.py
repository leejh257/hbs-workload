"""Additional checks of the model.

Usage : python main/analysis/model_checks.py         (from the repository root)
Input : results/explore/candidates.csv, results/bigquery/50_prices.csv, 51_l2_prices.csv,
        results/checks/server10s_hspan16/candidates.csv (explore.py --hspan 16 --server-s 10)
Output: results/checks/{gas_scale,btc_weight,baselines,sp800230_signing,tool_check,hspan16,k_plus_one}.csv

1. gas_scale     execution gas of the extrapolated families (WOTS+C, FORS+C, PORS+FP) scaled by
                 1 to 3; does the optimum change on OP Mainnet and in the Ethereum regimes in
                 which these families matter?
2. btc_weight    Bitcoin with verification priced in weight (w_c weight units per compression)
                 instead of the block-verification bound of 5.26 compressions per byte.
3. baselines     lattice-based and stateful hash-based schemes priced with the same model.
4. sp800230      signing cost of SLH-DSA-SHA2-128-24 with a cached hypertree and parallel FORS trees.
5. tool_check    the security engine and size model against FIPS 205 and Kudinov and Nick.
6. hspan16       OP Mainnet optimum at the 10 s server bound with h from q-16 to q+16.
7. k_plus_one    size and fee of each recommended set with one more few-time tree.
8. signing_tail  signing cost at the 99th percentile of the grinding work (WOTS+C, FORS+C, PORS+FP)
                 and the optimum when the signing bounds apply to it instead of the mean.
9. kn_steps      smallest Bitcoin signature at q = 2^20 from the conditions of Kudinov and Nick
                 (m = 1, signing up to 6.7e6 compressions; explore.py --margin 1 --classes high
                 --server-s 0.3185 --out results/checks/kn_m1, and --margin 2 into kn_m2) to ours.
"""
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
sys.path.insert(0, str(ROOT / "explore"))
RES = ROOT / "results"
OUT = RES / "checks"
OUT.mkdir(exist_ok=True)

import sensitivity as S  # noqa: E402  (prices, fee functions and recommendations)

base, CLASSES, CHAINS = S.base, S.CLASSES, S.CHAINS
PK, EXT = S.PK, ["W+C", "W+C_F+C", "W+C_P+FP"]
CLS_Q = {"ordinary": 16, "high": 20, "extreme": 24}   # log2 q; the effective budget adds log2 m = 1


def gas_scaled(df, h="sha256", floor=40, scale=1.0):
    g0, g, c = S.EVM_GAS[h]
    d = df["size"] + PK
    ex = g0 + g * df["sv"] + c * df["chains"]
    ex = ex.where(~df["family"].isin(EXT), ex * scale)
    std = 16 * d + ex
    return std.where(std > floor * d, floor * d), ex


def op_fee(df, q, scale):
    base_fee, blob = S.px(S.p1, "ethereum", "base_fee", q), S.px(S.p1, "ethereum", "blob_base_fee", q)
    op = S.px(S.p2, "optimism", "gas_price", q)
    d = df["size"] + PK
    _, ex = gas_scaled(df, scale=scale)
    return (S.OPC * d * (S.OPB * 16 * base_fee + S.OPBLOB * blob) + (16 * d + ex) * op) / 1e9


def eth_fee(df, h, floor, scale):
    g, _ = gas_scaled(df, h, floor, scale)
    return g


# ---------------------------------------------------------------- 1. extrapolated gas
rows = []
cases = [("OP Mainnet p10", lambda s: op_fee(base, "p10", s)),
         ("OP Mainnet p50", lambda s: op_fee(base, "p50", s)),
         ("OP Mainnet p90", lambda s: op_fee(base, "p90", s)),
         ("Ethereum Keccak, Glamsterdam", lambda s: eth_fee(base, "keccak", 64, s)),
         ("Ethereum SHA-256, EIP-8311", lambda s: eth_fee(base, "sha256", 96, s)),
         ("Ethereum Keccak, EIP-8311", lambda s: eth_fee(base, "keccak", 96, s))]
for name, fee in cases:
    f1 = fee(1.0)
    for cl in CLASSES:
        c = base[(base["class"] == cl) & (base.sec_at_10x >= 100)]
        b1 = f1.loc[c.index].idxmin()
        for s in (1.0, 1.25, 1.5, 2.0, 3.0):
            fs = fee(s)
            bs = fs.loc[c.index].idxmin()
            rows.append({"case": name, "class": cl, "scale": s, "family": base.loc[bs, "family"],
                         "params": tuple(int(base.loc[bs, k]) for k in ("h", "d", "a", "k", "w")),
                         "same_as_scale1": bs == b1,
                         "fee_increase_vs_scale1": round(fs[bs] / f1[b1] - 1, 4)})
pd.DataFrame(rows).to_csv(OUT / "gas_scale.csv", index=False)

# ---------------------------------------------------------------- 2. Bitcoin weight
fr = S.px(S.p1, "bitcoin", "feerate", "p50")
rows = []
for wc in (0.0, 0.05, 0.25, 1.0):
    d = base["size"] + PK
    vb = (d + wc * base["sv"]) / 4
    b128 = (7856 + PK + wc * 2193) / 4
    for cl in CLASSES:
        c = base[(base["class"] == cl) & (base.sec_at_10x >= 100)]
        if wc == 0.0:
            c = c[c.btc_ok]                    # base case: block-verification bound
        b = vb.loc[c.index].idxmin()
        r = S.rec[("btc", cl)]
        rows.append({"weight_per_compression": wc, "class": cl, "family": base.loc[b, "family"],
                     "params": tuple(int(base.loc[b, k]) for k in ("h", "d", "a", "k", "w")),
                     "vbytes": vb[b], "vs_128s": round(vb[b] / b128, 4), "same_as_base": b == r.name,
                     "base_rec_vs_opt": round(vb[r.name] / vb[b] - 1, 4)})
pd.DataFrame(rows).to_csv(OUT / "btc_weight.csv", index=False)

# ---------------------------------------------------------------- 3. other schemes
import paths  # noqa: F401,E402
import engine as E  # noqa: E402
import explore as X  # noqa: E402  (WOTS+C target sums for every w)
M = E.M
xm = M.xmssmt_metrics("TW", 20, 2, 16)     # stateful XMSS^MT, n = 16, 2^20 signatures
lms_sig, lms_pk = 4 + (4 + 24 + 51 * 24) + 4 + 20 * 24, 4 + 4 + 16 + 24   # LMS M24 H20, LM-OTS N24 W4
lms_sv = 51 * 15 // 2 + 1 + 1 + 20         # mean chain steps, K, leaf, path (one compression each)
other = [  # name, signature + public key bytes, execution gas of verification (None: model), note
    ("ECDSA or Schnorr", 97, 3000, "ECRECOVER precompile"),
    ("SLH-DSA-SHA2-128s", 7888, None, "FIPS 205"),
    ("SLH-DSA-SHA2-128-24", 3888, None, "draft SP 800-230"),
    ("Recommended, ordinary (Ethereum)", 6480, None, "this paper"),
    ("Recommended, ordinary (Bitcoin)", 4496, None, "this paper"),
    ("XMSS^MT (h=20, d=2, w=16), n=16", xm["size"] + PK, None, "stateful, model of [9]"),
    ("LMS/LM-OTS SHA-256/192 (H20, W4)", lms_sig + lms_pk, None, "stateful, SP 800-208"),
    ("ML-DSA-44", 2420 + 1312, 1_192_929, "FIPS 204, Solidity verifier"),
    ("Falcon-512", 666 + 897, 4_818_843, "Solidity verifier"),
    ("Falcon-512 (EVM-friendly)", 666 + 897, 1_547_336, "non-standard hash"),
]
sv_model = {"SLH-DSA-SHA2-128s": (2193, 245), "SLH-DSA-SHA2-128-24": (298, 68),
            "Recommended, ordinary (Ethereum)": (568, 204), "Recommended, ordinary (Bitcoin)": (1153, 128),
            "XMSS^MT (h=20, d=2, w=16), n=16": (xm["sv"], 70), "LMS/LM-OTS SHA-256/192 (H20, W4)": (lms_sv, 51)}
g0, g, c = S.EVM_GAS["sha256"]
eb, et = S.px(S.p1, "ethereum", "base_fee"), S.px(S.p1, "ethereum", "priority_fee")
blob, opg = S.px(S.p1, "ethereum", "blob_base_fee"), S.px(S.p2, "optimism", "gas_price")
rows = []
for name, d, ex, note in other:
    if ex is None:
        sv, ch = sv_model[name]
        ex = round(g0 + g * sv + c * ch)
        src = "measured model"
    else:
        src = "published" if name != "ECDSA or Schnorr" else "precompile"
    gas = max(16 * d + ex, 40 * d)
    rows.append({"scheme": name, "note": note, "sig_plus_pk": d, "btc_vbytes": d / 4,
                 "btc_sat": round(fr * d / 4, 1), "eth_gas": gas, "gas_source": src,
                 "eth_gwei": round(gas * (eb + et) / 1e9, 0),
                 "op_gwei": round((S.OPC * d * (S.OPB * 16 * eb + S.OPBLOB * blob) + (16 * d + ex) * opg) / 1e9, 1)})
pd.DataFrame(rows).to_csv(OUT / "baselines_model_check.csv", index=False)

# ---------------------------------------------------------------- 4. SP 800-230 signing
h, d_, k, a, w = 22, 1, 6, 24, 4
full = M.spx_metrics(h, d_, k, a, w)["sg"]
fors = k * 2 ** a * (M.C_PRF + M.C_TH1) + k * (2 ** a - 1) * M.C_TH2 + M.compute_th(k)
cached = fors + M.C_HMSG + M.C_PRFMSG + 3 * 67     # hypertree cached; WOTS signature of the FORS root
rows = [{"case": "no cache, one core", "compressions": full, "server_s": full * 47.5e-9},
        {"case": "hypertree cached, one core", "compressions": cached, "server_s": cached * 47.5e-9},
        {"case": "hypertree cached, 6 cores (one FORS tree each)", "compressions": cached,
         "server_s": cached / 6 * 47.5e-9},
        {"case": "cache size of the tree (MB)", "compressions": None, "server_s": (2 ** (h + 1)) * 16 / 1e6}]
pd.DataFrame(rows).to_csv(OUT / "sp800230_signing.csv", index=False)

# ---------------------------------------------------------------- 5. tool check
rows = []
for name, (hh, dd, kk, aa, ww), q in (("SLH-DSA-SHA2-128s", (63, 7, 14, 12, 16), 64),
                                      ("SLH-DSA-SHA2-128f", (66, 22, 33, 6, 16), 64)):
    rows.append({"set": name, "params_h_d_a_k_w": (hh, dd, aa, kk, ww), "q_log2": q,
                 "size": M.spx_metrics(hh, dd, kk, aa, ww)["size"],
                 "security_bits": E.sec_fors(hh, aa, kk, float(q)), "minimal_k": E.mink("fors", hh, aa, float(q))})
for (hh, dd, kk, aa, ww, swn), q in (((40, 5, 11, 14, 256, 2040), 40), ((24, 2, 8, 16, 16, 240), 20)):
    m = M.scheme_metrics("W+C_P+FP", hh, dd, kk, aa, ww, swn)
    rows.append({"set": "PORS+FP (Kudinov and Nick)" if q == 40 else "PORS+FP (model fixture)",
                 "params_h_d_a_k_w": (hh, dd, aa, kk, ww), "q_log2": q, "size": m["size"],
                 "security_bits": E.sec_pors(hh, aa, kk, float(q)), "minimal_k": E.mink("pors", hh, aa, float(q))})
pd.DataFrame(rows).to_csv(OUT / "tool_check.csv", index=False)

# ---------------------------------------------------------------- 6. wider h grid
p = OUT / "server10s_hspan16" / "candidates.csv"
if p.exists():
    wide = pd.read_csv(p)
    fw = S.fees(wide)
    narrow = pd.read_csv(RES / "sensitivity" / "server10s" / "candidates.csv")
    fn = S.fees(narrow)
    rows = []
    for cl in ("high", "extreme"):
        for ch in CHAINS:
            bw, bn = S.pick(wide, ch, cl, fw), S.pick(narrow, ch, cl, fn)
            rows.append({"class": cl, "chain": ch,
                         "h_span12": (bn.family, int(bn.h), int(bn.d), int(bn.a), int(bn.k), int(bn.w)),
                         "h_span16": (bw.family, int(bw.h), int(bw.d), int(bw.a), int(bw.k), int(bw.w)),
                         "fee_change": round(fw.loc[bw.name, ch] / fn.loc[bn.name, ch] - 1, 4),
                         "vs_128s_span16": round(fw.loc[bw.name, ch] / S.b50[ch], 3)})
    pd.DataFrame(rows).to_csv(OUT / "hspan16.csv", index=False)

# ---------------------------------------------------------------- 7. one more few-time tree
rows = []
for cl in CLASSES:
    for ch in CHAINS:
        r = S.rec[(ch, cl)]
        h_, d_, a_, k_, w_ = (int(r[x]) for x in ("h", "d", "a", "k", "w"))
        if r["family"] == "SPX":
            m1 = M.spx_metrics(h_, d_, k_ + 1, a_, w_)
            s1 = E.sec_fors(h_, a_, k_ + 1, CLS_Q[cl] + 1.0)
        else:
            sw_ = int(r["swn"]) if "swn" in r and r["swn"] == r["swn"] else X.swn(w_)
            m1 = M.scheme_metrics(r["family"], h_, d_, k_ + 1, a_, w_, sw_)
            s1 = E.sec_pors(h_, a_, k_ + 1, CLS_Q[cl] + 1.0)
        base_ = {"family": r["family"], "h": h_, "d": d_, "a": a_, "w": w_, "chains": r["chains"],
                 **{c: r[c] for c in ("swn", "forced", "variant") if c in r.index}}
        new = pd.DataFrame([{**base_, "k": k_ + 1, "size": m1["size"], "sv": m1["sv"]}])
        old = pd.DataFrame([{**base_, "k": k_, "size": r["size"], "sv": r["sv"]}])
        fo, fn = S.fees(old).iloc[0][ch], S.fees(new).iloc[0][ch]
        rows.append({"class": cl, "chain": ch, "family": r["family"], "params": (h_, d_, a_, k_, w_),
                     "size": int(r["size"]), "size_k1": m1["size"], "sign_k1": m1["sg"],
                     "fee_change": round(fn / fo - 1, 4), "vs_128s_k1": round(fn / S.b50[ch], 4)})
pd.DataFrame(rows).to_csv(OUT / "k_plus_one.csv", index=False)

# ---------------------------------------------------------------- 8. tail of the signing cost
import math  # noqa: E402
Z99 = -math.log(0.01)          # a geometric number of attempts exceeds Z99 times its mean with prob. < 1%


def sign_split(fam, h, d, k, a, w, swn=None, forced=1, mmax=None):
    """Deterministic signing compressions and the 99th-percentile bound of the grinding work.
    The bound adds the 99th percentiles of the independent geometric searches, which is an
    upper bound on the 99th percentile of their sum."""
    if fam == "SPX":
        sg = M.spx_metrics(h, d, k, a, w)["sg"]
        return sg, sg
    swn = X.swn(w) if swn is None or swn != swn else int(swn)
    if forced != forced:
        forced = 1
    m = NB.metrics(fam, h, d, a, k, w, swn, forced=int(forced), mmax=None if mmax is None or mmax != mmax or mmax == 0 else int(mmax))
    l = M.wots_len(w, wc=True)
    nu = M._nu(l, swn, w)
    g_w = d * (-(-(w ** l) // nu)) * M.C_TH1C            # WOTS+C counter search, d layers
    c_msg = M.C_HMSG + M.C_PRFMSG
    if fam == "W+C_F+C":
        g_f = 2 ** (a * int(forced)) * c_msg
    elif fam == "W+C_P+FP":
        t_, _, _ = M._pors_geometry(k, a)
        g_f = math.ceil(2.0 ** M._log2_exp_work(t_, k, m["mmax"])) * c_msg
    else:
        g_f = 0
    det = m["sg"] - g_w - g_f
    return m["sg"], det + Z99 * (g_w + g_f)


t_emb = (368_575_228 / 106_793) / 168e6
BOUND = {"ordinary": int(2.0 / t_emb), "high": int(0.05 / 47.5e-9), "extreme": int(0.05 / 47.5e-9)}
import neighbourhood as NB  # noqa: E402
adm = base[base.sec_at_10x >= 100]
tail = pd.Series(np.nan, index=base.index)
tail[adm.index] = [sign_split(r.family, int(r.h), int(r.d), int(r.k), int(r.a), int(r.w), r.get("swn"), r.get("forced", 1),
                              r.get("mmax") if r.get("variant") == "mmax" else None)[1] for _, r in adm.iterrows()]
ok = tail <= base["class"].map(BOUND)
f50 = S.f50
rows = []
for cl in CLASSES:
    for ch in CHAINS:
        r = S.rec[(ch, cl)]
        sub = base[ok]
        b = S.pick(sub, ch, cl, f50.loc[sub.index])
        rows.append({"class": cl, "chain": ch, "rec_family": r["family"],
                     "rec_params": (int(r.h), int(r.d), int(r.a), int(r.k), int(r.w)),
                     "rec_sign_mean": int(r["sg"]), "rec_sign_p99": int(tail[r.name]),
                     "rec_p99_time_s": round(tail[r.name] * (t_emb if cl == "ordinary" else 47.5e-9), 3),
                     "rec_meets_p99": bool(ok[r.name]),
                     "p99_family": b["family"], "p99_params": (int(b.h), int(b.d), int(b.a), int(b.k), int(b.w)),
                     "p99_fee_vs_rec": round(f50.loc[b.name, ch] / f50.loc[r.name, ch] - 1, 4),
                     "p99_vs_128s": round(f50.loc[b.name, ch] / S.b50[ch], 4)})
pd.DataFrame(rows).to_csv(OUT / "signing_tail.csv", index=False)

# ---------------------------------------------------------------- 9. steps from Kudinov and Nick
def smallest(df, sec10):
    c = df[df.btc_ok & ((df.sec_at_10x >= 100) if sec10 else True)]
    r = c.loc[c["size"].idxmin()]
    return {"size": int(r["size"]), "family": r["family"],
            "params": (int(r.h), int(r.d), int(r.a), int(r.k), int(r.w)), "sign": int(r["sg"])}


steps = [("q=2^20, m=1, signing <= 6.7e6 (Kudinov and Nick conditions)", OUT / "kn_m1" / "candidates.csv", None, False),
         ("+ margin m=2", OUT / "kn_m2" / "candidates.csv", None, False),
         ("+ 100 bits at 10x", OUT / "kn_m2" / "candidates.csv", None, True),
         ("+ server bound 50 ms (high-volume class)", RES / "explore" / "candidates.csv", "high", True),
         ("ordinary class: q=2^16, wallet bound 10 s", RES / "sensitivity" / "wallet10s" / "candidates.csv", "ordinary", True),
         ("ordinary class: q=2^16, wallet bound 2 s (recommended)", RES / "explore" / "candidates.csv", "ordinary", True)]
rows = []
for name, path, cl, s10 in steps:
    if not path.exists():
        continue
    df = pd.read_csv(path)
    if cl:
        df = df[df["class"] == cl]
    rows.append({"step": name, **smallest(df, s10)})
pd.DataFrame(rows).to_csv(OUT / "kn_steps.csv", index=False)

for f in sorted(OUT.glob("*.csv")):
    print(f"== {f.name}\n{pd.read_csv(f).to_string(index=False)}\n")
