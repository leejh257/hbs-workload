"""Selection under stricter security at ten times the effective budget, rho_P under each rule, and the
security of the discussed sets as a function of the number of signatures.

Usage : PYTHONPATH=analysis:explore python analysis/security_variants.py
Output: results/sensitivity/security_rule.csv (choices under each rule), results/sensitivity/security_rho.csv
        (rho_P per class and rule), results/sensitivity/security_curves.csv (lambda(N) of the discussed sets)
"""
import contextlib
import io
import math
import re

import numpy as np
import pandas as pd

with contextlib.redirect_stdout(io.StringIO()):
    import selection as S
    import explore as X

rows, rho_rows = [], []
base = {}
for floor10 in (100, 112, 128):
    for cl in S.CLASSES:
        C = S.cand[(S.cand["class"] == cl) & (S.cand.sec_at_10x >= floor10)].copy()
        C["dd"], C["x"] = S.calldata_units(C), S.exec_gas(C)
        H = S.hull(C)
        pf = H[H.family == "W+C_P+FP"]
        rho_rows.append(dict(rule=f"{floor10} bits at 10mq", cls=cl, rho_P=float(pf.rho_to.max()) if len(pf) else 0.0,
                             hull=" ".join(S.label(r) for _, r in H.iterrows())))
        for ch, f in (("ethereum", lambda D: S.eth_ref(D)), ("op p50", lambda D: S.l2_fee(D, "op", "p50")),
                      ("op mean", lambda D: S.l2_fee(D, "op", "mean")),
                      ("bitcoin", lambda D: (D["size"] + S.PK).where(D.btc_ok))):
            v = f(C)
            i = v.idxmin()
            if floor10 == 100:
                base[(cl, ch)] = v.min()
            rows.append(dict(rule=f"{floor10} bits at 10mq", cls=cl, chain=ch, set=S.label(C.loc[i]),
                             cost_vs_base=round(v.min() / base[(cl, ch)] - 1, 4),
                             sec_at_10x=C.loc[i, "sec_at_10x"], sec_at_100x=C.loc[i, "sec_at_100x"]))
out = pd.DataFrame(rows)
out.to_csv(S.RES / "sensitivity" / "security_rule.csv", index=False)
pd.DataFrame(rho_rows).to_csv(S.RES / "sensitivity" / "security_rho.csv", index=False)
print(out.to_string(index=False))
print(pd.DataFrame(rho_rows).drop(columns="hull").to_string(index=False))

# lambda(N): few-time-layer security after N signatures, N = x * m * q, for every set named in the results
rg = pd.read_csv(S.OUT / "regret.csv")
rg = rg[rg.gas_model == "measured"]
mo = pd.read_csv(S.OUT / "rollup_mean_prices.csv")
named = {}
pat = re.compile(r"([A-Z+_]+)\((\d+),(\d+),(\d+),(\d+),(\d+)(?:;[^)]*)?\)")
for _, r in rg.iterrows():
    for col, role in (("median_optimum", "optimum at reference"), ("minimax", "minimax")):
        named.setdefault((r.cls, r[col]), set()).add(f"{role}: {r.scenarios}")
for _, r in mo.iterrows():
    for col in ("median_optimum", "mean_optimum"):
        named.setdefault((r.cls, r[col]), set()).add(f"{col}: {r.chain}")
q = {c: X.CLASSES[c]["q"] + math.log2(X.CLASSES[c]["m"]) for c in X.CLASSES}
crows = []
for (cl, lab), roles in named.items():
    fam, h, d, a, k, w = pat.match(lab).groups()
    h, a, k = int(h), int(a), int(k)
    r = dict(cls=cl, set=lab, roles="; ".join(sorted(roles)))
    for x in (1, 2, 4, 10, 100, 1000):
        r[f"sec_at_{x}mq"] = round(X.sec(fam, h, a, k, q[cl] + math.log2(x)), 1)
    crows.append(r)
cv = pd.DataFrame(crows).sort_values(["cls", "sec_at_100mq"])
cv.to_csv(S.RES / "sensitivity" / "security_curves.csv", index=False)
print(cv.drop(columns="roles").to_string(index=False))
print("weakest named set at 100 mq:", cv.loc[cv.sec_at_100mq.idxmin(), ["cls", "set", "sec_at_100mq"]].to_dict())
