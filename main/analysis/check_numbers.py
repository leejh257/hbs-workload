"""Check the numbers quoted in the manuscript and its supplement against the result files.

Usage: python analysis/check_numbers.py MAIN.pdf ESM.pdf
Each check recomputes a value from results/ or gasbench/results/, formats it as the text does, and looks for
that string in the PDF text (whitespace and line breaks ignored). Prints OK, MISSING (value not found in the text,
so the text differs or no longer states it) or a computed mismatch, and a summary.
"""
import json
import re
import subprocess
import sys
import pathlib

import numpy as np
import pandas as pd

R = pathlib.Path(__file__).resolve().parents[1]
G = R / "gasbench" / "results"
SEL = R / "results" / "selection"


def pdftext(p):
    t = subprocess.run(["pdftotext", "-q", p, "-"], capture_output=True, text=True).stdout
    t = t.replace("-\n", "").replace("−", "-").replace("–", "-")
    return re.sub(r"\s+", " ", t)


MAIN, ESM = pdftext(sys.argv[1]), pdftext(sys.argv[2])
res = []


def check(name, strings, where="main"):
    text = {"main": MAIN, "esm": ESM, "any": MAIN + ESM}[where]
    strings = [strings] if isinstance(strings, str) else strings
    def found(s):        # anchored: a number may not continue a longer number ("199" does not match "1997")
        s = re.sub(r"\s+", " ", s)
        pre = r"(?<![\d.,])" if s[:1].isdigit() else ""
        post = r"(?!\d|[.,]\d)" if s[-1:].isdigit() else ""
        return re.search(pre + re.escape(s) + post, text) is not None
    miss = [s for s in strings if not found(s)]
    res.append((name, "OK" if not miss else "MISSING " + " | ".join(miss)))


def pct(x, d=1):
    return f"{100 * x:.{d}f}"


# ---- measured sets and tests
ma = pd.read_csv(SEL / "measured_all.csv")
check("measured sets and signatures", [f"{ma.set.nunique()} parameter sets", f"{int(ma.n.sum()):,} signatures"])
iv = pd.read_csv(G / "indep_verify.csv")
check("independent verifier", [f"{(iv.field == 'valid').sum():,} valid", f"{(iv.field != 'valid').sum():,} invalid"])
ac = pd.read_csv(G / "acvp_spx_evm.csv")
assert ac.agree.all()
check("ACVP", [f"the {ac.expected.sum()} valid and rejects the {len(ac) - ac.expected.sum()} invalid signature-verification cases"])
tam = sum(pd.read_csv(G / f).rejected.sum() for f in ("tamper_spx_evm.csv", "tamper_forsc_evm.csv", "tamper_pfp_evm.csv", "tamper_mixed_evm.csv")
          if (G / f).exists())
check("tamper total", f"{tam:,}", "any")

# ---- fits
fc = pd.read_csv(SEL / "fit_coefficients.csv")
_c = {(r.fit, r.term): r.coef for r in fc.itertuples()}
check("fit coefficients in text", [f"{_c[('WC','intercept')]:,.0f}", f"{_c[('WC','sv')]:.1f}", f"{_c[('WC','chains')]:.1f}",
                                   f"{abs(_c[('PF','intercept')]):,.0f}", f"{_c[('PF','sv')]:.1f}", f"{_c[('PF','chains')]:.1f}",
                                   f"{_c[('PF','mmax')]:.1f}", f"{_c[('PF','k')]:,.0f}", f"{_c[('SPX','intercept')]:,.0f}",
                                   f"{_c[('SPX','sv')]:.1f}", f"{_c[('SPX','chains')]:.1f}"])
check("largest leave-one-set-out errors", [f"{100 * fc[fc.fit == 'WC'].max_loo.iloc[0]:.1f}% and {100 * fc[fc.fit == 'PF'].max_loo.iloc[0]:.1f}%"])

