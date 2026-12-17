"""LaTeX rows of manuscript Tables 4 and 5 (written to the directory given, default the current one).

Table 4: measured gas of the SLH-DSA-construction sets, of every set selected anywhere in the paper and of the
         published sets (full list: ESM Table S1).
Table 5: selected sets per chain and class.
Usage : SPHINCS_PARAMS=... PYTHONPATH=analysis:explore python analysis/tables_jce.py OUTDIR
"""
import contextlib
import io
import json
import pathlib
import sys

import pandas as pd

with contextlib.redirect_stdout(io.StringIO()):
    import selection as S
    import forsc_gas as FG

R = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
T = pd.read_csv(S.OUT / "measured_all.csv")
FAMN = {"SLH-DSA construction": "SLH-DSA constr.", "WOTS+C, FORS": "WOTS+C/FORS", "WOTS+C, FORS+C": "WOTS+C/FORS+C",
        "WOTS+C, PORS+FP": "WOTS+C/PORS+FP", "PORS+FP per-layer": "PORS+FP, per-layer"}
CODE = {"SLH-DSA construction": "SPX", "WOTS+C, FORS": "W+C", "WOTS+C, FORS+C": "W+C_F+C", "WOTS+C, PORS+FP": "W+C_P+FP"}
T_EMB = (368_575_228 / 106_793) / 168e6
T_SRV = 47.5e-9
CLS = {"ordinary": "ordinary", "high": "high-volume", "extreme": "extreme"}


def mlabel(r):
    """Label of a measured set in the selection's form."""
    if r.family == "PORS+FP per-layer":
        return None
    f = CODE[r.family]
    extra = []
    if f != "SPX":
        v = json.load(open(R / "gasbench" / "vectors" / f"{r.set}.json"))
        if v["swn"] != FG.swn_default(v["w"]):
            extra.append(f"S={v['swn']}")
        if r.set.startswith("m_"):
            extra.append(f"mmax={v['mmax']}")
    return f"{f}({r.h},{r.d},{r.a},{r.k},{r.w}{'; ' + ', '.join(extra) if extra else ''})"


def par(lbl):
    p = lbl.split("(", 1)[1][:-1]
    return "(" + p.replace("mmax=", "$m_{\\max}=").replace("S=", "$S=") .replace(", $", "$, $") + ("$" if "=" in p else "") + ")"


# ---- every set named anywhere
named = set()
rg = pd.read_csv(S.OUT / "regret.csv")
rg = rg[(rg.gas_model == "measured") & ~rg.scenarios.str.contains("Keccak")]
named |= set(rg.median_optimum)   # minimax sets: ESM Tables S1 and S4
mo = pd.read_csv(S.OUT / "rollup_mean_prices.csv")
named |= set(mo.median_optimum) | set(mo.mean_optimum)
bl = pd.read_csv(S.OUT / "baselines.csv")
named |= set(bl.label)
T["label"] = [mlabel(r) for r in T.itertuples()]
order = ["SLH-DSA construction", "WOTS+C, FORS", "WOTS+C, FORS+C", "WOTS+C, PORS+FP", "PORS+FP per-layer"]
T["o"] = T.family.map({f: i for i, f in enumerate(order)})
rows = []
for r in T.sort_values(["o", "mean"]).itertuples():
    if r.family == "PORS+FP per-layer":
        continue                                   # per-layer sets: ESM Tables S1 and S7
    if r.family == "SLH-DSA construction" and r.label not in named and int(r.size) not in (7856, 17088):
        continue                                   # other SLH-DSA-construction sets: ESM Table S1
    if r.family != "SLH-DSA construction" and r.label not in named:
        continue
    if r.family == "PORS+FP per-layer":
        p = f"({r.h},{r.d},{r.a},{r.k}), {r.layers.replace('P', 'W')}"
    else:
        p = par(r.label)
    pub = "$^{p}$" if r.published else ""
    ext = "--" if pd.isna(r.ext) else f"{r.ext / 1000:,.1f}"
    ratio = "--" if pd.isna(r.ratio) else f"{r.ratio:.3f}"
    rows.append(f"{FAMN[r.family]} & {p}{pub} & {int(r.size):,} & {int(r.n)} & {r.mean / 1000:,.1f} & {r.sd / 1000:.2f} & {ext} & {ratio} \\\\")
