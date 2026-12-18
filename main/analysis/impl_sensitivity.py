"""How far the conclusions depend on this implementation of PORS+FP and on the hash function.

(1) The verification gas of every PORS+FP set is multiplied by f (0.6 to 1.2), standing in for a more or less
    efficient index-handling and Octopus code; (2) a KECCAK256 verifier: each set's measured or fitted SHA-256 gas
    minus D per verification compression, with D measured on nine pairs of SHA-256 and KECCAK256 verifiers of our
    families (keccak_measured.py; the earlier estimate from the SLH-DSA-construction fits overstated D by 10%). For each case: rho_P per class (upper end of the PORS+FP region of the hull, no floor) and the
    Ethereum choice for one ERC-4337 user operation under the reference rule of the paper, with the floor of 64
    (EIP-7976, eth_choice) and of 40 (EIP-7623, eth_choice_40). Output: results/sensitivity/impl_sensitivity.csv.
"""
import numpy as np
import pandas as pd
import selection as S

feas = S.feas.copy()
base = S.exec_gas(feas, "measured").values
pfp = (feas.family == "W+C_P+FP").values
import json as _json   # gas saved per compression, measured on nine sets (keccak_measured.py)
D_KECCAK = _json.load(open(S.RES / "sensitivity" / "keccak_D.json"))["D"]   # gas saved per compression

def evaluate(x, case, f):
    out = []
    for cl in S.CLASSES:
        sub = feas[feas["class"] == cl].copy()
        sub["x"] = x[(feas["class"] == cl).values]
        H = S.hull(sub)
        rp = H[H.family == "W+C_P+FP"].rho_to.max() if (H.family == "W+C_P+FP").any() else 0.0
        d = sub["size"] + S.PK
        z = S.zero_bytes(sub)
        D, Z = d + S.AA_OP_B - S.PK, z + S.AA_OP_Z
        std = 16 * (D - Z) + 4 * Z + sub["x"] + S.AA_OP_E
        fee = np.maximum(std, 64 * D)
        fee40 = np.maximum(std, 40 * (D - Z) + 10 * Z)
        i, j = S.best(fee, sub), S.best(fee40, sub)
        out.append(dict(case=case, factor=f, cls=cl, rho_P=rp, eth_choice=S.label(sub.loc[i]),
                        eth_family=sub.loc[i, "family"], eth_gas=float(fee[i]),
                        eth_choice_40=S.label(sub.loc[j]), eth_family_40=sub.loc[j, "family"],
                        n_pfp_vertices=int((H.family == "W+C_P+FP").sum())))
    return out

rows = []
for f in (0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 1.0, 1.05, 1.1, 1.2):
    rows += evaluate(np.where(pfp, base * f, base), "PORS+FP gas x f", f)
rows += evaluate(base - D_KECCAK * feas.sv.values, "KECCAK256 (measured saving)", 1.0)
out = pd.DataFrame(rows)
(S.RES / "sensitivity").mkdir(exist_ok=True)
out.to_csv(S.RES / "sensitivity" / "impl_sensitivity.csv", index=False)
pd.set_option("display.width", 250)
print("per-compression saving with KECCAK256:", D_KECCAK)
print(out.round(5).to_string(index=False))