# ---- frontier
hv = pd.read_csv(SEL / "hull.csv"); hv = hv[hv.gas_model == "measured"]
rp = {c: hv[(hv.cls == c) & (hv.family == "W+C_P+FP")].rho_to.max() for c in ("ordinary", "high", "extreme")}
check("rho_P", [f"{rp['ordinary']:.4f}", f"{rp['high']:.4f}", f"{rp['extreme']:.4f}"], "any")
check("rho_P in gas per byte", [f"{1 / rp['ordinary']:.0f}", f"{1 / rp['high']:.0f}", f"{1 / rp['extreme']:.0f}"])
eth = {c: hv[(hv.cls == c) & (hv.rho_from <= 1 / 16) & (hv.rho_to >= 1 / 16)].iloc[0] for c in ("ordinary", "high", "extreme")}
check("certificate factors", [f"{1 / 16 / eth['ordinary'].rho_from:.1f}", f"{1 / 16 / eth['high'].rho_from:.2f}",
                              f"{1 / 16 / eth['extreme'].rho_from:.2f}", f"{eth['extreme'].rho_to * 16:.1f}"])

# ---- target sum, constructions (analysis/extra_numbers.py)
xn = json.load(open(SEL / "extra_numbers.json"))   # written by analysis/extra_numbers.py
if xn:
    # exact values sit in Online Resource 1, Table S23; the main text gives rounded ranges
    ts = [float(xn[f"TS{i}"]) for i in (1, 2, 3)]; mb = [float(xn[f"MAINBEST{i}"]) for i in (1, 2, 3)]
    sp = [float(xn[f"SPX{i}"]) for i in (1, 2, 3)]
    check("target sum, same parameters (Table S23)", [f"{v:.1f}" for v in ts], "esm")
    check("target sum, best at mode (Table S23)", [f"{v:.1f}" for v in mb], "esm")
    check("best SLH-DSA construction (Table S23)", [f"{v:.1f}" for v in sp], "esm")
    check("best at mode (Sect. 5.4)", f"{mb[0]:.1f}%, {mb[1]:.1f}% and {mb[2]:.1f}% more")
    pm = [float(xn[f"PMAINBEST{i}"]) for i in (1, 2, 3)]
    check("best at mode, current floor", f"{min(pm):.1f}% to {max(pm):.1f}% more")
    _b = pd.read_csv(SEL / "baselines.csv"); _b = _b[_b.name == "cheapest SLH-DSA construction"].eth_vs_selected - 1
    check("SLH-DSA construction vs recommended", f"{100 * _b.min():.0f}% to {100 * _b.max():.0f}% more")
    check("FORS+C gain (ESM)", f"{xn['FC1']}% to {xn['FC2']}%", "esm")
    check("FORS+C gain, main", f"at most {max(float(xn['FC2']), float(xn['PFC2'])):.1f}% over FORS")
    check("admissible sets", xn["NADM"], "any")

# ---- OP per key
ok = pd.read_csv(SEL / "op_key_rho.csv")
al = ok[ok.activity == "all keys"]
pop = sorted(set(round(x, 3) for x in al.population_rho))
check("OP population ratio", [f"{pop[0]:.3f}", f"{pop[-1]:.3f}"], "any")
kb = al.share_keys_below; tb = al.share_txs_below
check("OP keys below", [f"{pct(kb.min(), 0)}% to {pct(kb.max(), 0)}%", f"{pct(1 - kb.max(), 0)}% to {pct(1 - kb.min(), 0)}%"], "any")
check("OP txs below", f"{pct(tb.min(), 0)}% to {pct(tb.max(), 0)}%", "any")
br = pd.read_csv(SEL / "op_key_regret_best.csv")
o = br[(br.cls == "ordinary") & (br.population == "matching") & (br.weight == "keys")].sort_values("window")
check("OP ordinary regret", [f"{pct(o.mean_regret.iloc[0])}% in the first", f"{pct(o.mean_regret.iloc[1])}% in the second"], "any")
# r16: new checks (hold-out, KECCAK256, signing tail, OP out of sample)
_hj = json.load(open(SEL / "holdout.json"))
check("hold-out", [f"{_hj['all']['n']} admissible sets", f"within {100 * _hj['WOTS+C/PORS+FP']['max_abs']:.1f}%",
                   f"by {100 * _hj['WOTS+C/FORS(+C)']['mean_abs']:.1f}% on average", f"up to {100 * _hj['WOTS+C/FORS(+C)']['max_abs']:.1f}%"])
