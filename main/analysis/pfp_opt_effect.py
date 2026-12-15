"""Effect of the leaner PORS+FP verifier (src/PorsFpVerifierShaOpt.sol) on the selection.

Run with PFP_IMPL=opt SELECTION_DIR=selection_pfp_opt, so that the PORS+FP gas comes from
gasbench/results/pfp_opt_evm_gas.csv and its refit, and the selection's files go to results/selection_pfp_opt/.
Compares rho_P per class, the Ethereum choice (floor 40) and the OP Mainnet choices with results/selection/.
Output: results/sensitivity/pfp_opt_effect.csv.
"""
import os
import numpy as np
import pandas as pd

assert os.environ.get("PFP_IMPL") == "opt" and os.environ.get("SELECTION_DIR"), "set PFP_IMPL=opt SELECTION_DIR=..."
import selection as S
import pfp_gas as PG

base = pd.read_csv(S.RES / "selection" / "hull.csv")
new = pd.read_csv(S.OUT / "hull.csv")
rows = []
for cl in S.CLASSES:
    def rp(h):
        h = h[(h.cls == cl) & (h.gas_model == "measured")]
        p = h[h.family == "W+C_P+FP"]
        return p.rho_to.max() if len(p) else 0.0
    def at(h, rho):
        h = h[(h.cls == cl) & (h.gas_model == "measured")]
        r = h[(h.rho_from <= rho) & (rho <= h.rho_to)]
        return r.label.iloc[0] if len(r) else ""
    rows.append(dict(cls=cl, rho_P_orig=rp(base), rho_P_opt=rp(new),
                     eth_orig=at(base, 1 / 16), eth_opt=at(new, 1 / 16)))
out = pd.DataFrame(rows)
out["pfp_coef_opt"] = [", ".join(f"{c:.1f}" for c in PG.COEF)] * len(out)
(S.RES / "sensitivity").mkdir(exist_ok=True)
out.to_csv(S.RES / "sensitivity" / "pfp_opt_effect.csv", index=False)
pd.set_option("display.width", 250)
print(out.to_string(index=False))
