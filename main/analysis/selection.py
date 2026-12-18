"""Fee-optimal frontier and robust selection over prices, Ethereum rules and gas models.

Usage : python main/analysis/selection.py           (from the repository root)
Input : results/explore/candidates.csv, results/bigquery/50_prices.csv, 51_l2_prices.csv,
        gasbench/results/onchain_pfp.csv, pfp_evm_gas.csv and vectors/pfp_*.json (measured PORS+FP gas),
        gasbench/results/forsc_evm_gas.csv and vectors/{fc,wc}_*.json (measured W+C and W+C_F+C gas)
Output: results/selection/
  pfp_gas.csv          measured PORS+FP execution gas per set against the extrapolated model, and the fit
  forsc_gas.csv        the same for W+C and W+C_F+C
  hull.csv             frontier per class: the sets that are optimal for some price ratio rho, with
                       their rho interval (fee = bytes + rho * verification execution gas)
  chain_rho.csv        rho of each chain at the 10th, 50th and 90th percentile prices of the window
  regret.csv           maximum regret of the median-optimal set and of the minimax-regret set per
                       chain and scenario family

Two gas models: "extrapolated" applies the SLH-DSA fit (G0 + g * c_v + c * chains) to every family;
"measured" uses, for every family, the measured mean where the set was measured in gasbench/ and the fit
to that family's measured verifier otherwise (SHA-256 precompile; the Keccak verifier is still extrapolated).
"""
import json
import os
import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
RES = ROOT / "results"
OUT = RES / os.environ.get("SELECTION_DIR", "selection")   # SELECTION_DIR keeps a variant run apart
OUT.mkdir(exist_ok=True)

cand = pd.read_csv(RES / "explore" / "candidates.csv")
# w = 2 is searched but no verifier takes it (the SLH-DSA verifier's 68-chain buffer, lg w >= 2 in the others)
W_MIN = 4
# explore.py keeps the smallest k that reaches 128 bits at mq; where that k misses 100 bits at 10 mq,
# explore/check_larger_k.py adds the smallest k that meets both conditions (a larger k is otherwise dominated)
_lk = RES / "checks" / "larger_k.csv"
if _lk.exists():
    cand = pd.concat([cand, pd.read_csv(_lk)], ignore_index=True)
cand["variant"] = "main search"
# explore/neighbourhood.py: variants of every admissible WOTS+C-family set with another target sum S, two or
# three forced FORS+C trees, or another Octopus bound m_max (set NO_VARIANTS=1 for the main search alone)
_nb = RES / "checks" / "neighbourhood_sets.csv.gz"
if _nb.exists() and not os.environ.get("NO_VARIANTS"):
    cand = pd.concat([cand, pd.read_csv(_nb)], ignore_index=True)
p1 = pd.read_csv(RES / "bigquery" / "50_prices.csv")
p2 = pd.read_csv(RES / "bigquery" / "51_l2_prices.csv")
OPB, OPBLOB, OPC = 5227e-6, 1_014_213e-6, 0.8365
PK = 32
import op_prices
op_prices.apply(p1, p2)   # OP percentiles: transaction-weighted ratio quantiles (op_prices.py)
import spx_fit as SF
# SHA-256: the SLH-DSA verifier fit (spx_fit.py); Keccak: kept only for the code path, not reported
EVM = {"sha256": SF.COEF, "keccak": (38_081, 165.7, 116.7)}
EXT = ["W+C", "W+C_F+C", "W+C_P+FP"]
CLASSES = ["ordinary", "high", "extreme"]


def px(df, chain, item, q="p50"):
    return float(df[(df.chain == chain) & (df["item"] == item)][q].iloc[0])


