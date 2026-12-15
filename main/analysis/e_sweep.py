"""How the Ethereum choice under the scheduled floor depends on the gas E that the floor rule counts beside the
signature's verification (reviewer request).

ERC-4337 bundlers that follow the specification's estimation guidance for preVerificationGas compare the floor
with the operation's verification gas plus 10% of its execution and postOp limits; the specification calls this
estimation non-canonical. E therefore depends on the account's limits: the reference takes 15,000 gas of account
validation plus 10% of a callGasLimit of 100,000 (25,000); a swap or a paymaster's postOp gives larger limits. A
bundler that applies the floor only to its whole transaction, or an EIP-7702 account that submits its own
transaction, makes E the transaction's other execution gas (steady state, gasbench/results/handleops_steady.csv)
and b' the whole transaction's other calldata.
For each class and E, under the floor of 64 (EIP-7976) and of 40 (EIP-7623): the optimum, and the extra fee of the
reference choice (E = 25,000, floor 64) and of the minimax set over the floors 64 and 40 (Table 5 note).
Output: results/sensitivity/e_sweep.csv
"""
import numpy as np
import pandas as pd
import selection as S

R = S.ROOT
feas = S.feas.copy()
x = S.exec_gas(feas, "measured")
d = feas["size"] + S.PK
z = S.zero_bytes(feas)
lab = feas.apply(S.label, axis=1)


def fee(E, floor, whole=False):
    b2, z2 = (S.AA_B - S.PK, S.AA_Z) if whole else (S.AA_OP_B - S.PK, S.AA_OP_Z)
    D, Z = d + b2, z + z2
    cd = 16 * (D - Z) + 4 * Z
    fl = floor * D if floor == 64 else 40 * (D - Z) + 10 * Z
    return np.maximum(cd + x + E, fl)


ref = {c: S.best(fee(S.AA_OP_E, 64)[feas["class"] == c], feas) for c in S.CLASSES}
mm = {}
for c in S.CLASSES:                       # minimax over floors 64 and 40 at the reference E
    i = feas["class"] == c
    f64, f40 = fee(S.AA_OP_E, 64)[i], fee(S.AA_OP_E, 40)[i]
    reg = np.maximum(f64 / f64.min(), f40 / f40.min())
    mm[c] = S.best(reg, feas)
rows = []
cases = [(e, False, f"operation, E={e // 1000}k") for e in (25_000, 35_000, 45_000, 55_000, 65_000)]
cases.append((S.AA_E, True, "whole transaction"))
for E, whole, name in cases:
    for floor in (64, 40):
        f = fee(E, floor, whole)
        for c in S.CLASSES:
            fi = f[feas["class"] == c]
            o = S.best(fi, feas)
            rows.append(dict(case=name, E=round(E), floor=floor, cls=c, optimum=lab[o], optimum_family=feas.family[o],
                             ref_choice=lab[ref[c]], ref_extra=round(fi[ref[c]] / fi[o] - 1, 4),
                             minimax_set=lab[mm[c]], minimax_extra=round(fi[mm[c]] / fi[o] - 1, 4)))
out = pd.DataFrame(rows)
out.to_csv(R / "results" / "sensitivity" / "e_sweep.csv", index=False)
pd.set_option("display.width", 250)
print(out.drop(columns=["ref_choice", "minimax_set"]).to_string(index=False))
print({c: (lab[ref[c]], lab[mm[c]]) for c in S.CLASSES})