_kd = json.load(open(R / "results" / "sensitivity" / "keccak_D.json"))
check("KECCAK256 measured", [f"{_kd['ratio_min']:.2f} to {_kd['ratio_max']:.2f} times", f"saving of {_kd['D']:.0f} gas",
                             f"within {100 * _kd['max_fit_err']:.1f}%"])
_lm = pd.read_csv(R / "results" / "sensitivity" / "lms_compare.csv")
_l4 = _lm[(_lm.floor == 64) & _lm.scheme.str.startswith("LMS (") & _lm.scheme.str.contains("w=4")]
_h4 = _lm[(_lm.floor == 64) & _lm.scheme.str.startswith("HSS") & _lm.scheme.str.contains("w=4")]
check("LMS measured", [f"costs {_l4.ratio.min():.2f} to {_l4.ratio.max():.2f} times", f"costs {_h4.ratio.min():.2f} to {_h4.ratio.max():.2f} times"])
_kt = json.load(open(R / "results" / "sensitivity" / "fit_kterm.json"))
check("fit with k term", [f"{_kt['coef'][0]:,.0f}", f"{_kt['coef'][1]:.1f}", f"{_kt['coef'][3]:.1f}",
                          f"{100 * _kt['ordinary_unmeasured_change']['max']:.1f}%"])
_xn = json.load(open(SEL / "extra_numbers.json"))
check("beyond verifier limits", [f"{_xn['NBEYOND']} have", f"{_xn['BEYOND_MIN_EXTRA40']}% more"])
_st = pd.read_csv(R / "results" / "sensitivity" / "signer_tail.csv").set_index("cls")
check("signing tail", [f"mean is {_st.loc['ordinary', 'mean_s']:.2f}", f"percentile {_st.loc['ordinary', 'p99_s']:.2f}",
                       f"{100 * _st.loc['ordinary', 'share_over_bound']:.1f}% of signatures",
                       f"{_st.loc['high', 'p99_over_mean']:.2f} and {_st.loc['extreme', 'p99_over_mean']:.2f}"])

# ---- ERC-4337
ho = pd.read_csv(G / "handleops.csv")
E = ho.handleops_exec_gas - ho.verify_exec_gas
check("ERC-4337 E range (Table S16)", [f"{round(E.min(), -2):,.0f}", f"{E.max():,}"], "esm")
check("ERC-4337 E, rounded", f"about {round(E.mean(), -3):,.0f} gas")
sel = ho[ho.name.str.startswith("s_")]
_hall = pd.concat([pd.read_csv(R / "gasbench" / "results" / f) for f in ("handleops_steady.csv", "handleops_extreme_new.csv", "handleops_selected.csv")])   # selected sets only
check("verifier max over all handleOps runs", f"at most {_hall.verify_exec_gas.max():,} gas")
check("userop sizes (Table S16)", [f"{sel.userop_bytes.min():,}", f"{sel.userop_bytes.max():,}"], "esm")

# ---- OP layer-1 check
lc = pd.read_csv(R / "results" / "bigquery" / "53_op_l1fee_check.csv")
check("L1 model ratio", f"{lc.ratio_of_sums.min():.2f} to {lc.ratio_of_sums.max():.2f}")
check("base-fee share", f"{pct(lc.base_share_of_sums.min(), 2)}% to {pct(lc.base_share_of_sums.max())}%", "any")

# ---- leaner PORS+FP verifier
po = pd.read_csv(R / "results" / "sensitivity" / "pfp_opt_effect.csv").set_index("cls")
check("leaner rho_P", [f"{po.loc['ordinary', 'rho_P_opt']:.4f}", f"{po.loc['high', 'rho_P_opt']:.4f}", f"{po.loc['extreme', 'rho_P_opt']:.4f}"], "esm")
assert (po.eth_orig == po.eth_opt).all()