# ---------------------------------------------------------------- measured PORS+FP gas
import pfp_gas as PG
import spx_gas as SG
oc, vec = PG.M, PG.VEC
PF = PG.COEF
g0, g, c = EVM["sha256"]
rows = []
for n, grp in oc.groupby("set", sort=False):
    v = vec[n]
    ext = g0 + g * v["model_sv"] + c * v["d"] * v["l"]
    fit = PF[0] + PF[1] * v["model_sv"] + PF[2] * v["d"] * v["l"] + PF[3] * v["mmax"] + PF[4] * v["k"]
    rows.append(dict(set=n, h=v["h"], d=v["d"], a=v["a"], k=v["k"], w=v["w"], mmax=v["mmax"], source=grp.source.iloc[0],
                     signatures=len(grp), sha_calls=round(float(np.mean(v["verify_sha_calls"])), 1), model_sv=v["model_sv"],
                     exec_measured=round(grp.exec_gas.mean(), 1), exec_sd=round(grp.exec_gas.std(), 1),
                     exec_extrapolated=round(ext, 1), ratio=round(grp.exec_gas.mean() / ext, 4),
                     exec_fit=round(fit, 1), loo_max_error=round(PG.loo_errors()[n], 4)))
pfg = pd.DataFrame(rows)
pfg.to_csv(OUT / "pfp_gas.csv", index=False)
print(f"PORS+FP fit: exec = {PF[0]:.1f} + {PF[1]:.1f} * c_v + {PF[2]:.1f} * chains + {PF[3]:.1f} * mmax + {PF[4]:.1f} * k "
      f"(max error {PG.FIT_ERR:.2%}, leave-one-set-out {max(PG.loo_errors().values()):.2%}); "
      f"measured / extrapolated {pfg.ratio.min():.3f} to {pfg.ratio.max():.3f}")

# ---------------------------------------------------------------- measured W+C and W+C_F+C gas
import forsc_gas as FG
FC = FG.COEF
rows = []
for n, grp in FG.M.groupby("set", sort=False):
    v = FG.VEC[n]
    ext = g0 + g * v["model_sv"] + c * v["d"] * v["l"]
    fit = FC[0] + FC[1] * v["model_sv"] + FC[2] * v["d"] * v["l"]
    rows.append(dict(set=n, family=v["family"], h=v["h"], d=v["d"], a=v["a"], k=v["k"], w=v["w"],
                     signatures=len(grp), sha_calls=round(float(np.mean(v["verify_sha_calls"])), 1),
                     model_sv=v["model_sv"], exec_measured=round(grp.exec_gas.mean(), 1),
                     exec_sd=round(grp.exec_gas.std(), 1), exec_extrapolated=round(ext, 1),
                     ratio=round(grp.exec_gas.mean() / ext, 4), exec_fit=round(fit, 1),
                     loo_max_error=round(FG.loo_errors()[n], 4)))
fcg = pd.DataFrame(rows)
fcg.to_csv(OUT / "forsc_gas.csv", index=False)
print(f"W+C / W+C_F+C fit: exec = {FC[0]:.1f} + {FC[1]:.1f} * c_v + {FC[2]:.1f} * chains "
      f"(max error {FG.FIT_ERR:.2%}, leave-one-set-out {max(FG.loo_errors().values()):.2%}); "
      f"measured / extrapolated {fcg.ratio.min():.3f} to {fcg.ratio.max():.3f}")


def is_measured(df):
    """True for the sets whose SHA-256 verification gas was measured (any family; for WOTS+C families the key
    includes the target sum, the forced FORS+C trees and the Octopus bound)."""
    if "_meas" in df:
        return df["_meas"]
    sw, fo, mm = FG.swn_of(df), FG.forced_of(df), PG.mmax_of(df).round()
    out = []
    for f, h, d, a, k, w, s_, f_, m_ in zip(df["family"], df["h"], df["d"], df["a"], df["k"], df["w"], sw, fo, mm):
        base = (int(h), int(d), int(a), int(k), int(w))
        if f == "SPX":
            out.append(base in SPX_MEASURED)
        elif f == "W+C_P+FP":
            out.append(base + (int(s_), int(m_)) in PG.MEASURED)
        else:
            out.append((f,) + base + (int(s_), int(f_)) in FG.MEASURED)
    return pd.Series(out, index=df.index)