(OUT / "tab_measured_rows.tex").write_text("\n".join(rows) + "\n")
print(len(rows), "rows in Table 4")

# ---- Table 5
cand = S.cand[S.cand.sec_at_10x >= 100].copy()
import math
import engine as E  # same module as analysis/baselines.py
QL = {"ordinary": 16, "high": 20, "extreme": 24}


def full_label(m):
    """the label with m_max always shown for PORS+FP, so that a tuple names one set"""
    lab = S.label(m)
    if m.family == "W+C_P+FP" and "mmax=" not in lab:
        lab = lab[:-1] + ("; " if ";" not in lab else ", ") + f"mmax={int(m.mmax)})"
    return lab


def bits10(m):
    """security at 10 mq, m = 2, computed exactly as in analysis/baselines.py (Table 6) so that the tables agree"""
    return round((E.sec_pors if m.family == "W+C_P+FP" else E.sec_fors)(m.h, m.a, m.k, QL[m["class"]] + 1 + math.log2(10)), 1)
cand["lab"] = None
b128 = pd.DataFrame([dict(family="SPX", h=63, d=7, a=12, k=14, w=16, size=7856, sv=2193, chains=245, variant="main search")])
fee = {"eth": lambda D: S.evm_gas(D, 64, bundle="op"), "ethp": lambda D: S.evm_gas(D, 40, bundle="op"), "opm": lambda D: S.l2_fee(D, "op", "mean"), "op": lambda D: S.l2_fee(D, "op", "p50"),
       "btc": lambda D: (D["size"] + S.PK).astype(float)}
reg = {(r.scenarios, r.cls): r for r in rg.itertuples()}


def row(cl, ch):
    C = cand[cand["class"] == cl]
    if ch == "btc":
        C = C[C.btc_ok]
    f = fee[ch](C)
    i = S.best(f, C)
    m = C.loc[i]
    t = m.sg * (T_EMB if cl == "ordinary" else T_SRV)
    sig = f"{t:.2f}\\,s" if t >= 1 else f"{t * 1000:.0f}\\,ms"
    gas = float(S.exec_gas(C.loc[[i]], "measured").iloc[0])
    other = f[C.family != m.family]
    tie = bool(len(other)) and float(other.min() / f[i]) - 1 < 0.005       # another family within 0.5%
    return full_label(m), int(m["size"]), sig, float(f[i] / fee[ch](b128).iloc[0]), bits10(m), bool(S.is_measured(C.loc[[i]]).iloc[0]), i, gas, tie


REC = pd.read_csv(S.ROOT / "results" / "sensitivity" / "recommended.csv").set_index("cls")
RB = pd.read_csv(S.ROOT / "results" / "sensitivity" / "robustness.csv")


def row_rec(cl):
    """The recommended Ethereum set (minimax over the floors 64 and 40, analysis/robustness.py), priced as 'eth'."""
    C = cand[cand["class"] == cl]
    k_ = REC.loc[cl]
    i = C[(C.family == k_.family) & (C.h == k_.h) & (C.d == k_.d) & (C.a == k_.a) & (C.k == k_.k) & (C.w == k_.w)
          & (C.swn == k_.swn)].index[0]
    m = C.loc[i]
    f = fee["eth"](C)
    t = m.sg * (T_EMB if cl == "ordinary" else T_SRV)
    sig = f"{t:.2f}\\,s" if t >= 1 else f"{t * 1000:.0f}\\,ms"
    gas = float(S.exec_gas(C.loc[[i]], "measured").iloc[0])
    rr = RB[(RB.cls == cl) & RB.scenario.isin(["floor 40", "floor 64", "floor 96"])].rec_extra.max()
    return S.label(m), int(m["size"]), sig, float(f[i] / fee["eth"](b128).iloc[0]), bits10(m), \
        bool(S.is_measured(C.loc[[i]]).iloc[0]), gas, rr


FAMC = {"SPX": "SLH-DSA constr.", "W+C": "WOTS+C/FORS", "W+C_F+C": "WOTS+C/FORS+C", "W+C_P+FP": "WOTS+C/PORS+FP"}
out = []
first = True
for cl in S.CLASSES:
    lab, by, sig, rel, bits, meas, gas, rr = row_rec(cl)
    out.append(f"{'Ethereum, recommended' if first else ''} & {CLS[cl]} & {FAMC[lab.split('(')[0]]} {par(lab)}{'' if meas else '$^{f}$'} & "
               f"{by:,} & {gas / 1000:.1f} & {sig} & {rel:.3f} & {bits:.1f} & {100 * rr:.1f} \\\\")
    first = False
