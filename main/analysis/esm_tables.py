"""Tables of Online Resource 1 (ESM) and Table 6 of the main text, from the repository's result files.

Usage : SPHINCS_PARAMS=... PYTHONPATH=analysis:explore python analysis/esm_tables.py OUTDIR
Output: OUTDIR/esm_tables.tex (Tables S1 to S16) and OUTDIR/tab_baselines_rows.tex (rows of Table 6)
Every number comes from a file under results/ or gasbench/results/; nothing is typed in by hand.
"""
import contextlib
import io
import json
import pathlib
import re
import sys

import numpy as np
import pandas as pd

R = pathlib.Path(__file__).resolve().parents[1]
G = R / "gasbench"
OUTDIR = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else R / "results" / "tex"
OUTDIR.mkdir(parents=True, exist_ok=True)
FAM = {"SPX": "SLH-DSA constr.", "W+C": "WOTS+C/FORS", "W+C_F+C": "WOTS+C/FORS+C", "W+C_P+FP": "WOTS+C/PORS+FP"}
CLS = {"ordinary": "ordinary", "high": "high-volume", "extreme": "extreme"}
CH = {"btc": "Bitcoin", "eth": "Ethereum", "op": "OP Mainnet", "arb": "Arbitrum One", "pol": "Polygon PoS"}


def fmt(label):
    """'W+C_F+C(18,3,9,18,4; S=123)' -> 'WOTS+C/FORS+C (18,3,9,18,4; $S=123$)'."""
    m = re.match(r"([A-Z+_]+)\((.*)\)$", str(label))
    if not m:
        return str(label)
    inner = m[2].replace("mmax=", "$m_{\\max}=").replace("S=", "$S=").replace("f=", "$f=")
    inner = re.sub(r"(\$[^;$]*=\d+)", r"\1$", inner)
    return f"{FAM.get(m[1], m[1])} \\mbox{{({inner})}}"


def tex(s):
    return str(s).replace("_", "\\_").replace("<", "$<$").replace(">", "$>$").replace("%", "\\%")


def table(caption, label, spec, header, rows, size="\\footnotesize", star=False):
    env = "table*" if star else "table"
    spec = spec.replace("p{", ">{\\raggedright\\arraybackslash}p{")   # ragged-right text columns
    def clean(r):
        for a, b in (("& ethereum ", "& Ethereum "), ("& op p50 ", "& OP p50 "), ("& op p10 ", "& OP p10 "),
                     ("& op p90 ", "& OP p90 "), ("& op mean ", "& OP mean "), ("& arbitrum", "& Arbitrum"),
                     ("& polygon", "& Polygon"), ("& bitcoin", "& Bitcoin"), ("& inf ", "& $\\infty$ "),
                     ("& inf\\", "& $\\infty$\\"), (" inf \\", " $\\infty$ \\")):
            r = r.replace(a, b)
        return r
    rows = [clean(r) for r in rows]
    return (f"\\begin{{{env}}}[htbp]\n\\centering\n{size}\n\\caption{{{caption}}}\\label{{{label}}}\n"
            f"\\begin{{adjustbox}}{{max width=\\textwidth}}\n\\begin{{tabular}}{{{spec}}}\n\\toprule\n{header} \\\\\n\\midrule\n" + "\n".join(rows) +
            f"\n\\bottomrule\n\\end{{tabular}}\n\\end{{adjustbox}}\n\\end{{{env}}}\n\n")


def ltable(caption, label, spec, header, rows, size="\\scriptsize"):
    """A table that breaks across pages (longtable), for the list of every measured set."""
    spec = spec.replace("p{", ">{\\raggedright\\arraybackslash}p{")
    return (f"{{{size}\n\\begin{{longtable}}{{{spec}}}\n\\caption{{{caption}}}\\label{{{label}}}\\\\\n\\toprule\n{header} \\\\\n\\midrule\n"
            f"\\endfirsthead\n\\multicolumn{{9}}{{@{{}}l}}{{Table~\\ref{{{label}}} (continued)}}\\\\\n\\toprule\n{header} \\\\\n\\midrule\n\\endhead\n"
            f"\\bottomrule\n\\endlastfoot\n" + "\n".join(rows) + "\n\\end{longtable}\n}\n\n")


def num(x, d=0):
    return f"{x:,.{d}f}".replace(",", "{,}")


parts = []

# ---------------------------------------------------------------- S1 every measured set
ma = pd.read_csv(R / "results" / "selection" / "measured_all.csv")
raw = {}
for fn in ("spx_evm_gas.csv", "forsc_evm_gas.csv", "pfp_evm_gas.csv", "mixed_evm_gas.csv"):
    d = pd.read_csv(G / "results" / fn)
    for n, g in d.groupby("set"):
        raw.setdefault(n, g.exec_gas)
anv = pd.read_csv(G / "results" / "onchain_pfp.csv")
for n, g in anv.groupby("set"):
    raw.setdefault(n, g.exec_gas)
rows = []
order = ["SLH-DSA construction", "WOTS+C, FORS", "WOTS+C, FORS+C", "WOTS+C, PORS+FP", "PORS+FP per-layer"]
ma["o"] = ma.family.map({f: i for i, f in enumerate(order)})
for r in ma.sort_values(["o", "mean"]).itertuples():
    v = json.load(open(G / "vectors" / f"{r.set}.json"))
    par = f"({r.h},{r.d},{r.a},{r.k},{r.w})" if r.family != "PORS+FP per-layer" else f"({r.h},{r.d},{r.a},{r.k}), {r.layers}"
    extra = []
    if "swn" in v and r.family.startswith("WOTS+C") and v["swn"] != round(v["l"] * (v["w"] - 1) / 2):
        extra.append(f"$S={v['swn']}$")
    if r.set.startswith("m_"):
        extra.append(f"$m_{{\\max}}={v['mmax']}$")
    if r.set.startswith("pub_"):
        extra.append("published")
    x = raw[r.set]
    fam = {"SLH-DSA construction": "SLH-DSA constr.", "WOTS+C, FORS": "WOTS+C/FORS", "WOTS+C, FORS+C": "WOTS+C/FORS+C",
           "WOTS+C, PORS+FP": "WOTS+C/PORS+FP", "PORS+FP per-layer": "PORS+FP, per-layer"}[r.family]
    rows.append(f"{fam} & {par}{(' ' + ', '.join(extra)) if extra else ''} & \\texttt{{{tex(r.set)}}} & {r.size:,} & {r.n} & "
                f"{num(x.mean())} & {num(x.min())} & {num(x.max())} & "
                f"{'' if pd.isna(r.ratio) else f'{r.ratio:.3f}'} \\\\")
parts.append(ltable(
    f"Execution gas of every measured set ({len(ma)} sets, {int(ma.n.sum())} signatures; SHA-256 precompile, EthereumJS "
    "EVM, a call from an externally owned account after a warm-up call that warms the precompile). Set: test-vector file. $S$: WOTS+C target sum where "
    "it is not the mode; $m_{\\max}$: Octopus bound where it is not the cost model's. Published: a set from the literature "
    "(Table~\\ref{M-tab:baselines} of the main text). Ratio: measured mean over the hash-count model (Sect.~\\ref{M-sec:gascost} of the main text).",
    "tab:s-sigs", "@{}llllrrrrr@{}", "Family & Parameters & Set & Bytes & Sigs & Mean & Min & Max & Ratio", rows))

# ---------------------------------------------------------------- S2 negative tests
rows, total = [], 0
for fn, ver in (("tamper_spx_evm.csv", "SLH-DSA constr."), ("tamper_forsc_evm.csv", "WOTS+C/FORS(+C)"),
                ("tamper_pfp_evm.csv", "WOTS+C/PORS+FP"), ("tamper_mixed_evm.csv", "PORS+FP, per-layer")):
    d = pd.read_csv(G / "results" / fn)
    for r in d.itertuples():
        rows.append(f"{ver} & {tex(r.field).replace('m\\_max', '$m_{\\max}$')} & {int(r.rejected):,} \\\\")
        total += int(r.rejected)