# SLH-DSA construction sets measured on the local chain (gasbench/results/eth_*_sha256_opt.csv); the
# SHA-256 fit was calibrated on them, so their gas counts as measured
SPX_MEASURED = set(SG.MEAN)  # (h, d, a, k, w) of the measured SLH-DSA-construction sets


def exec_gas(df, model="measured", h="sha256", scale=1.0):
    """Verification execution gas. Under "measured", `scale` multiplies the gas of the sets whose gas comes
    from a fit (not measured); under "extrapolated", that of every family other than SPX."""
    a0, a1, a2 = EVM[h]
    ex = a0 + a1 * df.sv + a2 * df.chains
    if model == "measured" and h == "sha256":
        ex = ex.where(df.family != "W+C_P+FP", PG.exec_gas(df))
        ex = ex.where(~df.family.isin(["W+C", "W+C_F+C"]), FG.exec_gas(df))
        ex = SG.apply(df, ex)
        return ex.where(is_measured(df), ex * scale)
    return ex.where(~df.family.isin(EXT), ex * scale)


# ---------------------------------------------------------------- zero bytes
# Calldata zero bytes cost 4 gas instead of 16 (and 10 instead of 40 under the EIP-7623 floor; EIP-7976 and
# EIP-8311 floors count every byte alike). A signature and key are uniformly random apart from the unused
# Octopus slots of PORS+FP, which the verifier requires to be zero: we take the measured mean number of
# unused slots of each measured PORS+FP set, and the mean over the measured sets for the others.
def _unused_slots(v):
    return float(np.mean([sum(1 for i in range(0, len(b) - 15, 16) if b[i:i + 16] == bytes(16))
                          for b in (bytes.fromhex(x) for x in v["sigs"])]))


UNUSED = {(v["h"], v["d"], v["a"], v["k"], v["w"]): _unused_slots(v) for v in vec.values() if v.get("sigs")}
UNUSED_MEAN = float(np.mean(list(UNUSED.values())))


def zero_bytes(df):
    d = df["size"] + PK
    key = list(zip(df["h"], df["d"], df["a"], df["k"], df["w"]))
    slots = pd.Series([UNUSED.get(tuple(int(x) for x in t), UNUSED_MEAN) for t in key], index=df.index)
    return d / 256 + (df["family"] == "W+C_P+FP") * 16 * slots


def calldata_units(df):
    """Bytes in units of a non-zero byte under the standard rule: a zero byte counts one quarter."""
    return df["size"] + PK - 0.75 * zero_bytes(df)


# A complete ERC-4337 transaction (gasbench/results/handleops.csv: EntryPoint v0.7, one user operation with an
# ERC-20 transfer, key in account storage) adds E execution gas and b' bytes of calldata, most of them zero
# (ABI padding), around the signature; the public key is then in the account, not in calldata.
_ho = pd.read_csv(ROOT / "gasbench" / "results" / "handleops.csv")
AA_E_COLD = float((_ho.handleops_exec_gas - _ho.verify_exec_gas).mean())   # first operation of a new account
AA_B = float((_ho.calldata_bytes - _ho.siglen).mean())
AA_Z = float((_ho.calldata_zero_bytes - _ho.siglen / 256).mean())
# steady state (gasbench/results/handleops_steady.csv): the account's second operation, to a token holder, with an
# existing beneficiary; execution gas after the refund, which is what the calldata floor is compared with
_hs = pd.read_csv(ROOT / "gasbench" / "results" / "handleops_steady.csv")
AA_E = float((_hs.handleops_exec_gas_net - _hs.verify_exec_gas).mean())
# One user operation as a spec-compliant bundler charges it (ERC-4337, "Estimating preVerificationGas"): the
# calldata rule, floor included, is applied per operation to the operation's own bytes (its packed encoding,
# AA_OP_B besides the signature) with execution_gas_used replaced by the verification gas used in simulation
# (verifier + account, AA_VALIDATION_OVERHEAD) plus 10% of the execution gas limit (callGasLimit 100,000).
AA_OP_B = float((_ho.userop_bytes - _ho.siglen).mean())
AA_OP_Z = max(AA_Z - (AA_B - AA_OP_B), 0.0)          # the handleOps wrapper bytes are taken to be zero
AA_OP_E = 15_000 + 0.10 * 100_000


