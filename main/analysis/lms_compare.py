"""Stateful comparison (Sect. 8; Online Resource 1, Table S-lms): LMS and two-level HSS (RFC 8554, NIST SP 800-208,
SHA-256/192, n = 24) for the budgets of the three classes, against the recommended sets.

LMS and HSS verification gas is measured with our verifier (gasbench/src/LmsVerifierSha.sol) on signatures made and
checked with pyhsslms; for heights above 10 the leaves other than the signing one are random path nodes (see
tools/gen_vectors_lms.py), which leaves the verifier's work unchanged.
The fee is that of one ERC-4337 operation on Ethereum (selection.evm_gas, floors 64 and 40), with the LMS
signature's bytes taken as non-zero. Writes results/sensitivity/lms_compare.csv."""
import contextlib, io, json, math
import numpy as np, pandas as pd
with contextlib.redirect_stdout(io.StringIO()):
    import selection as S

N = 24


# LMS and HSS: measured (gasbench/src/LmsVerifierSha.sol, tools/gen_vectors_lms.py, tools/gas_lms_evm.cjs; vectors made
# and checked with pyhsslms). Gas: mean over the signatures of the set (8 for LMS, 4 for HSS).
_lm = pd.read_csv(S.ROOT / "gasbench" / "results" / "lms_evm_gas.csv")
_lm = _lm[_lm.kind == "valid"]
assert _lm.valid.all()
LMS_SETS = {"ordinary": [("LMS (H20, w=4)", "lms_24_4_h20", 20), ("LMS (H20, w=8)", "lms_24_8_h20", 20),
                         ("HSS L=2 (H10/H10, w=4)", "hss_24_4_h10x2", 20), ("HSS L=2 (H10/H10, w=8)", "hss_24_8_h10x2", 20)],
            "extreme": [("LMS (H25, w=4)", "lms_24_4_h25", 25), ("LMS (H25, w=8)", "lms_24_8_h25", 25),
                        ("HSS L=2 (H15/H15, w=4)", "hss_24_4_h15x2", 30), ("HSS L=2 (H15/H15, w=8)", "hss_24_8_h15x2", 30)]}
LMS_SETS["high"] = LMS_SETS["ordinary"]
rows = []
for cls, q in (("ordinary", 2 ** 16), ("high", 2 ** 20), ("extreme", 2 ** 24)):
    for name, vset, logcap in LMS_SETS[cls]:
        g = _lm[_lm.set == vset]
        v = json.load(open(S.ROOT / "gasbench" / "vectors" / f"{vset}.json"))
        rows.append(dict(cls=cls, q=q, scheme=name, capacity=2 ** logcap, size=v["siglen"], calls=0, bound="measured",
                         exec_gas=float(g.exec_gas.mean()), gas_max=float(g.exec_gas.max())))
# Lattice verifiers in Solidity, published or reproduced gas (not ours): Sie 2026 (arXiv 2611.08108, Table 4,
# reproductions of the ZKNOX repositories) and the ZKNOX ETHFALCON README (experimental branch, execution only).
# Signature bytes only; the public keys (1,312 and 897 bytes) are stored once with the account.
LAT = [("ML-DSA-44, FIPS 204 (ETHDILITHIUM, optimized)", 2420, 1_192_929),
       ("ML-DSA-44, Keccak variant (ETHDILITHIUM)", 2420, 845_438),
       ("Falcon-512, FIPS 206 draft (ETHFALCON)", 666, 4_818_843),
       ("Falcon-512, Keccak variant (ETHFALCON)", 666, 1_547_336),
       ("Falcon-512, FIPS 206 draft (ETHFALCON falcon8, experimental)", 666, 447_047)]
for cls in ("ordinary", "high", "extreme"):
    for name, size, gas in LAT:
        rows.append(dict(cls=cls, q=np.nan, scheme=name, capacity=np.inf, size=size, calls=0, bound="published",
                         exec_gas=gas, gas_max=gas))
L = pd.DataFrame(rows)
rec = pd.read_csv(S.RES / "sensitivity" / "recommended.csv")


def fee(size, ex, floor):
    d = size + S.PK + S.AA_OP_B - S.PK
    z = S.AA_OP_Z
    std = 16 * (d - z) + 4 * z + ex + S.AA_OP_E
    fl = 40 * (d - z) + 10 * z if floor == 40 else floor * d
    return max(std, fl)


out = []
for cls, grp in L.groupby("cls", sort=False):
    r = rec[rec.cls == cls].iloc[0]
    row = S.cand[(S.cand.family == r.family) & (S.cand.h == r.h) & (S.cand.d == r.d) & (S.cand.a == r.a)
                 & (S.cand.k == r.k) & (S.cand.w == r.w)]
    row = row[S.FG.swn_of(row) == int(r.swn)].iloc[[0]]
    for fl in (64, 40):
        fr = float(S.evm_gas(row, fl, bundle="op").iloc[0])
        for _, x in grp.iterrows():
            out.append(dict(cls=cls, q=x.q, scheme=x.scheme, capacity=x.capacity, size=x["size"], calls=x.calls,
                            bound=x.bound, exec_gas=round(x.exec_gas), gas_max=round(x.gas_max), floor=fl, fee=round(fee(x["size"], x.exec_gas, fl)),
                            rec_label=r.label, rec_size=int(row["size"].iloc[0]), rec_gas=round(float(S.exec_gas(row).iloc[0])),
                            rec_fee=round(fr), ratio=round(fee(x["size"], x.exec_gas, fl) / fr, 3)))
O = pd.DataFrame(out)
O.to_csv(S.RES / "sensitivity" / "lms_compare.csv", index=False)
print(O.to_string())