out.append("\\midrule")
for ch, label in (("eth", "Ethereum, Glamsterdam, reference $E$"), ("ethp", "Ethereum (Prague), Arbitrum, Polygon"),   # OP Mainnet: ESM Tables S4, S21 and Sect. 6.4
                  ("btc", "Bitcoin (scenario)")):
    first = True
    for cl in S.CLASSES:
        lab, by, sig, rel, bits, meas, j, gas, tie = row(cl, ch)
        if ch in ("eth", "ethp"):
            # regret over the three floors (40, 64, 96) for one ERC-4337 operation; the optimum is taken at 64 (eth) or 40 (ethp)
            sc = "ethereum ERC-4337 operation, floors 64, 40 and 96" if ch == "eth" else "ethereum ERC-4337 operation, floors 40, 64 and 96"
            a = reg[(sc, cl)]
            assert a.median_optimum == S.label(cand.loc[j]), (a.median_optimum, lab)
            rr = f"{100 * a.max_regret_median_optimum:.1f}"
        elif ch in ("op", "opm"):
            sc = reg[("op, joint p10/p50/p90 and mean", cl)]
            C = cand[cand["class"] == cl]
            M = pd.DataFrame({q: S.l2_fee(C, "op", q) for q in ("p10", "p50", "p90", "mean")}, index=C.index)
            regv = (M / M.min() - 1).max(axis=1)
            rr = f"{100 * regv[j]:.1f}"
        else:
            rr = "--"
        fam = FAMC[lab.split("(")[0]]
        out.append(f"{label if first else ''} & {CLS[cl]} & {fam} {par(lab)}{'' if meas else '$^{f}$'}{'$^{t}$' if tie else ''} & {by:,} & {gas / 1000:.1f} & {sig} & "
                   f"{rel:.3f} & {bits:.1f} & {rr} \\\\")
        first = False
    out.append("\\midrule")
# the Bitcoin scenario is reported in Online Resource 1 (tab_chains_btc_rows.tex), the measured chains in Table 5
cut = out.index("\\midrule", len(out) - 5)
(OUT / "tab_chains_rows.tex").write_text("\n".join(out[:cut]) + "\n")
(OUT / "tab_chains_btc_rows.tex").write_text("\n".join(r.replace("Bitcoin (scenario)", "Bitcoin") for r in out[cut + 1:-1]) + "\n")
print("\n".join(out))

# ---- robustness table of the recommended sets (main text): extra fee over the scenario's optimum, and its family
SC = [("floor 40", "Floor 40 (current)"), ("floor 64", "Floor 64 (scheduled)"), ("floor 96", "Floor 96 (draft)"),
      ("E=45k, floor 64", "$E=45$k"), ("E=100k, floor 64", "$E=100$k"), ("E=200k, floor 64", "$E=200$k"),
      ("E=400k, floor 64", "$E=400$k"), ("whole transaction, floor 64", "Whole transaction"),
      ("E=100k, floor 96", "$E=100$k, floor 96"),
      ("PORS+FP gas x0.95, floor 64", "PORS+FP gas $\\times0.95$"), ("PORS+FP gas x0.9, floor 64", "PORS+FP gas $\\times0.90$"),
      ("PORS+FP gas x0.95, floor 40", "PORS+FP gas $\\times0.95$, floor 40"),
      ("KECCAK256, floor 64", "KECCAK256 (estimate)"), ("KECCAK256, floor 40", "KECCAK256, floor 40")]
FC = {"W+C": "F", "W+C_F+C": "F+C", "W+C_P+FP": "P", "SPX": "SPX"}
rr = []
for key, name in SC:
    cells = []
    for cl in S.CLASSES:
        x = RB[(RB.scenario == key) & (RB.cls == cl)].iloc[0]
        w = x.optimum.split("(")[1].split(";")[0].split(")")[0].split(",")[4]
        cells.append(f"{100 * x.rec_extra:.1f} & {FC[x.optimum_family]}{w} & {100 * x.best_w8_extra:.1f}")
    rr.append(f"{name} & " + " & ".join(cells) + " \\\\")
(OUT / "tab_robust_rows.tex").write_text("\n".join(rr) + "\n")
print("\n".join(rr))