def evm_gas(df, floor, model="measured", h="sha256", scale=1.0, bundle=False):
    """Gas of the signature on an EVM chain: calldata (zero bytes at 4 gas) plus execution, or the calldata floor
    of f gas per byte where it is higher (EIP-7623 counts a zero byte as a quarter; EIP-7976 and EIP-8311 count
    every byte alike). With bundle=True the signature sits in an ERC-4337 transaction (AA_E, AA_B, AA_Z) and the
    transaction's gas is returned; with bundle="op" the gas charged for one user operation under the ERC-4337
    preVerificationGas rule (AA_OP_E, AA_OP_B, AA_OP_Z)."""
    d = df["size"] + PK
    z = zero_bytes(df)
    if bundle == "op":
        E, b2, z2 = AA_OP_E, AA_OP_B - PK, AA_OP_Z
    elif bundle:
        E, b2, z2 = AA_E, AA_B - PK, AA_Z
    else:
        E, b2, z2 = 0.0, 0.0, 0.0
    D, Z = d + b2, z + z2
    std = 16 * (D - Z) + 4 * Z + exec_gas(df, model, h, scale) + E
    fl = 0 * D if floor == 0 else (40 * (D - Z) + 10 * Z if floor == 40 else floor * D)
    return np.maximum(std, fl)


# ---------------------------------------------------------------- ERC-4337 public mempool (ERC-7562)
# MAX_VERIFICATION_GAS = 500,000 for the account's validation, MAX_USEROP_SIZE = 8,192 bytes for the packed,
# ABI-encoded user operation. Validation = verifier + account (measured: about 2,500 gas, plus 2,600 for the
# cold verifier, 4,200 for two cold key reads and 2,600 for the cold account; 15,000 in all). The user
# operation carries the signature (the key is in the account) and a 228-byte callData (an ERC-20 transfer
# through execute()), and its encoding adds 448 bytes (gasbench/results/handleops.csv).
AA_VALIDATION_OVERHEAD, AA_MAX_VERIFICATION_GAS, AA_MAX_USEROP = 15_000, 500_000, 8_192


