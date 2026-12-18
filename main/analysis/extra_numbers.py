import contextlib, io, json
import numpy as np, pandas as pd
with contextlib.redirect_stdout(io.StringIO()):
    import selection as S
N = {}
feas = S.cand[S.cand.sec_at_10x >= 100]
N["NADM"] = f"{len(feas):,}"
N["NADM_MAIN"] = f"{int((feas.variant == 'main search').sum()):,}"          # main search alone
N["NADM_VAR"] = f"{int((feas.variant != 'main search').sum()):,}"           # target-sum, forced-tree and m_max variants
_nb = pd.read_csv(S.RES / "checks" / "neighbourhood_sets.csv.gz", usecols=["class"])
N["NVAR_FILE"] = f"{len(_nb):,}"
# admissible sets beyond our verifiers' limits (FORS(+C): k <= 40; PORS+FP: k <= 32), priced with the fits
_lim = ((feas.family.isin(["W+C", "W+C_F+C"]) & (feas.k > 40)) | ((feas.family == "W+C_P+FP") & (feas.k > 32)))
N["NBEYOND"] = f"{int(_lim.sum()):,}"
_f = S.evm_gas(feas, 64, bundle="op"); _ex = 100 * (_f / _f.groupby(feas["class"]).transform("min") - 1)
N["BEYOND_MIN_EXTRA"] = f"{float(_ex[_lim].min()):.0f}" if _lim.any() else "none"
_f4 = S.evm_gas(feas, 40, bundle="op"); _ex4 = 100 * (_f4 / _f4.groupby(feas["class"]).transform("min") - 1)
N["BEYOND_MIN_EXTRA40"] = f"{float(_ex4[_lim].min()):.0f}" if _lim.any() else "none"                                              # variants that meet the signing bound
_rg = pd.read_csv(S.OUT / "regret.csv")
def _parse(lab):
    fam, rest = lab.split("(", 1); nums = rest.rstrip(")").split(";")
    h, d, a, k, w = map(int, nums[0].split(",")); sw = int(nums[1].split("=")[1]) if len(nums) > 1 else None
    return (fam, h, d, a, k, w, sw)
# Two Ethereum fee rules: the reference (Glamsterdam, EIP-7976 floor of 64 gas per byte, one ERC-4337 operation as
# the bundler charges it; keys without prefix) and Prague (EIP-7623 floor of 40; keys prefixed with P). For each,
# the choice of each class as selected (results/selection/regret.csv) and what the alternatives cost more.
RULES = {"": ("ethereum ERC-4337 operation, floors 64, 40 and 96", lambda D: S.evm_gas(D, 64, bundle="op")),
         "P": ("ethereum ERC-4337 operation, floors 40, 64 and 96", lambda D: S.evm_gas(D, 40, bundle="op"))}
SEL = {}
for pre, (scen, fee) in RULES.items():
    rg = _rg[(_rg.gas_model == "measured") & (_rg.scenarios == scen)].set_index("cls")
    sel = {cl: _parse(rg.loc[cl, "median_optimum"]) for cl in ("ordinary", "high", "extreme")}
    SEL[pre] = sel
    fcwc = []
    for i, (cl, (fam, h, d, a, k, w, sw)) in enumerate(sel.items(), 1):
        C = feas[feas["class"] == cl]
        fe = fee(C); b = fe.min()
        same = (C.family == fam) & (C.h == h) & (C.d == d) & (C.a == a) & (C.k == k) & (C.w == w)
        mode = same & (C.variant == "main search")
        j = fe[mode].idxmin()
        N[f"{pre}TS{i}"] = f"{100 * (fe[j] / b - 1):.1f}"
        N[f"{pre}TSM{i}"] = str(bool(S.is_measured(C.loc[[j]]).iloc[0]))
        if i == 1:
            tuned = same & (C.swn == sw)
            N[f"{pre}SIGN1"] = f"{C.loc[tuned, 'sg'].iloc[0] * 20.54e-6:.2f}"; N[f"{pre}SIGN0"] = f"{C.loc[j, 'sg'] * 20.54e-6:.2f}"
        N[f"{pre}SPX{i}"] = f"{100 * (fe[C.family == 'SPX'].min() / b - 1):.1f}"
        fcwc.append(100 * (fe[C.family == 'W+C'].min() / b - 1))
        N[f"{pre}MAINBEST{i}"] = f"{100 * (fe[C.variant == 'main search'].min() / b - 1):.1f}"
        N[f"{pre}SEL{i}"] = rg.loc[cl, "median_optimum"]
    N[f"{pre}FC1"], N[f"{pre}FC2"] = f"{min(fcwc):.1f}", f"{max(fcwc):.1f}"
sel = SEL[""]
# OP regret of the Ethereum set, and rho_P as L2 price multiple
r = {}
for cl in S.CLASSES:
    C = feas[feas["class"] == cl]
    M = pd.DataFrame({q: S.l2_fee(C, "op", q) for q in ("p10", "p50", "p90", "mean")}, index=C.index)
    reg = (M / M.min() - 1).max(axis=1)
    fam, h, d, a, k, w, sw = sel[cl]
    m = (C.family == fam) & (C.h == h) & (C.d == d) & (C.a == a) & (C.k == k) & (C.w == w) & (C.swn == sw)
    r[cl] = reg[m].iloc[0]
N["OPETHREG"] = f"{100 * min(r.values()):.0f} to {100 * max(r.values()):.0f}"
rho = S.rho("p50")["op"]
hl = pd.read_csv(S.OUT / "hull.csv"); hl = hl[hl.gas_model == "measured"]
rp = hl[hl.family == "W+C_P+FP"].groupby("cls").rho_to.max()
mult = [x * (1 / rho - 16) / (1 - 16 * x) for x in rp]
N["OPPRICE"] = f"{min(mult):.0f} to {max(mult):.0f}"
json.dump(N, open("results/selection/extra_numbers.json", "w"), indent=1)
print(N)
