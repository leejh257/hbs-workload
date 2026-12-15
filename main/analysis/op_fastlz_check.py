"""Does the FastLZ size estimate of OP Mainnet's Fjord rule change any OP Mainnet choice? (reviewer request)

The OP Mainnet model charges the layer-1 data of a signature at 0.8365 per raw byte. Fjord charges 0.8365 per byte
of the FastLZ-compressed transaction (analysis/flz.py). For high-entropy signature bytes FastLZ adds one literal
header per 32 bytes, and the zero Octopus slots of PORS+FP compress. Here each family's signatures are scaled by
its measured FastLZ ratio (mean over the measured vectors of that family, gasbench/vectors) and the OP Mainnet
choices at the 10th, 50th and 90th percentile and mean prices are recomputed.
Output: results/sensitivity/op_fastlz.csv
"""
import json
import pathlib
import statistics as st

import pandas as pd

import selection as S
from flz import flz_compress_len

R = S.ROOT
ratio = {}
for f in (R / "gasbench" / "vectors").glob("*.json"):
    if f.name.startswith(("tamper", "fuzz")):
        continue
    v = json.loads(f.read_text())
    fam = v.get("family") or ("W+C_F+C" if v.get("forsc") else None)
    if fam not in ("W+C", "W+C_F+C", "W+C_P+FP") or not v.get("sigs"):
        continue
    ratio.setdefault(fam, []).append(st.mean(flz_compress_len(bytes.fromhex(s)) / (len(s) // 2) for s in v["sigs"][:2]))
RAT = {k: st.mean(v) for k, v in ratio.items()}
RAT["SPX"] = RAT["W+C_F+C"]
print("FastLZ / raw by family:", {k: round(x, 4) for k, x in RAT.items()})


def l2_fee_flz(df, q):
    d = (df["size"] + S.PK) * df.family.map(RAT)
    base, blob = S.px(S.p1, "ethereum", "base_fee", q), S.px(S.p1, "ethereum", "blob_base_fee", q)
    l2 = S.px(S.p2, "optimism", "gas_price", q)
    return S.OPC * d * (S.OPB * 16 * base + S.OPBLOB * blob) + S.evm_gas(df, 40) * l2


rows = []
for cl in S.CLASSES:
    C = S.feas[S.feas["class"] == cl]
    for q in ("p10", "p50", "p90", "mean"):
        a, b = S.l2_fee(C, "op", q), l2_fee_flz(C, q)
        ia, ib = S.best(a, C), S.best(b, C)
        rows.append(dict(cls=cl, prices=q, choice=S.label(C.loc[ia]), choice_flz=S.label(C.loc[ib]), same=ia == ib,
                         regret_of_choice_under_flz=round(float(b[ia] / b[ib] - 1), 4)))
out = pd.DataFrame(rows)
out.to_csv(R / "results" / "sensitivity" / "op_fastlz.csv", index=False)
print(out.to_string(index=False))