def userop_bytes(df, call_data=228):
    pad = lambda n: -(-n // 32) * 32
    return 448 + pad(df["size"]) + pad(call_data)


def aa_ok(df, model="measured"):
    return (exec_gas(df, model) + AA_VALIDATION_OVERHEAD <= AA_MAX_VERIFICATION_GAS) & (userop_bytes(df) <= AA_MAX_USEROP)


def l2_fee(df, chain, q, model="measured", scale=1.0):
    d = df["size"] + PK
    base, blob = px(p1, "ethereum", "base_fee", q), px(p1, "ethereum", "blob_base_fee", q)
    l2 = px(p2, "optimism" if chain == "op" else "arbitrum", "gas_price", q)
    gas = evm_gas(df, 40 if chain == "op" else 0, model, "sha256", scale)   # ArbOS 40 did not adopt EIP-7623
    if chain == "op":
        return OPC * d * (OPB * 16 * base + OPBLOB * blob) + gas * l2
    return d * blob + gas * l2


def label(r):
    """Family(h,d,a,k,w), with the WOTS+C target sum S, the forced FORS+C trees and the Octopus bound added
    where they differ from the main search's defaults."""
    extra = []
    if r.family != "SPX" and "swn" in r and pd.notna(r.swn) and int(r.swn) != FG.swn_default(r.w):
        extra.append(f"S={int(r.swn)}")
    if r.family == "W+C_F+C" and "forced" in r and pd.notna(r.forced) and int(r.forced) != 1:
        extra.append(f"f={int(r.forced)}")
    if r.family == "W+C_P+FP" and "variant" in r and r.variant == "mmax":
        extra.append(f"mmax={int(r.mmax)}")
    return f"{r.family}({r.h},{r.d},{r.a},{r.k},{r.w}{'; ' + ', '.join(extra) if extra else ''})"


# ---------------------------------------------------------------- frontier (lower convex hull)
def hull(df):
    pts = df.sort_values(["x", "dd"])
    pf, best = [], np.inf
    for _, r in pts.iterrows():           # Pareto front: x increasing, bytes decreasing
        if r.dd < best:
            pf.append(r)
            best = r.dd
    H = []
    for r in pf:
        while len(H) >= 2:
            (x1, y1), (x2, y2) = (H[-2].x, H[-2].dd), (H[-1].x, H[-1].dd)
            if (x2 - x1) * (r.dd - y1) - (y2 - y1) * (r.x - x1) <= 0:
                H.pop()
            else:
                break
        H.append(r)
    H = pd.DataFrame(H).reset_index(drop=True)
    s = [-(H.dd[i + 1] - H.dd[i]) / (H.x[i + 1] - H.x[i]) for i in range(len(H) - 1)]
    H["rho_to"] = [np.inf] + s
    H["rho_from"] = s + [0.0]
    return H


GAS_CAP = 2 ** 24                       # EIP-7825 transaction gas cap, applied to the measured gas
cand = cand[(cand.w >= W_MIN)].reset_index(drop=True)
cand = cand[evm_gas(cand, 40) <= GAS_CAP].reset_index(drop=True)

# Release check (hypothesis H5, Sect. 7.2): the signer proves that every WOTS+C counter is the least one with the
# target sum. Upper-layer counters are checked once and cached; the layer-0 counter is searched a second time on
# every signature. Its expected cost, w^l / nu(S) compressions, is part of the signing work that the bound C_s
# limits. RELEASE_CHECK=0 reproduces the search without it.
RELEASE_CHECK = os.environ.get("RELEASE_CHECK", "1") != "0"
CS_MAX = {"ordinary": 97_354, "high": 1_052_631, "extreme": 1_052_631}      # explore/explore.py


def _nu(l, w, s):
    f = [1] + [0] * s
    for _ in range(l):
        g = [0] * (s + 1)
        for t, c in enumerate(f):
            if c:
                for x in range(min(w, s + 1 - t)):
                    g[t + x] += c
        f = g
    return f[s]


_search_cache = {}


def counter_search(w, swn):
    """expected compressions of one WOTS+C counter search: w^l / nu(S)"""
    if (w, swn) not in _search_cache:
        l = int(np.ceil(128 / np.log2(w)))
        _search_cache[(w, swn)] = w ** l / _nu(l, w, swn)
    return _search_cache[(w, swn)]


_wc = cand.family.isin(["W+C", "W+C_F+C", "W+C_P+FP"]).values
_swn = [int(s_) if pd.notna(s_) else FG.swn_default(int(w_)) for w_, s_ in zip(cand.w.values, cand.swn.values)]
cand["sg_check"] = [counter_search(int(w_), s_) if c_ else 0.0 for w_, s_, c_ in zip(cand.w.values, _swn, _wc)]
if RELEASE_CHECK:
    cand["sg"] = cand.sg + cand.sg_check
    cand = cand[cand.sg <= cand["class"].map(CS_MAX)].reset_index(drop=True)
cand["_meas"] = is_measured(cand)          # cached: the check is per row
feas = cand[cand.sec_at_10x >= 100].copy()
feas["dd"] = calldata_units(feas)
rows = []
for model in ("extrapolated", "measured"):
    feas["x"] = exec_gas(feas, model)
    for cl in CLASSES:
        H = hull(feas[feas["class"] == cl])
        for _, r in H.iterrows():
            rows.append(dict(gas_model=model, cls=cl, label=label(r), measured=bool(r["_meas"]), family=r.family, h=r.h, d=r.d, a=r.a, k=r.k, w=r.w,
                             bytes=int(r.dd), verify_compressions=int(r.sv), exec_gas=round(r.x, 1),
                             rho_from=r.rho_from, rho_to=r.rho_to))
hl = pd.DataFrame(rows)
hl.to_csv(OUT / "hull.csv", index=False)
thr = hl[hl.family == "SPX"].set_index(["gas_model", "cls"]).rho_from
print("rho at which the SLH-DSA construction becomes optimal:", thr.round(4).to_dict())


def rho(q):
    base = px(p1, "ethereum", "base_fee", q)
    blob = px(p1, "ethereum", "blob_base_fee", q)
    op, arb = (px(p2, n, "gas_price", q) for n in ("optimism", "arbitrum"))
    return {"bitcoin": 0.0, "ethereum": 1 / 16, "polygon": 1 / 16,
            "op": op / (OPC * (OPB * 16 * base + OPBLOB * blob) + 16 * op),
            "arbitrum": arb / (blob + 16 * arb)}


pd.DataFrame({q: rho(q) for q in ("p10", "p50", "p90", "mean")}).to_csv(OUT / "chain_rho.csv")

def eth_ref(df, model="measured", h="sha256", scale=1.0):
    """Reference Ethereum fee: Glamsterdam (EIP-7976 floor of 64 gas per byte), one ERC-4337 user operation as a
    spec-compliant bundler charges it (preVerificationGas rule)."""
    return evm_gas(df, 64, model, h, scale, bundle="op")


def eth_prague(df, model="measured", h="sha256", scale=1.0):
    """Ethereum before Glamsterdam (EIP-7623 floor of 40 gas per byte), one ERC-4337 user operation."""
    return evm_gas(df, 40, model, h, scale, bundle="op")


def best(f, C, tol=1e-9):
    """Index of the cheapest set under the fee f. Under a binding calldata floor the fee depends only on the bytes, so
    several sets can cost exactly the same; among sets within tol of the minimum, the one with the least signing
    work is chosen."""
    m = f.min()
    tied = f.index[f <= m * (1 + tol)]
    return C.loc[tied, "sg"].idxmin() if len(tied) > 1 else f.idxmin()


# ---------------------------------------------------------------- robust selection


def scenarios(model):
    S = {
        # reference: Glamsterdam (EIP-7976, 64 gas per byte), one ERC-4337 user operation as the bundler charges it;
        # the first scenario of each list is the one at which the reported optimum is taken
        "ethereum ERC-4337 operation, floors 64, 40 and 96": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model, bundle="op")) for f in (64, 40, 96)],
        "ethereum ERC-4337 operation, floors 64 and 40": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model, bundle="op")) for f in (64, 40)],
        "ethereum ERC-4337 operation, floors 40 and 64": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model, bundle="op")) for f in (40, 64)],
        "ethereum ERC-4337 operation, floors 40, 64 and 96": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model, bundle="op")) for f in (40, 64, 96)],
        "ethereum SHA-256, floors 64 and 40": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model)) for f in (64, 40)],
        "ethereum SHA-256, floors 40 and 64": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model)) for f in (40, 64)],
        "ethereum SHA-256, floors 40, 64 and 96": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model)) for f in (40, 64, 96)],
        "ethereum ERC-4337 transaction, floors 40 and 64": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model, bundle=True)) for f in (40, 64)],
        "ethereum ERC-4337 transaction, floors 40, 64 and 96": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model, bundle=True)) for f in (40, 64, 96)],
        "ethereum Keccak, floors 40 and 64": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model, "keccak")) for f in (40, 64)],
        "op, joint p10/p50/p90": [(q, lambda df, q=q: l2_fee(df, "op", q, model)) for q in ("p10", "p50", "p90")],
        "op, joint p10/p50/p90 and mean": [(q, lambda df, q=q: l2_fee(df, "op", q, model)) for q in ("p10", "p50", "p90", "mean")],
        "arbitrum, joint p10/p50/p90 and mean": [(q, lambda df, q=q: l2_fee(df, "arbitrum", q, model)) for q in ("p10", "p50", "p90", "mean")],
        "arbitrum, joint p10/p50/p90": [(q, lambda df, q=q: l2_fee(df, "arbitrum", q, model)) for q in ("p10", "p50", "p90")],
        "polygon, floors 0 and 40": [(f"f{f}", lambda df, f=f: evm_gas(df, f, model)) for f in (0, 40)],
    }
    if model == "extrapolated":   # stress: extrapolated gas of the search families doubled
        S["op, joint p10/p50/p90, gas x1 and x2"] = [
            (f"{q} x{s}", lambda df, q=q, s=s: l2_fee(df, "op", q, model, s)) for q in ("p10", "p50", "p90") for s in (1, 2)]
    return S