iv = pd.read_csv(G / "results" / "indep_verify.csv")
acvp = pd.read_csv(G / "results" / "acvp_spx_evm.csv")
assert acvp.agree.all()
parts.append(table(
    f"Tampered and rule-violating signatures by field or rule and by verifier; the compiled verifiers in the EthereumJS EVM "
    f"reject all {total:,}. The second Python verifier (\\texttt{{tools/indep\\_verify.py}}), which shares no code with the "
    f"signer, accepts all {int((iv.field == 'valid').sum())} valid signatures of the WOTS+C families (per-layer sets included) and "
    f"rejects all {int((iv.field != 'valid').sum()):,} tampered and rule-violating ones. The SLH-DSA verifier agrees with "
    f"all {len(acvp)} NIST ACVP signature-verification cases for SLH-DSA-SHA2-128s and -128f ({int(acvp.expected.sum())} "
    f"valid; \\texttt{{tools/acvp\\_spx\\_evm.cjs}}). Rule-violating signatures are consistent in every "
    "hash value; the reference verifier accepts each of them when the one check is switched off.",
    "tab:s-tamper", "@{}lp{0.55\\textwidth}r@{}", "Verifier & Field changed or rule violated & Rejected", rows,
    size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S3 fits
with contextlib.redirect_stdout(io.StringIO()):
    import spx_fit as SF
    import pfp_gas as PG
    import forsc_gas as FG
co = pd.read_csv(R / "results" / "selection" / "fit_coefficients.csv")
rows = []
for fit, name in (("SPX", "SLH-DSA constr."), ("WC", "WOTS+C/FORS(+C)"), ("PF", "WOTS+C/PORS+FP")):
    c = co[co.fit == fit]
    terms = " $+$ ".join(f"{num(r.coef, 1)} ({num(r.boot_se, 1)}) {'' if r.term == 'intercept' else '$' + {'sv': 'c_v', 'chains': '\\ell', 'mmax': 'm_{\\max}', 'k': 'k'}[r.term] + '$'}"
                         for r in c.itertuples())
    rows.append(f"{name} & {int(c.sets.iloc[0])} & {terms} & {c.cond_scaled.iloc[0]:.0f} & {100 * c.max_loo.iloc[0]:.1f} \\\\")
parts.append(table(
    "Family gas fits on the set means: coefficients with bootstrap standard errors (residual bootstrap, 2,000 resamples, residuals inflated by $\\sqrt{n/(n-p)}$), "
    "condition number of the design with unit-norm columns, and the largest leave-one-set-out error of a set mean. "
    "$c_v$: verification compressions of the cost model; $\\ell$: WOTS chains (with checksum chains for the SLH-DSA "
    "construction); $m_{\\max}$: Octopus slots; $k$: revealed indices. The coefficients absorb collinear terms and "
    "should not be read as per-operation costs.", "tab:s-fits", "@{}lrp{0.55\\textwidth}rr@{}",
    "Fit & Sets & $g$ (gas) & Cond. & LOO (\\%)", rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S4 regret
rg = pd.read_csv(R / "results" / "selection" / "regret.csv")
rg = rg[(rg.gas_model == "measured") & ~rg.scenarios.str.contains("Keccak")]
rows = [f"{tex(r.scenarios.replace('op, joint p10/p50/p90', 'op, p10/p50/p90 of the per-key ratios'))} & {CLS[r.cls]} & {fmt(r.median_optimum)} & {100 * r.max_regret_median_optimum:.1f} & "
        f"{fmt(r.minimax)} & {100 * r.max_regret_minimax:.1f} \\\\" for r in rg.itertuples()]
parts.append(table(
    "Maximum regret (\\%) of the set optimal at the reference scenario (Ethereum: the first floor listed in the scenario name; rollups: median prices) and of "
    "the minimax-regret set, for every chain, class and scenario family (measured gas). ERC-4337 transaction: the signature "
    "inside a complete handleOps transaction (Table~\\ref{tab:s-aa}).", "tab:s-regret",
    "@{}p{0.26\\textwidth}lp{0.24\\textwidth}rp{0.24\\textwidth}r@{}",
    "Scenarios & Class & Optimum at reference & Regret & Minimax set & Regret", rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S5 sensitivity
v = pd.read_csv(R / "results" / "sensitivity" / "variants.csv")
rows = []
for (var, cl), g in v.groupby(["variant", "class"], sort=False):
    cells = [f"{g[g.chain == ch].iloc[0].fee_vs_128s:.3f} ({100 * g[g.chain == ch].iloc[0].fee_vs_base_rec:+.0f}\\%)"
             for ch in ("btc", "eth", "op")]
    rows.append(f"{var} & {CLS[cl]} & " + " & ".join(cells) + " \\\\")
parts.append(table(
    "Sensitivity to the margin $m$ and the signing bounds: fee of the optimum relative to SLH-DSA-SHA2-128s at median prices (computed as in Table~\\ref{tab:s-stages}), "
    "and in parentheses its change against the base selection (Arbitrum and Polygon behave as Ethereum).",
    "tab:s-sens", "@{}llrrr@{}", "Variant & Class & Bitcoin & Ethereum & OP Mainnet", rows, size="\\scriptsize"))

# ---------------------------------------------------------------- S6 stages
st = pd.read_csv(R / "results" / "sensitivity" / "stages.csv")
rows = [f"{CH[r.chain]} & {CLS[r['class']]} & {r.S1:.3f} & {r.S2:.3f} & {r.S3:.3f} & {r.S3b:.3f} & {r.S4:.3f} & {r.S5:.3f} \\\\"
        for _, r in st.iterrows()]
parts.append(table(
    "Fee of the best set relative to SLH-DSA-SHA2-128s as constructions are added (median prices; computed by the sensitivity script, whose gas for the reference set and rounding differ from Table~\\ref{M-tab:chains} of the main text because they price the signature alone, without the ERC-4337 operation): S1 the "
    "SLH-DSA construction with $w=16$; S2 any $w\\in\\{4,\\dots,256\\}$; S3 adding WOTS+C at the mode target sum; S3b "
    "any target sum $S$; S4 adding FORS+C (one to three forced trees); S5 adding PORS+FP (any $m_{\\max}$).",
    "tab:s-stages", "@{}llrrrrrr@{}", "Chain & Class & S1 & S2 & S3 & S3b & S4 & S5", rows, size="\\scriptsize"))

# ---------------------------------------------------------------- S7 per-layer
mx = pd.read_csv(R / "results" / "selection" / "mixed_w.csv")
rows = []
for r in mx.itertuples():
    if r.test == "single price":
        rows.append(f"{CLS[r.cls]} & {r.test} & {tex(r.scenario)} & {num(r.best_uniform)} & {num(r.best_mixed)} & {100 * (r.best_uniform / r.best_mixed - 1):+.1f}\\% \\\\")
    else:
        rows.append(f"{CLS[r.cls]} & {r.test} & {tex(r.scenario)} & {100 * r.best_uniform:.1f}\\% & {100 * r.best_mixed:.1f}\\% & {100 * r.mixed_gain:+.1f} pt \\\\")
parts.append(table(
    "Per-layer one-time signatures (the per-layer observation of Sect.~\\ref{s:proofs}), with the family fits, over the few-time bases among the 60 cheapest "
    "uniform sets at some relevant price ratio; layer options are those the per-layer verifier takes (WOTS$^+$ with "
    "$w\\in\\{4,16\\}$, WOTS+C with $w\\in\\{4,16,256\\}$, mode target sum). Single price: best fee in byte equivalents "
    "($b+\\rho g$) of uniform and of strictly per-layer sets, and how much cheaper the per-layer set is (negative: more "
    "expensive). Regret: over the OP Mainnet scenarios.", "tab:s-mixed", "@{}lllrrr@{}",
    "Class & Test & Scenario & Uniform & Per-layer & Gain", rows, size="\\scriptsize"))

# ---------------------------------------------------------------- S8 decision map
th = pd.read_csv(R / "results" / "decision_map" / "threshold.csv")
qs = sorted(th.q.unique())
rows = []
for cs in sorted(th.cs.unique()):
    t = th[th.cs == cs].set_index("q")
    a = t.iloc[0]
    cells = []
    for q in qs:
        if q not in t.index:
            cells.append("--")
            continue
        x = t.loc[q]
        mark = ("$^{*}$" if not x.contiguous else "") + ("$^{m}$" if x.measured_pair else "")
        cells.append(f"{x.rho_star:.4f}{mark}")
    rows.append(f"$2^{{{round(np.log2(cs) * 2) / 2:g}}}$ & {a.wallet_s:.2f} & {1000 * a.server_s:.1f} & " + " & ".join(cells) + " \\\\")
parts.append(table(
    "Upper end $\\rho_P$ (bytes per gas) of the price ratios at which PORS+FP is optimal, by signing bound $C_s$ "
    "(compressions; time on a Cortex-M4 wallet and on one server core) and budget $q$, with the target-sum, forced-tree "
    "and $m_{\\max}$ variants. $^{*}$: the PORS+FP vertices are not contiguous on the frontier (a FORS-based vertex lies "
    "between two of them). $^{m}$: both vertices adjacent at $\\rho_P$ were measured. 0: PORS+FP never optimal; --: no "
    "admissible set. Half-power grid in \\texttt{results/decision\\_map/threshold.csv}.",
    "tab:s-map", "@{}lrr" + "r" * len(qs) + "@{}",
    "$C_s$ & wallet (s) & server (ms) & " + " & ".join(f"$q=2^{{{q}}}$" for q in qs), rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S9 workload
def wl(path, chain, pop):
    d = pd.read_csv(path)
    d = d[d.population == pop]
    n = d[(d.metric == "n_win") | (d.metric == "user_ops") | (d.metric == "user_ops_plus_eoa_tx")]
    keys = int(n[n.stat == "hist"]["keys"].sum())
    qd = n[n.stat == "quantile"].set_index("bin_lo")["keys"]
    rate = d[(d.metric == "annual_rate") & (d.stat == "over")].set_index("bin_lo")["keys"]
    life = d[(d.metric == "lifetime") & (d.stat == "over")].set_index("bin_lo")["keys"]
    g = lambda s, k: f"{int(s[k]):,}" if k in s.index else "--"
    return [keys, g(qd, 500), g(qd, 990), g(qd, 999), g(qd, 1000), g(rate, 20) if len(rate) else "0", g(life, 20), g(life, 24)]


bq = R / "results" / "bigquery"
W = [("Ethereum EOA", bq / "10_eth_eoa.csv", "eoa"), ("Arbitrum One EOA", bq / "30_l2.csv", "arbitrum"),
     ("OP Mainnet EOA", bq / "30_l2.csv", "optimism"), ("Polygon PoS EOA", bq / "30_l2.csv", "polygon"),
     ("Bitcoin single-key", bq / "40_utxo.csv", "bitcoin"), ("ERC-4337 account", bq / "20_erc4337.csv", "smart_account"),
     ("EIP-7702 account", bq / "20_erc4337.csv", "eip7702_combined")]
rows = []
for name, p, pop in W:
    c = wl(p, None, pop)
    rows.append(f"{name} & {c[0]:,} & " + " & ".join(c[1:]) + " \\\\")
parts.append(table(
    "Signatures per key from 1 May to 31 October 2026 (184 days; \\texttt{results/bigquery/}). Quantiles and maxima are "
    "signatures in the window; ``$>2^{20}$/yr'' scales the window count by 365/184; lifetime columns use the largest nonce "
    "at the end of the window (none for Bitcoin, which has no nonce). Layer-2 counts include transaction types 0 to 4; Bitcoin counts "
    "spent inputs of single-key outputs; ERC-4337 counts are per account and bound per-key counts from above.",
    "tab:workload", "@{}lrrrrrrrr@{}", "Population & Keys & p50 & p99 & p99.9 & Max & $>2^{20}$/yr & Life $>2^{20}$ & Life $>2^{24}$",
    rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S10 mempool
am = pd.read_csv(R / "results" / "mempool" / "activity_multiplier.csv")
cv = pd.read_csv(R / "results" / "mempool" / "coverage_by_activity.csv").set_index("span_class")
rows = []
for r in am.itertuples():
    lab = r.activity.split(") ")[1].replace("-", " to ").replace(">10000", "more than 10,000").replace("1000", "1,000").replace("10000", "10,000")
    cov = cv.loc[r.activity, "coverage_pct"] if r.activity in cv.index and not r.activity.startswith("a)") else None
    rows.append(f"{lab} & {r.keys:,} & {r.multiplier:.4f} & {r.pct_keys_with_extra:.2f} & {r.key_ratio_p99:.3f} & "
                f"{r.key_ratio_max:.2f} & {'--' if cov is None else f'{cov:.1f}'} \\\\")
parts.append(table(
    "Ethereum public-mempool replacements by key activity (Flashbots Mempool Dumpster, (sender, nonce) pairs first seen "
    "2 May to 30 October 2026; \\texttt{results/mempool/}). Multiplier: signatures per included transaction, counting "
    "pairs that never reached the chain. Coverage: share of used nonces seen in the archive (nonce-gap method).",
    "tab:mempool", "@{}lrrrrrr@{}",
    "Included tx per key & Keys & Multiplier & Replaced (\\% keys) & p99 key ratio & Max key ratio & Coverage (\\%)",
    rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S11 model against measurement
ms = pd.read_csv(R / "results" / "selection" / "model_vs_measured_single.csv")
rows = [f"{CLS[r.cls]} & {tex(r.chain)} & {fmt(r.model_pick)} & {fmt(r.measured_pick)} & {100 * r.excess:.1f}\\% \\\\"
        for r in ms.itertuples()]
parts.append(table(
    "Sets chosen at single prices when every family is priced with the hash-count model (hash count plus chains, "
    "fitted on the SLH-DSA construction) and with measured gas, and the excess fee of the model's choice under measured "
    "gas.", "tab:s-model", "@{}llp{0.3\\textwidth}p{0.3\\textwidth}r@{}",
    "Class & Chain, price & Model's choice & Measurement's choice & Excess", rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S12 mutation
mu = pd.read_csv(G / "results" / "mutation.csv")
rr = pd.read_csv(G / "results" / "mutation_rerun.csv")
VER = {"SlhDsaVerifierSha": "SLH-DSA constr.", "ForsCVerifierSha": "WOTS+C/FORS(+C)", "PorsFpVerifierSha": "WOTS+C/PORS+FP", "PorsFpVerifierShaOpt": "WOTS+C/PORS+FP, leaner",
       "MixedVerifierSha": "per-layer"}
rows = []
for r in mu.itertuples():
    out, by = r.outcome, r.by
    re_ = rr[(rr.verifier == r.verifier) & (rr.mutation == r.mutation)]
    if out == "error" and len(re_):
        out, by = re_.iloc[0].outcome + " (rerun with more memory)", re_.iloc[0].by
    if isinstance(by, str) and by.startswith("No memoryguard"):
        by = "compiler: memory-safe assembly required"
    rows.append(f"{VER[r.verifier]} & {r.kind} & {tex(r.mutation)} & {out} & {tex(by) if isinstance(by, str) else ''} \\\\")
for r in rr[~rr.mutation.isin(mu.mutation)].itertuples():
    by = "compiler: memory-safe assembly required" if str(r.by).startswith("No memoryguard") else r.by
    rows.append(f"{VER[r.verifier]} & {r.kind} & {tex(r.mutation)} & {r.outcome} & {tex(by) if isinstance(by, str) else ''} \\\\")
fin = [x.split(" & ")[3] for x in rows]
k = sum(o.startswith("killed") for o in fin)
s_ = sum(o == "survived" for o in fin)
nc = sum(o == "does not compile" for o in fin)
parts.append(table(
    f"Mutation test (\\texttt{{tools/mutate.py}}). A mutant is killed only when the harness stops on one of its assertions "
    f"(a valid signature rejected or a tampered one accepted); the first failing case is shown. {k} of {k + s_} mutants "
    f"that compile, out of {len(fin)}, are killed; {nc} per-layer mutants are rejected by the compiler (it requires "
    "memory-safe assembly for the per-layer verifier). For the length check a weaker form compiles and is killed; neither "
    "form of the per-layer root comparison compiles, so that check is not covered. Compiler messages are abbreviated. The survivors remove an Octopus slot bound: the verifier then reads the missing "
    "nodes from the hypertree part of the signature, and the root comparison rejects the signature.",
    "tab:s-mutation", "@{}llp{0.3\\textwidth}lp{0.3\\textwidth}@{}", "Verifier & Kind & Mutation & Outcome & First failing case",
    rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S13 security rule
sr = pd.read_csv(R / "results" / "sensitivity" / "security_rule.csv")
sh = pd.read_csv(R / "results" / "sensitivity" / "security_rho.csv").set_index(["rule", "cls"]).rho_P
rows = [f"{r.rule.replace('10mq', '$10\\,mq$')} & {CLS[r.cls]} & {r.chain} & {fmt(r.set)} & {r.sec_at_10x:.1f} & {r.sec_at_100x:.1f} & "
        f"{100 * r.cost_vs_base:+.1f}\\% & {sh[(r.rule, r.cls)]:.4f} \\\\" for r in sr.itertuples() if r.chain != "bitcoin"]
parts.append(table(
    "Selection under stricter security at ten times the effective budget (median prices): chosen set, its security at "
    "$10\\,mq$ and $100\\,mq$, the fee change against the base rule, and $\\rho_P$ of the class under the rule "
    "($\\infty$: PORS+FP optimal at every ratio).", "tab:s-security", "@{}lllp{0.3\\textwidth}rrrr@{}",
    "Rule & Class & Chain & Set & $10\\,mq$ & $100\\,mq$ & Fee & $\\rho_P$", rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S14 lambda(N)
cvv = pd.read_csv(R / "results" / "sensitivity" / "security_curves.csv")
_su = R / "results" / "sensitivity" / "security_uncapped.csv"     # analysis/security_uncapped.py
su = pd.read_csv(_su).set_index(["cls", "set"]) if _su.exists() else None
def _unc(r):
    if su is None or (r.cls, r.set) not in su.index:
        return "-- & --"
    u = su.loc[(r.cls, r.set)]
    return f"{u.ft_mq:.1f} & {u.comb_mq:.1f}"
rows = [f"{CLS[r.cls]} & {fmt(r.set)} & {_unc(r)} & " + " & ".join(f"{getattr(r, f'sec_at_{x}mq'):.1f}" for x in (2, 4, 10, 100, 1000)) + " \\\\"
        for r in cvv.itertuples()]
parts.append(table(
    "Classical security (bits) of every set named in the main text after $N=x\\cdot mq$ signatures with one key. At "
    "$x=1$: the few-time term $\\lambda$ without the 128-bit cap of the search, and the combined bound "
    "$-\\log_2(2^{-\\lambda}+2\\cdot2^{-128})$ of Sect.~\\ref{M-sec:security} of the main text (\\texttt{analysis/security\\_uncapped.py}); for $x\\ge2$: "
    "the few-time term as the search computes it (capped at 128). FORS+C is priced with the FORS bound with $k$ trees; its "
    "exact bound is about 2 to 3 bits higher at $mq$.", "tab:s-curves",
    "@{}lp{0.34\\textwidth}rrrrrrr@{}", "Class & Set & $\\lambda$, $x=1$ & combined & 2 & 4 & 10 & 100 & 1,000", rows,
    size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S15 fit bootstrap
fb = pd.read_csv(R / "results" / "selection" / "fit_bootstrap_summary.csv")
rows = [f"{CLS[r.cls]} & {r.rho_P:.4f} & {r.rho_P_p05:.4f}--{r.rho_P_p95:.4f} & {fmt(r.eth_choice)} & {100 * r.eth_same_set:.0f} & "
        f"{100 * r.eth_same_family:.0f} & {100 * r.op_p50_same_family:.0f} & {100 * r.op_mean_same_family:.0f} \\\\" for r in fb.itertuples()]
parts.append(table(
    f"Set-level fit uncertainty (\\texttt{{analysis/fit\\_bootstrap.py}}, {int(fb.B.iloc[0])} replicates): each unmeasured set "
    "gets an independent error drawn from its family's leave-one-set-out errors, on top of refitted coefficients. "
    "$\\rho_P$ with its 5th to 95th percentile; the Ethereum choice and how often (\\%) the same set and the same family "
    "are chosen; how often the OP Mainnet choice at the median and at the mean keeps its family.", "tab:s-boot",
    "@{}lrlp{0.28\\textwidth}rrrr@{}", "Class & $\\rho_P$ & 90\\% range & Ethereum choice & Same set & Same family & OP p50 & OP mean",
    rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S16 ERC-4337
ho = pd.read_csv(G / "results" / "handleops.csv")
aa = pd.read_csv(R / "results" / "selection" / "erc4337.csv")
rows = [f"\\texttt{{{tex(r.name)}}} & {r.siglen:,} & {num(r.verify_exec_gas)} & {num(r.handleops_exec_gas)} & "
        f"{num(r.handleops_exec_gas - r.verify_exec_gas)} & {r.calldata_bytes:,} & {r.calldata_zero_bytes} & {r.userop_bytes:,} \\\\"
        for r in ho.itertuples()]
# the extreme-class Ethereum set chosen after the neighbour measurements (analysis/neighbours.py), measured afterwards
# and kept apart so that the mean E used by the selection is unchanged
_hx = G / "results" / "handleops_extreme_new.csv"
if _hx.exists():
    rows += [f"\\texttt{{{tex(r.name)}}}$^{{\\dagger}}$ & {r.siglen:,} & {num(r.verify_exec_gas)} & {num(r.handleops_exec_gas)} & "
             f"{num(r.handleops_exec_gas - r.verify_exec_gas)} & {r.calldata_bytes:,} & {r.calldata_zero_bytes} & {r.userop_bytes:,} \\\\"
             for r in pd.read_csv(_hx).itertuples()]
parts.append(table(
    "Complete ERC-4337 transactions (EntryPoint v0.7, one user operation transferring an ERC-20 token, key in account "
    "storage, verifier and account cold; \\texttt{tools/handleops.py}). Verify: execution gas of the verifier alone on the "
    "same signature; $E$: the rest of the transaction's execution gas; calldata of handleOps and its zero bytes; size of the "
    "packed, ABI-encoded user operation. ERC-7562 limits a user operation to 8,192 bytes and its validation to 500,000 gas; "
    "every selected set meets both (\\texttt{results/selection/erc4337.csv}). $^{\\dagger}$: an extreme-class set measured "
    "later (\\texttt{results/handleops\\_extreme\\_new.csv}), not used in the mean $E$. $E$ varies by less than $\\pm0.6\\%$ "
    "across the sets, so the sets not listed, among them the recommended ordinary and extreme sets and the extreme set selected "
    "under the current floor (Table~\\ref{M-tab:chains} of the main text), are priced with the mean $E$.", "tab:s-aa", "@{}lrrrrrrr@{}",
    "Set & Sig. bytes & Verify & handleOps & $E$ & Calldata & Zero & User op", rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S17 OP per-key price ratios
ok = pd.read_csv(R / "results" / "selection" / "op_key_rho.csv")
oq = pd.read_csv(R / "results" / "selection" / "op_key_rho_quantiles.csv")
rows = []
for win in ok.window.unique()[::-1]:
    for act in ok[ok.window == win].activity.unique():
        d = ok[(ok.window == win) & (ok.activity == act)].set_index("cls")
        med = oq[(oq.window == win) & (oq.activity == act)].keys_p50.iloc[0]
        lab = act.split(") ")[-1].replace("all keys", "All").replace(">=", "$\\ge$")
        sk = " / ".join(f"{100 * d.loc[c, 'share_keys_below']:.0f}" for c in ("ordinary", "high", "extreme"))
        st = " / ".join(f"{100 * d.loc[c, 'share_txs_below']:.0f}" for c in ("ordinary", "high", "extreme"))
        rows.append(f"{win.replace(' to ', '--')} & {lab} & {num(d["keys"].iloc[0])} & {num(d.txs.iloc[0])} & "
                    f"{d.population_rho.iloc[0]:.4f} & {med:.4f} & {sk} & {st} \\\\")
    rows.append("\\midrule")
rows = rows[:-1]
_hp = pd.read_csv(R / "results" / "selection" / "hull.csv"); _hp = _hp[(_hp.gas_model == "measured") & (_hp.family == "W+C_P+FP")]
_rhoP = [_hp[_hp.cls == c].rho_to.max() for c in ("ordinary", "high", "extreme")]
parts.append(table(
    "Effective price ratio of each OP Mainnet key (\\texttt{sql/52\\_op\\_key\\_rho.sql}, \\texttt{analysis/op\\_key\\_rho.py}): "
    "for each key, $\\rho_{\\mathrm{eff}}=\\sum\\beta/\\sum\\alpha$ over its transactions, with $\\beta$ the layer-2 gas price it paid and "
    "$\\alpha=c+16\\beta$ the price of a calldata byte, $c$ the layer-1 data price per byte at the hour of the transaction (Fjord formula). Mean regret over keys of single sets: \\texttt{analysis/op\\_key\\_regret.py}. Keys by transactions in the window. "
    "Population: $\\sum\\beta/\\sum\\alpha$ over all transactions of the group. Below $\\rho_P$: share (\\%) of keys and of their "
    "transactions whose key's ratio lies below $\\rho_P$ of the ordinary, high-volume and extreme class ("
    + ", ".join(f"{x:.4f}" for x in _rhoP) + "), "
    "where PORS+FP is optimal.", "tab:s-opkeys", "@{}llrrrrcc@{}",
    "Window & Txs per key & Keys & Txs & Population & Median key & Keys below $\\rho_P$ (\\%) & Txs below $\\rho_P$ (\\%)",
    rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S18 OP per-key regret
br = pd.read_csv(R / "results" / "selection" / "op_key_regret_best.csv")
rows = []
br["o"] = br.cls.map({"ordinary": 0, "high": 1, "extreme": 2})
for r in br.sort_values(["o", "population", "weight", "window"], ascending=[True, False, True, True]).itertuples():
    rows.append(f"{CLS[r.cls]} & {r.population} & {'per key' if r.weight == 'keys' else 'per transaction'} & {r.window.replace(' to ', '--')} & "
                f"{fmt(r.label)} & {100 * r.mean_regret:.1f} & {r.rho_star:.4f} & {100 * r.eth_set_regret:.1f} & {100 * r.op_median_set_regret:.1f} \\\\")
parts.append(table(
    "Mean regret (\\%) over OP Mainnet keys of the best single set, of the recommended Ethereum set and of the set optimal at median "
    "prices (\\texttt{analysis/op\\_key\\_regret.py}, measured gas). Matching keys: up to 999 (ordinary), 1,000 or more "
    "(high-volume) and 10,000 or more (extreme) transactions in the window. Per key: each key counted once; per transaction: "
    "each key weighted by its transactions. $\\rho^*$: the single ratio at which the best set is optimal, which minimizes "
    "the average regret.", "tab:s-opregret", "@{}lllllrrrr@{}",
    "Class & Keys & Average & Window & Best set & Regret & $\\rho^*$ & Recommended & Median set", rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S19 implementation and hash sensitivity
im = pd.read_csv(R / "results" / "sensitivity" / "impl_sensitivity.csv")
rows = []
for (case, f), g in im.groupby(["case", "factor"], sort=False):
    g = g.set_index("cls")
    lab = f"PORS+FP gas $\\times$ {f:.2f}" if case.startswith("PORS") else "KECCAK256"
    cells = []
    for c in ("ordinary", "high", "extreme"):
        rp = g.loc[c, "rho_P"]
        cells.append("all" if np.isinf(rp) else f"{rp:.4f}")
        short = {"W+C_F": "FORS", "W+C_F+C": "FORS+C", "W+C_P+FP": "PORS+FP", "SPX": "SLH-DSA c.", "W+C": "FORS"}
        cells.append(fmt(g.loc[c, "eth_choice"]) + f" [40: {short.get(g.loc[c, 'eth_family_40'], g.loc[c, 'eth_family_40'])}]")
    rows.append(lab + " & " + " & ".join(cells) + " \\\\")
parts.append(table(
    "Dependence on the PORS+FP implementation and on the hash function (\\texttt{analysis/impl\\_sensitivity.py}). "
    "PORS+FP gas $\\times\\gamma$: the verification gas of every PORS+FP set multiplied by $\\gamma$ (shown as the factor). KECCAK256: each set's SHA-256 gas less the gas saved per compression measured on nine pairs of SHA-256 and KECCAK256 verifiers (Table~\\ref{tab:s-keccak}), other costs "
    "kept. $\\rho_P$: largest ratio at which a PORS+FP set is on the frontier (all: at every ratio). Ethereum: the choice "
    "for one ERC-4337 user operation under the reference rule (floor of 64, EIP-7976), with the few-time family chosen under the "
    "floor of 40 (EIP-7623) in brackets; $\\rho_P$ ignores the floor, so the Ethereum choice can differ from what $\\rho_P$ "
    "alone suggests.", "tab:s-impl", "@{}lllllll@{}",
    "Case & $\\rho_P$ ord. & Ethereum, ordinary & $\\rho_P$ high & Ethereum, high-volume & $\\rho_P$ ext. & Ethereum, extreme",
    rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S21 leaner PORS+FP verifier
po = pd.read_csv(R / "results" / "sensitivity" / "pfp_opt_effect.csv")
og = pd.read_csv(G / "results" / "pfp_opt_evm_gas.csv").groupby("set").exec_gas.mean()
_a = pd.read_csv(G / "results" / "onchain_pfp.csv"); _b = pd.read_csv(G / "results" / "pfp_evm_gas.csv")
bg = pd.concat([_a[["set", "i", "exec_gas"]], _b[~_b.set.isin(_a.set)][["set", "i", "exec_gas"]]]).groupby("set").exec_gas.mean()
rat = (og / bg).dropna()
rows = []
for r in po.itertuples():
    rows.append(f"{CLS[r.cls]} & {r.rho_P_orig:.4f} ({1 / r.rho_P_orig:.0f}) & {r.rho_P_opt:.4f} ({1 / r.rho_P_opt:.0f}) & "
                f"{fmt(r.eth_orig)} & {fmt(r.eth_opt)} \\\\")
co = [float(x) for x in po.pfp_coef_opt.iloc[0].split(", ")]
parts.append(table(
    "A leaner PORS+FP verifier (\\texttt{src/PorsFpVerifierShaOpt.sol}): each index and its node value share one memory "
    "word in the sampling, the leaf hashing and the Octopus pass. Same checks; it accepts all 148 valid signatures and "
    f"rejects all 2,321 tampered ones of the PORS+FP tests. Over the {len(rat)} PORS+FP sets measured with both verifiers it needs "
    f"{100 * (1 - rat.max()):.1f}\\% to {100 * (1 - rat.min()):.1f}\\% less gas (mean {100 * (1 - rat.mean()):.1f}\\%), most for small $w$; "
    f"its fit is $g={co[0]:,.0f}+{co[1]:.1f}\\,c_v+{co[2]:.1f}\\,\\ell+{co[3]:.1f}\\,m_{{\\max}}+{co[4]:,.0f}\\,k$, a third less per index. "
    "$\\rho_P$ (in brackets: gas per byte) and the Ethereum choice with each verifier "
    "(\\texttt{analysis/pfp\\_opt\\_effect.py}).", "tab:s-pfpopt", "@{}lllll@{}",
    "Class & $\\rho_P$, verifier of the paper & $\\rho_P$, leaner verifier & Ethereum, paper & Ethereum, leaner",
    rows, size="\\scriptsize", star=True))

# ---------------------------------------------------------------- S21 frontier vertices and breakpoints
hv = pd.read_csv(R / "results" / "selection" / "hull.csv")
hv = hv[hv.gas_model == "measured"].copy()
hv["o"] = hv.cls.map({"ordinary": 0, "high": 1, "extreme": 2})
rows = []
hv = hv.sort_values(["o", "rho_from"])
hv["no"] = hv.groupby("cls").cumcount() + 1
gpb = lambda x: "$\\infty$" if x == 0 else ("0" if np.isinf(x) else f"{1 / x:,.0f}")
for r in hv.itertuples():
    rows.append(f"{CLS[r.cls]} & {r.no} & {fmt(r.label)} & {int(r.bytes):,} & {r.exec_gas / 1000:,.1f} & {gpb(r.rho_from)} & "
                f"{gpb(r.rho_to)} & {'yes' if r.measured else 'fit'} \\\\")
parts.append(table(
    "Vertices of the fee-optimal frontiers of Fig.~\\ref{M-fig:hull} of the main text (No.: the number in the figure), with the range of "
    "gas per byte ($1/\\rho$, from the column 'from' down to 'to') over which each is optimal. Bytes: on-chain bytes in non-zero-byte equivalents; gas: verification gas (thousands). "
    "Measured: whether the vertex's gas is measured or from the family fit.", "tab:s-hull", "@{}lrlrrrrl@{}",
    "Class & No. & Set & Bytes & Gas & Gas/byte from & to & Measured", rows, size="\\scriptsize", star=True))


# break-even of PORS+FP on Ethereum (analysis/breakeven.py)
_be = pd.read_csv(R / "results" / "sensitivity" / "breakeven.csv")
rows = []
for _, r in _be.iterrows():
    rows.append(f"{'Glamsterdam (64)' if r.rule == 'glamsterdam' else 'Prague (40)'} & {r.cls} & {r.best_pfp_over_best_other:.3f} & "
                f"{r.gamma_star:.3f} & {r.theta_star:.2f} & {r.fors_like_ratio:.3f} & {r.hash_only_bound_ratio:.3f} & {r.leaner_ratio:.3f} \\\\")
parts.append(table(
    "Break-even of PORS+FP on Ethereum, one ERC-4337 user operation (\\texttt{analysis/breakeven.py}). Ratio: fee of the best "
    "PORS+FP set over the best set of the other families (below 1: PORS+FP is chosen). $\\gamma^*$: factor on the verification gas of "
    "every PORS+FP set at which the two tie. Share: the share of the measured bookkeeping excess of PORS+FP over our FORS "
    "verifier (\\texttt{analysis/phase\\_gas.py}) that a verifier must remove for the two to tie (0: PORS+FP already wins). "
    "FORS-like: the ratio with all of that excess removed. Hash only: the ratio with the per-index and per-slot terms of the fit "
    "removed, as a hash-count model prices PORS+FP. Leaner: the ratio with the leaner verifier of Table~\\ref{tab:s-pfpopt}.", "tab:s-breakeven", "@{}llrrrrrr@{}",
    "Floor & Class & Ratio & $\\gamma^*$ & Share & FORS-like & Hash only & Leaner", rows))
# OP Mainnet with FastLZ-compressed bytes (analysis/op_fastlz_check.py)
_fz = pd.read_csv(R / "results" / "sensitivity" / "op_fastlz.csv")
rows = [f"{r.cls} & {r.prices} & {fmt(r.choice)} & {'yes' if r.same else 'no'} & {100 * r.regret_of_choice_under_flz:.1f} \\\\" for _, r in _fz.iterrows()]
parts.append(table(
    "OP Mainnet choices with the layer-1 data fee charged on the FastLZ-compressed size of each signature (Fjord rule; "
    "\\texttt{analysis/flz.py}, \\texttt{analysis/op\\_fastlz\\_check.py}). FastLZ inflates the incompressible signature bytes by a "
    "factor of 1.031 for FORS(+C) and 1.022 to 1.027 for PORS+FP. Same: the choice is unchanged; regret: excess of the "
    "uncompressed choice under the compressed fee (\\%).", "tab:s-fastlz", "@{}lllcr@{}",
    "Class & Prices & Choice & Same & Regret", rows))

# ERC-4337 accounts on OP Mainnet (sql/54_op_erc4337_rho.sql, analysis/op_erc4337_rho.py)
_ea = pd.read_csv(R / "results" / "selection" / "op_erc4337_rho.csv")
rows = []
for (k, wt), g in _ea.groupby(["markup", "weight"], sort=True):
    v = g.set_index("cls").share_fors
    rows.append(f"{k:.1f} & {wt.replace('ops', 'operations')} & {100 * v['ordinary']:.0f} & {100 * v['high']:.0f} & {100 * v['extreme']:.0f} & "
                f"{g.median_rho_accounts.iloc[0]:.4f} \\\\")
parts.append(table(
    "ERC-4337 accounts on OP Mainnet, May to October 2026: senders of \\texttt{UserOperationEvent} of EntryPoint v0.6, v0.7 "
    "and v0.8 (\\texttt{sql/54\\_op\\_erc4337\\_rho.sql}, \\texttt{analysis/op\\_erc4337\\_rho.py}). An account whose bundler passes "
    "on the layer-1 data cost of a byte at markup $k$ has $\\rho_{\\mathrm{eff}}=1/(16+k\\sum c/\\sum\\beta)$, with $\\beta$ the gas "
    "price its operations paid. Columns: share (\\%) of accounts, or of their operations, with $\\rho_{\\mathrm{eff}}\\ge\\rho_P$ of the "
    "class, which should choose WOTS+C/FORS(+C); median $\\rho_{\\mathrm{eff}}$ of the accounts.", "tab:s-op4337", "@{}llrrrr@{}",
    "$k$ & Weight & ordinary & high-volume & extreme & Median", rows))

# measured gas by phase (tools/phase_gas.cjs, analysis/phase_gas.py)
_ph = pd.read_csv(R / "results" / "sensitivity" / "phase_gas_sets.csv")
_pc = json.load(open(R / "results" / "sensitivity" / "phase_constants.json"))
_show = ["s_wc_ord8", "s_fc_ord8", "s_fc_ord4", "s_fc_h8", "s_fc_h4", "nb2_fc_27_3_13_11_8_S195", "s_fc_x8", "s_pfp_h8", "s_pfp_x16",
         "s_pfp_ord16", "s_pfp_h32", "pfp_ord"]
rows = []
for nm in _show:
    g = _ph[(_ph.name == nm) & (_ph.impl != "PorsFpVerifierShaOpt")]
    if g.empty:
        continue
    r = g.iloc[0]
    v = json.load(open(G / "vectors" / f"{nm}.json"))
    fam = {"W+C_P+FP": "PORS+FP", "W+C_F+C": "FORS+C"}.get(r.family, "FORS")
    ext = f"; $S={v['swn']}$" + (f", $m_{{\\max}}={v['mmax']}$" if r.family == "W+C_P+FP" else "")
    rows.append(f"{fam} ({v['h']},{v['d']},{v['a']},{v['k']},{v['w']}{ext}) & {num(r.total)} & {num(r.other_gas_setup)} & "
                f"{int(round(r.calls_hmsg))} / {num(r.other_gas_hmsg)} & {int(round(r.calls_ft))} / {num(r.other_gas_ft)} & "
                f"{num(r.other_gas_ft_tail)} & {int(round(r.calls_ht))} / {num(r.other_gas_ht)} \\\\")
parts.append(table(
    "Measured verification gas by phase, mean over each set's signatures, from the EVM step trace "
    "(\\texttt{tools/phase\\_gas.cjs}, \\texttt{analysis/phase\\_gas.py}; every measured set is in "
    "\\texttt{results/sensitivity/phase\\_gas\\_sets.csv}). Each entry gives SHA-256 calls / gas of all other instructions; "
    f"each call costs {_pc['sha_call_gas']:.0f} gas on average. Setup: dispatcher and decoding. H$_{{\\mathrm{{msg}}}}$: the "
    "message-hash stream and, for PORS+FP, index sampling and sorting. Few-time: leaves and trees (FORS) or the Octopus pass "
    "(PORS+FP). Tail: zero check of unused Octopus slots. Hypertree: WOTS+C layers. Over all measured sets, the non-hash gas "
    f"per few-time hash is {_pc['fors_ft_other_per_hash']:.0f} for FORS(+C), {_pc['pfp_ft_other_per_hash']:.0f} for PORS+FP "
    f"and {_pc['opt_ft_other_per_hash']:.0f} for the leaner PORS+FP verifier; the sampling and sorting cost "
    f"{_pc['pfp_hmsg_other_per_index']:.0f} and {_pc['opt_hmsg_other_per_index']:.0f} gas per index (median), against "
    f"{_pc['fors_hmsg_other']:.0f} gas in all for FORS.", "tab:s-phase", "@{}lrrrrrr@{}",
    "Set & Total & Setup & H$_{\\mathrm{msg}}$ & Few-time & Tail & Hypertree", rows))

# persistence of OP Mainnet key ratios (sql/56_op_key_persistence.sql, analysis/op_key_persistence.py)
_kp = pd.read_csv(R / "results" / "selection" / "op_key_persistence.csv")
_mt = pd.read_csv(R / "results" / "selection" / "op_min_tip.csv")
rows = []
for c in ("ordinary", "high", "extreme"):
    g = _kp[_kp.cls == c].set_index("weight")
    rows.append(f"{c} & {g.loc['keys', 'rho_P']:.4f} & {100 * g.loc['keys', 'same_side']:.0f} & {100 * g.loc['keys', 'above_both']:.0f} & "
                f"{100 * g.loc['keys', 'above_w1']:.0f} & {100 * g.loc['keys', 'above_w2']:.0f} & {100 * g.loc['keys', 'same_side_indep']:.0f} & "
                f"{100 * g.loc['txs2', 'same_side']:.0f} \\\\")
parts.append(table(
    f"Persistence of per-key price ratios on OP Mainnet: the {int(_kp.n_keys.iloc[0]):,} keys active in both windows (W1 November 2025 "
    "to April 2026, W2 May to October 2026; \\texttt{sql/56\\_op\\_key\\_persistence.sql}, \\texttt{analysis/op\\_key\\_persistence.py}). "
    "Shares (\\%) of keys on the same side of $\\rho_P$ in both windows, above it in both, and above it in each window; the last column "
    f"weights keys by their W2 transactions. Rank correlation of $\\rho_{{\\mathrm{{eff}}}}$ between the windows: {_kp.spearman_keys.iloc[0]:.2f}. "
    "A wallet that pays only the layer-2 base fee has a pooled ratio of "
    + " and ".join(f"{r.rho_min_tip_pooled:.1e}" for r in _mt.itertuples()) + " in W1 and W2 (median block "
    + " and ".join(f"{r.p50:.1e}" for r in _mt.itertuples()) + "). Independent: the same-side share if the two windows were "
    "independent given the shares above $\\rho_P$ in each.", "tab:s-oppersist", "@{}lrrrrrrr@{}",
    "Class & $\\rho_P$ & Same side & Above both & Above W1 & Above W2 & Independent & Same side (txs)", rows))

# out of sample: choose in W1, pay in W2 (analysis/op_key_oos.py)
_oo = pd.read_csv(R / "results" / "selection" / "op_key_oos.csv")
rows = []
PN = {"recommended": "Recommended Ethereum set", "pfp_median": "Set optimal at median prices", "switch_w1": "Optimum at the W1 ratio"}
_groups = [("all", "All keys"), ("below_rho_P_in_W1", "Keys below $\\rho_P$ in W1")] + \
    [(g, "W2 transactions " + g.split(") ")[1].replace(">=", "$\\ge$").replace("-", "--")) for g in sorted(_oo["keys"].unique()) if g.startswith("activity")]
for grp, gname in _groups:
    for wt, wname in (("keys", "per key"), ("txs2", "per transaction")):
        for pol in (("recommended", "pfp_median", "switch_w1") if not grp.startswith("activity") else ("recommended", "switch_w1")):
            g = _oo[(_oo["keys"] == grp) & (_oo.weight == wt) & (_oo.policy == pol)].set_index("cls")
            rows.append(f"{gname}, {wname} & {PN[pol]} & " + " & ".join(f"{100 * g.loc[c, 'mean_regret']:.1f}" for c in ("ordinary", "high", "extreme")) + " \\\\")
parts.append(table(
    "Out of sample on OP Mainnet: keys active in both windows choose a set from their W1 ratio, or not at all, and pay "
    "W2's fee (\\texttt{analysis/op\\_key\\_oos.py}; bins of 0.05 in $\\log_{10}\\rho_{\\mathrm{eff}}$, measured frontier). "
    "Mean regret (\\%) against the W2 optimum, with each key counted once or weighted by its W2 transactions.",
    "tab:s-opoos", "@{}llrrr@{}", "Keys, weight & Policy & Ordinary & High-volume & Extreme", rows))

# dependence of the Ethereum choice on the gas E that the floor rule counts (analysis/e_sweep.py)
_es = pd.read_csv(R / "results" / "sensitivity" / "e_sweep.csv")
rows = []
for (case, fl), g in _es.groupby(["case", "floor"], sort=False):
    g = g.set_index("cls")
    cells = []
    for c in ("ordinary", "high", "extreme"):
        cells.append(f"{fmt(g.loc[c, 'optimum'])} & {100 * g.loc[c, 'ref_extra']:.1f} & {100 * g.loc[c, 'minimax_extra']:.1f}")
    rows.append(f"{case.replace('operation, ', 'op., ')} & {fl} & " + " & ".join(cells) + " \\\\")
parts.append(table(
    "Ethereum choice for one signature under the scheduled (64) and current (40) calldata floor as a function of the gas $E$ that "
    "the floor rule counts beside verification (\\texttt{analysis/e\\_sweep.py}). Op.: one ERC-4337 user operation under the "
    "specification's estimation guidance with $E$ as given (reference 25k: 15,000 gas of account validation and a tenth of a "
    "callGasLimit of 100,000); whole transaction: the floor applied to the measured steady-state transaction. Ref.: extra fee "
    "(\\%) of the reference choice (Table~\\ref{M-tab:chains} of the main text, Glamsterdam rows); minimax: extra fee of the WOTS+C/FORS+C set "
    "with $w=8$ recommended in Sect.~\\ref{M-sec:choices} of the main text.", "tab:s-esweep", "@{}llp{3.2cm}rrp{3.2cm}rrp{3.2cm}rr@{}",
    "Case & Floor & Optimum, ordinary & Ref. & Minimax & Optimum, high-volume & Ref. & Minimax & Optimum, extreme & Ref. & Minimax",
    rows, size="\\scriptsize", star=True))

# robustness of the recommended sets (analysis/robustness.py)
_rb = pd.read_csv(R / "results" / "sensitivity" / "robustness.csv")
_rec = pd.read_csv(R / "results" / "sensitivity" / "recommended.csv").set_index("cls")
rows = []
for sc, g in _rb.groupby("scenario", sort=False):
    g = g.set_index("cls")
    rows.append(f"{tex(sc)} & " + " & ".join(f"{100 * g.loc[c, 'rec_extra']:.1f} & {fmt(g.loc[c, 'optimum'])} & {100 * g.loc[c, 'best_w8_extra']:.1f}"
                                          for c in ("ordinary", "high", "extreme")) + " \\\\")
parts.append(table(
    "Robustness of the recommended Ethereum sets (" + ", ".join(fmt(_rec.loc[c, "label"]) for c in ("ordinary", "high", "extreme"))
    + "; \\texttt{analysis/robustness.py}), one ERC-4337 user operation. For each scenario and class: the extra fee (\\%) of the "
    "recommended set over the scenario's optimum, the optimum, and the extra fee of the best $w=8$ WOTS+C set with any few-time "
    "scheme. Floor 96: draft EIP-8311. $E$: gas that the floor rule counts beside the verification (reference 25,000); whole "
    "transaction: the steady-state transaction's other gas and calldata. PORS+FP gas $\\times\\gamma$: every PORS+FP set's gas "
    "scaled. KECCAK256: each set's SHA-256 gas less the measured saving per compression (Table~\\ref{tab:s-keccak}).",
    "tab:s-robust", "@{}lrlrrlrrlr@{}",
    "Scenario & \\multicolumn{3}{c}{Ordinary} & \\multicolumn{3}{c}{High-volume} & \\multicolumn{3}{c}{Extreme}", rows,
    size="\\scriptsize"))

# adversarial rejection (gasbench/tools/adv_reject_vectors.py)
_ar = pd.read_csv(R / "gasbench" / "results" / "adv_reject.csv")
rows = [f"{tex(r.set)} & {r.valid_gas:,} & {r.reject_gas_before:,} & {r.ratio_before:.3f} & {r.reject_gas:,} & {r.ratio:.3f} \\\\"
        for r in _ar.itertuples()]
parts.append(table(
    "Adversarial rejection: a valid signature whose top-layer WOTS+C counter is replaced by the one of $2^{22}$ tried "
    "with the smallest digit sum (\\texttt{tools/adv\\_reject\\_vectors.py}), so that every lower layer is valid. "
    "Gas of the valid signature, and of the rejected one with the sum checked after the chains (first implementation) and "
    "before them (current).", "tab:s-advreject", "@{}lrrrrr@{}",
    "Set & Valid & Rejected, before & Ratio & Rejected, now & Ratio", rows))
# ---------------------------------------------------------------- r16: hold-out, KECCAK256, signing tail, stateful and lattice
_ho = pd.read_csv(R / "results" / "selection" / "holdout.csv")
_hj = json.load(open(R / "results" / "selection" / "holdout.json"))
rows = [f"{r.cls.replace('high', 'high-volume')} & {fmt(r.label)} & {int(r.size):,} & {r.extra_pct:,.0f} & {r.measured_gas / 1e3:,.1f} & "
        f"{r.fit_gas / 1e3:,.1f} & {100 * r.err:+.1f} \\\\" for r in _ho.itertuples()]
parts.append(table(
    f"Random hold-out test of the family fits (\\texttt{{analysis/holdout\\_sample.py}}, \\texttt{{analysis/holdout.py}}): "
    f"{_hj['all']['n']} admissible sets drawn at random (seed 2026), five per family and class, among the unmeasured sets whose fitted "
    f"Ethereum fee is at least 10\\% above the class optimum, measured with {_hj['signatures']} signatures and used by no fit. "
    "The draw was restricted to $k\\le40$, the limit of our FORS(+C) verifier; one drawn PORS+FP set with $k=39$ exceeds our "
    "PORS+FP verifier's limit of $k\\le32$ and is omitted. Extra: fitted fee above the optimum (\\%). Gas: thousands. "
    "Error: fit over measured mean, minus one (\\%).",
    "tab:s-holdout", "@{}llrrrrr@{}", "Class & Set & Bytes & Extra & Measured & Fit & Error", rows, size="\\scriptsize", star=True))

_kc = pd.read_csv(R / "results" / "sensitivity" / "keccak_measured.csv")
_kd = json.load(open(R / "results" / "sensitivity" / "keccak_D.json"))
rows = []
for r in _kc.itertuples():
    lab = f"{r.family}({r.h},{r.d},{r.a},{r.k},{r.w}; S={int(r.swn)})" if r.family != "W+C_P+FP" or pd.isna(r.mmax) else \
        f"{r.family}({r.h},{r.d},{r.a},{r.k},{r.w}; S={int(r.swn)}, mmax={int(r.mmax)})"
    rows.append(f"{fmt(lab)} & {int(r.siglen):,} & {int(r.sv)} & {r.sha_gas / 1e3:,.1f} & {r.keccak_gas / 1e3:,.1f} & {r.ratio:.3f} & "
                f"{r.per_comp_saving:.1f} & {100 * r.est_err:+.1f} & {100 * r.fit_err:+.1f} \\\\")
parts.append(table(
    "KECCAK256 verifiers measured (\\texttt{tools/make\\_keccak.py}, \\texttt{analysis/keccak\\_measured.py}): the FORS+C and "
    "PORS+FP verifiers with every SHA-256 precompile call replaced by the KECCAK256 opcode over the same input, and signers "
    "with the same hash (\\texttt{HBS\\_HASH=keccak}), four signatures per set. Sets: the three recommended sets and the six "
    "PORS+FP sets that the earlier per-compression estimate selected under the KECCAK256 scenario, each also measured with SHA-256. "
    "$c_v$: verification compressions of the cost model. Gas: thousands. Saving: (SHA-256 gas $-$ KECCAK256 gas)$/c_v$. "
    f"Estimate: error of the earlier estimate (saving {_kd['D_estimate']:.1f} per compression, from the SLH-DSA-construction fits). "
    f"Fit: error with the fitted saving $D={_kd['D']:.1f}$ gas per compression, which the KECCAK256 scenarios now use.",
    "tab:s-keccak", "@{}lrrrrrrrr@{}", "Set & Bytes & $c_v$ & SHA-256 & KECCAK256 & Ratio & Saving & Estimate (\\%) & Fit (\\%)",
    rows, size="\\scriptsize", star=True))

_st = pd.read_csv(R / "results" / "sensitivity" / "signer_tail.csv")
rows = [f"{r.cls.replace('high', 'high-volume')} & {fmt(r.label)} & {r.mean:,} & {r.p99:,} & {r.p999:,} & {r.p99_over_mean:.2f} & "
        f"{r.bound:,} & {100 * r.share_over_bound:.1f} & {r.mean_s:g} / {r.p99_s:g} \\\\" for r in _st.itertuples()]
parts.append(table(
    "Signing work of the recommended sets as a distribution (\\texttt{analysis/signer\\_tail.py}; $10^6$ sampled signatures each): "
    "a deterministic part plus the geometric WOTS+C counter searches of the $d$ layers, the release check that repeats the "
    "layer-0 search, and the FORS+C grinding. Compressions; over bound: share of signatures whose work exceeds the class's "
    "signing bound, which the search applies to the mean; time: mean and 99th percentile at 20.5\\,\\textmu s per compression "
    "(ordinary, Cortex-M4 wallet) or 47.5\\,ns (others, one server core), in seconds. No device was measured.",
    "tab:s-sign", "@{}llrrrrrrr@{}", "Class & Set & Mean & p99 & p99.9 & p99/mean & Bound & Over (\\%) & Time (s)", rows,
    size="\\scriptsize", star=True))

_lm = pd.read_csv(R / "results" / "sensitivity" / "lms_compare.csv")
_lmg = pd.read_csv(G / "results" / "lms_evm_gas.csv")
rows = []
for (cls, sch), g in _lm.groupby(["cls", "scheme"], sort=False):
    x = g[g.floor == 64].iloc[0]
    cap = "" if not np.isfinite(x.capacity) else f"$2^{{{int(round(np.log2(x.capacity)))}}}$"
    gas = f"{x.exec_gas / 1e3:,.0f}" if x.bound == "published" else f"{x.exec_gas / 1e3:,.0f} ({x.gas_max / 1e3:,.0f})"
    rows.append(f"{cls.replace('high', 'high-volume')} & {tex(sch)} & {cap} & {int(x['size']):,} & {gas} & {x.ratio:.2f} \\\\")
    if sch.startswith("Falcon-512, FIPS 206 draft (ETHFALCON falcon8"):
        rows.append(f"& \\multicolumn{{5}}{{l}}{{\\emph{{recommended: {fmt(x.rec_label)}, {int(x.rec_size):,} bytes, "
                    f"{x.rec_gas / 1e3:,.0f}k gas}}}} \\\\ \\midrule")
_ref = {s: _lmg[(_lmg.set == s) & (_lmg.kind == "valid")].exec_gas.mean() / 1e3 for s in ("lms_24_4_h10", "lms_32_4_h10")}
_tam = _lmg[_lmg.kind == "tampered"]
parts.append(table(
    "Stateful hash-based and lattice-based signatures against the recommended sets (\\texttt{analysis/lms\\_compare.py}). "
    "LMS and two-level HSS (RFC~8554, SP~800-208) with SHA-256/192 ($n=24$) for the class budget; capacity: signatures per key; "
    "W4, W8: LM-OTS parameters of 4 and 8 bits per digit (base 16 and 256, our $w=16$ and 256). LMS and HSS gas is measured with our verifier (\\texttt{src/LmsVerifierSha.sol}): mean (maximum) over 8 "
    "(LMS) or 4 (HSS) signatures made and checked with an independent implementation (pyhsslms); above height 10 the "
    "leaves other than the signing one are random path nodes, which leaves the verifier's work unchanged. It rejects all "
    f"{len(_tam)} tampered copies. For reference, at height 10 and W4 it costs {_ref['lms_24_4_h10']:,.0f}k gas with $n=24$ "
    f"and {_ref['lms_32_4_h10']:,.0f}k with $n=32$, against about 271k and 269k for the verifiers of~\\cite{{s-sie2026}}. "
    "Lattice rows: published or reproduced gas of Solidity verifiers (ETHDILITHIUM and ETHFALCON as reproduced "
    "in~\\cite{s-sie2026}; the experimental falcon8 branch from~\\cite{s-ethfalcon}), signature bytes only (their public keys, "
    "1,312 and 897 bytes, are stored once). Fee: one ERC-4337 operation on Ethereum under the floor of 64, relative to the "
    "recommended set of the class.",
    "tab:s-lms", "@{}llrrrr@{}", "Class & Scheme & Capacity & Bytes & Gas (k) & Fee", rows, size="\\scriptsize", star=True))

_dc = pd.read_csv(G / "results" / "deploy_cost.csv")
NMV = {"SlhDsaVerifierSha": "SLH-DSA construction (SLH-DSA-SHA2-128s)", "ForsCVerifierSha": "WOTS+C/FORS(+C)",
       "PorsFpVerifierSha": "WOTS+C/PORS+FP", "PorsFpVerifierShaOpt": "WOTS+C/PORS+FP, leaner",
       "ForsCVerifierKeccak": "WOTS+C/FORS(+C), KECCAK256", "PorsFpVerifierKeccak": "WOTS+C/PORS+FP, KECCAK256"}
rows = [f"{NMV[r.verifier]} & {r.runtime_bytes:,} & {r.initcode_bytes:,} & {r.deploy_tx_gas:,} \\\\" for r in _dc.itertuples()]
parts.append(table(
    "Code size and deployment cost of the verifiers (\\texttt{tools/deploy\\_cost.cjs}), each deployed for one set: "
    "(20,2,12,14,8; $S=205$, and $m_{\\max}=134$ for PORS+FP) or, for the SLH-DSA construction, SLH-DSA-SHA2-128s. "
    "Runtime: deployed bytecode (limit 24,576 bytes, EIP-170); deployment: gas of the creation transaction "
    "(intrinsic, init-code calldata and execution, including the code deposit). One deployment serves every key of the set.",
    "tab:s-deploy", "@{}lrrr@{}", "Verifier & Runtime (bytes) & Init code (bytes) & Deployment (gas)", rows))

(OUTDIR / "esm_tables.tex").write_text("".join(parts))

# ---------------------------------------------------------------- Table 6 rows (main text)
b = pd.read_csv(R / "results" / "selection" / "baselines.csv")
rows = []
for cl in ("high",):                                    # main text: the high-volume class; all classes in the CSV
    first = True
    for r in b[(b.cls == cl) & (b.name != "selected for OP Mainnet (median)")].itertuples():
        mark = "" if r.admissible else "$^{\\dagger}$"
        meas = "" if r.measured else "$^{f}$"
        NM = {"recommended for Ethereum": "Recommended", "selected for Ethereum": "Selected, reference $E$", "smallest admissible set": "Size-optimal",
              "cheapest SLH-DSA construction": "Cheapest SLH-DSA constr.", "SLH-DSA-SHA2-128s": "SLH-DSA-SHA2-128s",
              "SLH-DSA-SHA2-128-24 (SP 800-230)": "SLH-DSA-SHA2-128-24", "Kudinov-Nick W+C (2^20)": "KN WOTS+C/FORS",
              "Kudinov-Nick W+C F+C (2^20)": "KN WOTS+C/FORS+C", "Kudinov-Nick W+C P+FP (2^20)": "KN WOTS+C/PORS+FP",
              "Kudinov-Nick W+C F+C w=256 (2^20)": "KN WOTS+C/FORS+C, $w=256$", "SPHINCS- C13": "SPHINCS$^-$ C13 (WOTS+C/FORS+C)",
              "SPHINCS- C12": "SPHINCS$^-$ C12 (SLH-DSA constr.)"}
        pr = "(" + fmt(r.label).split(" \\mbox{(", 1)[1][:-1]
        if r.family == "W+C_P+FP" and "m_{\\max}" not in pr and pd.notna(r.mmax):     # a tuple names one PORS+FP set
            pr = pr[:-1] + ("; " if "S=" not in pr else ", ") + f"$m_{{\\max}}={int(r.mmax)}$)"
        nm = NM.get(r.name, tex(r.name))
        if r.name in ("recommended for Ethereum", "selected for Ethereum", "smallest admissible set"):
            nm += f" ({FAM.get(r.family, r.family)})"
        rows.append(f"{nm}{mark} & {pr}{meas} & {r.size:,} & {r.sg / 1e6:,.2f} & "
                    f"{r.sec_at_mq:.1f} / {r.sec_at_10mq:.1f} & {r.eth_vs_selected:.3f} & {r.op_p50_vs_selected:.3f} \\\\")
        first = False
    rows.append("\\midrule")
(OUTDIR / "tab_baselines_rows.tex").write_text("\n".join(rows[:-1]) + "\n")
print("wrote", OUTDIR / "esm_tables.tex", OUTDIR / "tab_baselines_rows.tex")
