"""Stateful comparison (Sect. 8; Online Resource 1, Table S-lms): LMS and two-level HSS (RFC 8554, NIST SP 800-208,
SHA-256/192, n = 24) for the budgets of the three classes, against the recommended sets.

LMS verification gas is an estimate, not a measurement: every hash call costs what our verifiers pay for one
(100 for the call plus the SHA-256 precompile's 60 + 12 per word), plus 147 to 424 gas of other instructions per
hash, the range measured for our hypertrees (results/sensitivity/phase_constants.json), plus 31,427 gas of fixed
cost, the constant of our WOTS+C/FORS fit. Chain steps are the mean over 20,000 random digests, checksum included.
The fee is that of one ERC-4337 operation on Ethereum (selection.evm_gas, floors 64 and 40), with the LMS
signature's bytes taken as non-zero. Writes results/sensitivity/lms_compare.csv."""
import contextlib, io, json, math
import numpy as np, pandas as pd
with contextlib.redirect_stdout(io.StringIO()):
    import selection as S

N = 24
PC = json.load(open(S.RES / "sensitivity" / "phase_constants.json"))
B_LO, B_HI, FIX = PC["ht_other_per_hash_min"], PC["ht_other_per_hash_max"], 31_427
P = {1: 200, 2: 101, 4: 51, 8: 26}           # SP 800-208 LM-OTS p for n = 24
LS = {1: 8, 2: 6, 4: 4, 8: 0}                # left shift of the checksum
rng = np.random.default_rng(1)


def call(nbytes):                            # gas of one SHA-256 precompile call (warm), and its compressions
    return 100 + 60 + 12 * math.ceil(nbytes / 32), (nbytes + 9 + 63) // 64


def chain_steps(w):
    u = 8 * N // w
    tot = []
    for _ in range(20_000):
        dig = rng.integers(0, 2 ** w, size=u)
        cks = int(((2 ** w - 1) - dig).sum()) << LS[w]
        cd = [(cks >> (16 - w * (i + 1))) & (2 ** w - 1) for i in range(P[w] - u)]
        a = np.concatenate([dig, cd])
        tot.append(int(((2 ** w - 1) - a).sum()))
    return float(np.mean(tot))


def lms(h, w):
    """Bytes, calls and gas (lo, hi) of one LMS signature's verification with n = 24."""
    p = P[w]
    size = 4 + (4 + N + p * N) + 4 + h * N
    steps = chain_steps(w)
    g = [call(16 + 4 + 2 + N + 32)]                       # Q = H(I || q || D_MESG || C || message digest)
    g += [call(16 + 4 + 2 + 1 + N)] * int(round(steps))  # chain steps
    g += [call(22 + p * N)]                               # K
    g += [call(16 + 4 + 2 + N)]                           # leaf
    g += [call(16 + 4 + 2 + 2 * N)] * h                   # interior nodes
    hg = sum(x for x, _ in g)
    return size, len(g), hg


rows = []
for cls, q, hs in (("ordinary", 2 ** 16, (20, (10, 10))), ("high", 2 ** 20, (20, (10, 10))),
                   ("extreme", 2 ** 24, (25, (15, 10)))):
    for w in (4, 8):
        for H in hs:
            if isinstance(H, tuple):
                (s1, c1, g1), (s2, c2, g2) = lms(H[0], w), lms(H[1], w)
                size, calls, hg = 4 + s1 + (4 + 4 + 16 + N) + s2, c1 + c2, g1 + g2
                name = f"HSS L=2 (H{H[0]}/H{H[1]}, W{w})"
                cap = 2 ** (H[0] + H[1])
            else:
                size, calls, hg = lms(H, w)
                name = f"LMS (H{H}, W{w})"
                cap = 2 ** H
            for tag, B in (("lo", B_LO), ("hi", B_HI)):
                rows.append(dict(cls=cls, q=q, scheme=name, capacity=cap, size=size, calls=calls,
                                 bound=tag, exec_gas=FIX + hg + B * calls))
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
                         exec_gas=gas))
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
                            bound=x.bound, exec_gas=round(x.exec_gas), floor=fl, fee=round(fee(x["size"], x.exec_gas, fl)),
                            rec_label=r.label, rec_size=int(row["size"].iloc[0]), rec_gas=round(float(S.exec_gas(row).iloc[0])),
                            rec_fee=round(fr), ratio=round(fee(x["size"], x.exec_gas, fl) / fr, 3)))
O = pd.DataFrame(out)
O.to_csv(S.RES / "sensitivity" / "lms_compare.csv", index=False)
print(O.to_string())