rows = []
for model in ("extrapolated", "measured"):
    for name, S in scenarios(model).items():
        for cl in CLASSES:
            C = cand[(cand["class"] == cl) & (cand.sec_at_10x >= 100)]
            M = pd.DataFrame({n: f(C) for n, f in S}, index=C.index)
            reg = M / M.min() - 1
            mx = reg.max(axis=1)
            ref = S[0][0] if not name.startswith(("op", "arbitrum")) else [n for n, _ in S if n.startswith("p50")][0]
            ib, im = best(M[ref], C), best(mx + 1.0, C)
            rows.append(dict(gas_model=model, scenarios=name, cls=cl, n=len(S), reference=ref,
                             median_optimum=label(C.loc[ib]), max_regret_median_optimum=round(mx[ib], 4),
                             minimax=label(C.loc[im]), max_regret_minimax=round(mx[im], 4),
                             minimax_extra_cost_at_reference=round(M.loc[im, ref] / M[ref].min() - 1, 4),
                             worst_scenario=reg.loc[ib].idxmax()))
rg = pd.DataFrame(rows)
rg.to_csv(OUT / "regret.csv", index=False)
print(rg[rg.gas_model == "measured"][["scenarios", "cls", "median_optimum", "max_regret_median_optimum",
                                       "minimax", "max_regret_minimax"]].to_string(index=False))


