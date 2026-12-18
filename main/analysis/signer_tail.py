"""Signing work of the recommended sets as a distribution (Sect. 8, Signers; Online Resource 1, Table S-sign).

The signing compressions of a set are a deterministic part plus four geometric searches: the WOTS+C counter of each
of the d layers (success probability nu(S) / w^l per attempt, C_TH1C compressions each), the release check, which
searches the layer-0 counter again and so repeats its number of attempts (upper layers are cached), and the FORS+C
forced-tree grinding (probability 2^-a per attempt, C_HMSG + C_PRFMSG each). We sample one million signatures per
set and report the mean, 99th and 99.9th percentiles in compressions and in seconds at the class's signer: 20.5 us
per compression for the ordinary class (Cortex-M4 wallet, pqm4; bound 97,354 compressions, 2 s) and 47.5 ns for
the high-volume and extreme classes (server; bound 1,052,631 compressions, 50 ms). No device was measured.
Output: results/sensitivity/signer_tail.csv"""
import contextlib, io, math, pathlib, sys
import numpy as np, pandas as pd

R = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "explore"))
with contextlib.redirect_stdout(io.StringIO()):
    import neighbourhood as NB
M = NB.M
T_EMB = (368_575_228 / 106_793) / 168e6
T_CLS = {"ordinary": T_EMB, "high": 47.5e-9, "extreme": 47.5e-9}
BOUND = {"ordinary": 97_354, "high": 1_052_631, "extreme": 1_052_631}
rng = np.random.default_rng(7)
rec = pd.read_csv(R / "results" / "sensitivity" / "recommended.csv")
rows = []
for _, r in rec.iterrows():
    h, d, a, k, w, swn = int(r.h), int(r.d), int(r.a), int(r.k), int(r.w), int(r.swn)
    forced = 1 if r.family == "W+C_F+C" else 0
    m = NB.metrics(r.family, h, d, a, k, w, swn, forced=forced, mmax=None)
    l = M.wots_len(w, wc=True)
    p_w = M._nu(l, swn, w) / w ** l
    c_msg = M.C_HMSG + M.C_PRFMSG
    e_w = d * (1 / p_w) * M.C_TH1C
    e_f = (2 ** (a * forced)) * c_msg if forced else 0.0
    det = m["sg"] - e_w - e_f                      # model sg without the release check
    n = 1_000_000
    att = rng.geometric(p_w, size=(n, d))
    work = det + att.sum(1) * M.C_TH1C + att[:, 0] * M.C_TH1C       # + release check (layer 0 again)
    if forced:
        work = work + rng.geometric(2.0 ** -a, size=n) * c_msg
    q = np.percentile(work, [50, 99, 99.9])
    rows.append(dict(cls=r.cls, label=r.label, sg_model=round(m["sg"] + (1 / p_w) * M.C_TH1C), mean=round(work.mean()),
                     p50=round(q[0]), p99=round(q[1]), p999=round(q[2]), p99_over_mean=round(q[1] / work.mean(), 3),
                     mean_s=round(work.mean() * T_CLS[r.cls], 4), p99_s=round(q[1] * T_CLS[r.cls], 4),
                     p999_s=round(q[2] * T_CLS[r.cls], 4), bound=BOUND[r.cls],
                     share_over_bound=round(float((work > BOUND[r.cls]).mean()), 4),
                     grind_share=round((work.mean() - det) / work.mean(), 3)))
O = pd.DataFrame(rows)
O.to_csv(R / "results" / "sensitivity" / "signer_tail.csv", index=False)
print(O.to_string())
