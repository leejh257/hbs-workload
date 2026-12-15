"""ESM table of the differential fuzzing (gasbench/results/fuzz_evm.csv): per verifier configuration, cases,
changed inputs, agreement with the expected verdict, changed inputs accepted, share of rejections that revert, and
the largest gas of a rejected input relative to the largest gas of a valid one. Writes the LaTeX rows to stdout."""
import pathlib, sys
import pandas as pd
R = pathlib.Path(__file__).resolve().parents[1]
f = pd.read_csv(R / "gasbench/results/fuzz_evm.csv")
names = {"ForsCVerifierSha": "WOTS+C/FORS(+C)", "PorsFpVerifierSha": "WOTS+C/PORS+FP", "PorsFpVerifierShaOpt": "WOTS+C/PORS+FP, leaner",
         "MixedVerifierSha": "per-layer", "SlhDsaVerifierSha": "SLH-DSA construction"}
rows = []
for (b, impl), g in f.groupby(["base", "impl"], sort=False):
    v, r = g[g.expected == 1].exec_gas.max(), g[g.expected == 0].exec_gas.max()
    rows.append(f"{names[impl]} & \\texttt{{{b.replace('_', chr(92)+'_')}}} & {len(g):,} & {g.changed.sum():,} & "
                f"{(g.evm == g.expected).sum():,} & {((g.evm == 1) & (g.changed == 1)).sum()} & "
                f"{100 * g[g.expected == 0].reverted.mean():.0f} & {r / v:.2f} \\\\")
rows.append(f"\\midrule\nAll & & {len(f):,} & {f.changed.sum():,} & {(f.evm == f.expected).sum():,} & "
            f"{((f.evm == 1) & (f.changed == 1)).sum()} & {100 * f[f.expected == 0].reverted.mean():.0f} & \\\\")
print("\n".join(rows))