# ---------------------------------------------------------------- rollups at mean prices (transaction-weighted)
rows = []
for ch in ("op", "arbitrum"):
    for cl in CLASSES:
        C = cand[(cand["class"] == cl) & (cand.sec_at_10x >= 100)]
        fm, fa = l2_fee(C, ch, "p50"), l2_fee(C, ch, "mean")
        im, ia = best(fm, C), best(fa, C)
        rows.append(dict(chain=ch, cls=cl, rho_median=rho("p50")[ch], rho_mean=rho("mean")[ch],
                         median_optimum=label(C.loc[im]), mean_optimum=label(C.loc[ia]),
                         median_optimum_excess_at_mean=round(fa[im] / fa[ia] - 1, 4),
                         mean_optimum_excess_at_median=round(fm[ia] / fm[im] - 1, 4)))
mo = pd.DataFrame(rows)
mo.to_csv(OUT / "rollup_mean_prices.csv", index=False)
print(mo.to_string(index=False))


# ---------------------------------------------------------------- OP minimax: how far the extrapolated search families may be off
rows = []
for qs, name in ((("p10", "p50", "p90"), "p10/p50/p90"), (("p10", "p50", "p90", "mean"), "p10/p50/p90 and mean")):
    for cl in CLASSES:
        C = cand[(cand["class"] == cl) & (cand.sec_at_10x >= 100)]
        first = None
        for s in np.round(np.arange(1.00, 1.51, 0.01), 2):
            M = pd.DataFrame({q: l2_fee(C, "op", q, "measured", s) for q in qs}, index=C.index)
            mx = (M / M.min() - 1).max(axis=1)
            im = mx.idxmin()
            if s == 1.00:
                base = (label(C.loc[im]), round(mx[im], 4), C.loc[im, "family"])
            if C.loc[im, "family"] not in ("W+C", "W+C_F+C"):
                first = (s, label(C.loc[im]), round(mx[im], 4))
                break
        rows.append(dict(scenarios=name, cls=cl, minimax=base[0], max_regret=base[1],
                         search_family=base[2] in ("W+C", "W+C_F+C"),
                         flips_at_gas_scale=first[0] if first else None,
                         minimax_after=first[1] if first else None, max_regret_after=first[2] if first else None))