# ---- bootstrap
bs = pd.read_csv(SEL / "fit_bootstrap_summary.csv")
res.append(("bootstrap summary present", "OK" if len(bs) else "MISSING"))

# ---- differential fuzzing, neighbour measurements, decision-map band, floor regrets
fz = pd.read_csv(G / "fuzz_evm.csv")
assert (fz.evm == fz.expected).all() and not ((fz.evm == 1) & (fz.changed == 1)).any()
_v, _r = fz[fz.expected == 1].groupby(["base", "impl"]).exec_gas.max(), fz[fz.expected == 0].groupby(["base", "impl"]).exec_gas.max()
check("fuzzing", [f"In {len(fz):,} random cases", f"{fz.changed.sum():,} of them", f"at most {(_r / _v).max():.2f} times"])
nb = pd.read_csv(SEL / "neighbours.csv").drop_duplicates(["family", "h", "d", "a", "k", "w", "swn", "mmax"])
check("neighbour measurements", [f"(all {len(nb)} of them)"] if nb.measured.all() else [f"({int(nb.measured.sum())} of {len(nb)};"])
th = pd.read_csv(R / "results" / "decision_map" / "threshold.csv"); _s = th[th.cs >= 2 ** 16]
check("decision-map band", [f"between {_s.rho_star.min():.4f} and", f"{_s.rho_star.max():.3f} for", f"about {1 / _s.rho_star.max():.0f} gas"])   # a float can split the phrase in the PDF text
rg = pd.read_csv(SEL / "regret.csv"); rg = rg[rg.gas_model == "measured"].set_index(["scenarios", "cls"])
_p = rg.loc["ethereum ERC-4337 operation, floors 40 and 64"]; _g = rg.loc["ethereum ERC-4337 operation, floors 64 and 40"]
check("floor regrets", [f"current floor then cost {100 * _p.max_regret_median_optimum.min():.0f}% to {100 * _p.max_regret_median_optimum.max():.0f}% more"])


# ---- ERC-4337 accounts on OP Mainnet (analysis/op_erc4337_rho.py)
ea = pd.read_csv(SEL / "op_erc4337_rho.csv"); e4 = pd.read_csv(R / "results" / "bigquery" / "54_op_erc4337_rho.csv")
_r = lambda k, w: ea[(ea.markup == k) & (ea.weight == w)].share_fors
check("OP ERC-4337 accounts", [f"{int(e4.accounts.sum()):,} accounts", f"{int(e4.ops.sum()):,} user operations",
      f"{pct(_r(1, 'accounts').min(), 0)}% to {pct(_r(1, 'accounts').max(), 0)}% lie above",
      f"{pct(_r(2, 'accounts').min(), 0)}% to {pct(_r(2, 'accounts').max(), 0)}% if it doubles",
      f"{100 * e4.ops_sponsored.sum() / e4.ops.sum():.0f}% of their"], "any")
kp = pd.read_csv(SEL / "op_key_persistence.csv")
check("OP key persistence", [f"{int(kp.n_keys.iloc[0]):,} keys active in both windows",
      f"{100 * kp[kp.weight == 'keys'].same_side.min():.0f}% lie on the same side", f"correlation is {kp.spearman_keys.iloc[0]:.2f}"], "any")
_hc = pd.read_csv(SEL / "model_vs_measured_single.csv").groupby("chain").excess.agg(["min", "max"])
check("hash-count model cost", [f"up to {100 * _hc.loc['ethereum', 'max']:.0f}% more",
      f"{100 * _hc.loc['arbitrum p50', 'min']:.0f}% to {100 * _hc.loc['arbitrum p50', 'max']:.0f}% more",
      f"{100 * _hc.loc['op mean', 'min']:.0f}% to {100 * _hc.loc['op mean', 'max']:.0f}%."])
