"""Near-optimal sets on Ethereum: every admissible set within 3% of the optimum's fee, per class, under two fee rules
for one ERC-4337 operation (rule "glamsterdam": EIP-7976 floor of 64 gas per byte, the reference; rule "prague":
EIP-7623 floor of 40), with whether it is measured. Writes results/selection/neighbours.csv."""
import contextlib, io
import pandas as pd
with contextlib.redirect_stdout(io.StringIO()):
    import selection as S
feas = S.cand[S.cand.sec_at_10x >= 100]
rows = []
RULES = {"glamsterdam": lambda D: S.evm_gas(D, 64, bundle="op"), "prague": lambda D: S.evm_gas(D, 40, bundle="op")}
for rule, fee in RULES.items():
    for cl in ("ordinary", "high", "extreme"):
        C = feas[feas["class"] == cl].copy()
        C["fee"] = fee(C)
        b = C.fee.min()
        C["extra_pct"] = 100 * (C.fee / b - 1)
        N = C[C.extra_pct <= 3.0].sort_values("fee")
        for i, r in N.iterrows():
            rows.append(dict(rule=rule, cls=cl, label=S.label(r), family=r.family, h=r.h, d=r.d, a=r.a, k=r.k, w=r.w,
                             swn=S.FG.swn_of(N.loc[[i]]).iloc[0], forced=S.FG.forced_of(N.loc[[i]]).iloc[0],
                             mmax=S.PG.mmax_of(N.loc[[i]]).round().iloc[0], size=r["size"],
                             gas=S.exec_gas(N.loc[[i]]).iloc[0], extra_pct=r.extra_pct,
                             measured=bool(r._meas), sg=r.sg))
out = pd.DataFrame(rows)
out.to_csv(S.OUT / "neighbours.csv", index=False)
print(out.groupby(["rule", "cls", "measured"]).size())
print(out.to_string())