be = pd.DataFrame(rows)
be.to_csv(OUT / "op_minimax_gas_scale.csv", index=False)
print(be.to_string(index=False))


# ---------------------------------------------------------------- extra few-time trees (explore/check_extra_k.py)
_xk = RES / "checks" / "extra_k.csv.gz"
if _xk.exists():
    xk = pd.read_csv(_xk)
    big = pd.concat([cand, xk], ignore_index=True)
    rows = []
    for nm, df in (("base", cand), ("with 1 to 3 extra trees", big)):
        df = df[df.sec_at_10x >= 100].copy()
        df["dd"] = calldata_units(df)
        df["x"] = exec_gas(df, "measured")
        for cl in CLASSES:
            C = df[df["class"] == cl]
            H = hull(C)
            B = C[C.btc_ok]
            rows.append(dict(sets=nm, cls=cl, n=len(C), hull=" ".join(label(r) for _, r in H.iterrows()),
                             btc=label(B.loc[B["size"].idxmin()]), eth=label(C.loc[best(eth_ref(C), C)]),
                             op_median=label(C.loc[l2_fee(C, "op", "p50").idxmin()]),
                             op_mean=label(C.loc[l2_fee(C, "op", "mean").idxmin()])))
    ek = pd.DataFrame(rows)
    ek.to_csv(OUT / "extra_k_effect.csv", index=False)
    same = all((ek[ek.sets == "base"].drop(columns=["sets", "n"]).values ==
                ek[ek.sets != "base"].drop(columns=["sets", "n"]).values).ravel())
    print(f"{len(xk)} sets with 1 to 3 extra trees; frontier and optima unchanged: {same}")


# ---------------------------------------------------------------- size-optimal set of the same budget versus the fee-optimal set
rows = []
for cl in CLASSES:
    C = feas[feas["class"] == cl]
    s = C.loc[C["size"].idxmin()]
    fees = {"ethereum": eth_ref(C), "ethereum_prague": eth_prague(C), "op_median": l2_fee(C, "op", "p50"), "op_mean": l2_fee(C, "op", "mean"),
            "arbitrum": l2_fee(C, "arbitrum", "p50")}
    rows.append(dict(cls=cl, size_optimal=label(s), size=int(s["size"]),
                     **{f"{k}_ratio": round(float(v[s.name] / v.min()), 3) for k, v in fees.items()}))
pd.DataFrame(rows).to_csv(OUT / "size_vs_fee.csv", index=False)
print(pd.DataFrame(rows).to_string(index=False))


# ---------------------------------------------------------------- ERC-4337 public mempool (ERC-7562 limits)
rows = []
for cl in CLASSES:
    C = cand[(cand["class"] == cl) & (cand.sec_at_10x >= 100)]
    A = C[aa_ok(C)]
    for ch, f in (("ethereum", eth_ref), ("ethereum prague", eth_prague), ("op p50", lambda D: l2_fee(D, "op", "p50")),
                  ("op mean", lambda D: l2_fee(D, "op", "mean")), ("arbitrum p50", lambda D: l2_fee(D, "arbitrum", "p50"))):
        fc, fa = f(C), f(A)
        i, ia = best(fc, C), best(fa, A)
        rows.append(dict(cls=cl, chain=ch, optimum=label(C.loc[i]), optimum_exec=round(float(exec_gas(C.loc[[i]]).iloc[0])),
                         optimum_userop_bytes=int(userop_bytes(C.loc[[i]]).iloc[0]), optimum_ok=bool(aa_ok(C.loc[[i]]).iloc[0]),
                         constrained_optimum=label(A.loc[ia]), extra_cost=round(float(fa[ia] / fc[i] - 1), 4)))
aa = pd.DataFrame(rows)
aa.to_csv(OUT / "erc4337.csv", index=False)
print(aa.to_string(index=False))