rb = pd.read_csv(R / "results" / "sensitivity" / "robustness.csv")
_f4064 = rb[~rb.scenario.str.contains("96|KECCAK|PORS")]
_bind = rb[rb.scenario.isin(["floor 64", "E=35k, floor 64", "E=45k, floor 64", "E=65k, floor 64"])]
_x = lambda k: rb[rb.scenario == k].rec_extra
check("robustness", [f"within {100 * _f4064.rec_extra.max():.1f}%", f"within {100 * _bind.rec_extra.max():.1f}% under the scheduled floor",
      f"cost {100 * _x('floor 96').min():.1f}% to {100 * _x('floor 96').max():.1f}% more",
      f"(up to {100 * _x('PORS+FP gas x0.9, floor 64').max():.1f}% extra)",
      f"costs them {100 * _x('KECCAK256, floor 64').min():.1f}% to {100 * _x('KECCAK256, floor 64').max():.1f}%",
      f"costs up to {100 * rb[rb.scenario.isin(['floor 96', 'KECCAK256, floor 64'])].best_w8_extra.max():.1f}% more"])
oo = pd.read_csv(SEL / "op_key_oos.csv")
_k = oo[oo.weight == "keys"]
_r = lambda g, pol: 100 * _k[(_k["keys"].isin(g)) & (_k.policy == pol)].mean_regret
_lo, _hi = ["activity a) 1-9"], [g for g in _k["keys"].unique() if g.startswith("activity") and not g.startswith("activity a")]
check("OP out of sample by activity", [f"({_r(_lo, 'recommended').min():.1f}% to {_r(_lo, 'recommended').max():.1f}% against "
      f"{_r(_lo, 'switch_w1').min():.1f}% to {_r(_lo, 'switch_w1').max():.1f}%",
      f"({_r(_hi, 'switch_w1').min():.1f}% to {_r(_hi, 'switch_w1').max():.1f}% against {_r(_hi, 'recommended').min():.1f}% to "
      f"{_r(_hi, 'recommended').max():.1f}%)"])
rc = pd.read_csv(R / "results" / "sensitivity" / "release_check.csv").set_index("cls")
_ov = (rc.rec_sign_work + rc.check_work) / rc.bound - 1
check("release check", [f"exceed their bounds by {100 * _ov['ordinary']:.1f}% and {100 * _ov['extreme']:.1f}%",
      f"rises from {100 * rc.old_rec_regret['ordinary']:.1f}% to {100 * rc.new_rec_regret['ordinary']:.1f}%",
      f"{-100 * rc.new_vs_old_fee_floor64['extreme']:.1f}% lower"])
pc = json.load(open(R / "results" / "sensitivity" / "phase_constants.json"))
check("phase gas", [f"spends {pc['fors_ft_other_per_hash']:.0f} gas", f"PORS+FP verifier {pc['pfp_ft_other_per_hash']:.0f}",
      f"{100 * pc['pfp_excess_share_min']:.0f}% to {100 * pc['pfp_excess_share_max']:.0f}% (median {100 * pc['pfp_excess_share_median']:.0f}%)"])
be = pd.read_csv(R / "results" / "sensitivity" / "breakeven.csv").set_index(["rule", "cls"])
check("break-even", [f"remove {100 * be.loc[('glamsterdam', 'ordinary'), 'theta_star']:.0f}% and {100 * be.loc[('glamsterdam', 'extreme'), 'theta_star']:.0f}%",
      f"needs {100 * be.loc['prague'].theta_star.min():.0f}% to {100 * be.loc['prague'].theta_star.max():.0f}%"])

# ---- mempool
mp = pd.read_csv(R / "results" / "mempool" / "summary.csv").iloc[0]
check("replacements", f"{mp.sig_per_landed_tx_incl_unlanded:.4f}", "any")

w = max(len(n) for n, _ in res)
bad = 0
for n, r in res:
    print(f"{n:<{w}}  {r}")
    bad += r != "OK"
print(f"\n{len(res) - bad} of {len(res)} checks OK")
