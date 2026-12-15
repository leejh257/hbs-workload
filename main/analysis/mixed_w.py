"""Per-layer Winternitz parameters: can a hypertree whose layers use different one-time signatures
(WOTS+ with w = 4 or 16, WOTS+C with w = 4 ... 256) lower the fee or the regret?

Every admissible set is split into a few-time part (randomizer, FORS / FORS+C / PORS+FP, H_msg) and d
identical hypertree layers. A mixed set keeps the few-time part and h' = h/d and picks, per layer, one of
the one-time options. Fee, bytes, verification gas and signing cost add up over layers, so:
  - at a single price ratio the best mixed set is never cheaper than the best uniform set unless the
    signing bound C_s binds (knapsack): Proposition 3(a), checked here numerically;
  - over a price interval the minimax regret is not additive, and mixing can lower it: 3(b), measured here.

Gas per layer uses the measured fits (SLH-DSA construction: 363.2 per compression + 70.1 per chain;
WOTS+C: the W+C / W+C_F+C fit of forsc_gas.py). For PORS+FP bases the Octopus bound mmax is kept from the
uniform set, which ties the grinding work to that set's WOTS+C search; mixing changes this only slightly.

Usage : python main/analysis/mixed_w.py
Output: results/selection/mixed_w.csv
"""
import contextlib
import io
import itertools
import os
import pathlib
import sys

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
with contextlib.redirect_stdout(io.StringIO()):
    import selection as S
SP = os.environ["SPHINCS_PARAMS"]
sys.path.insert(0, os.path.join(SP, "tests"))
sys.path.insert(0, os.path.join(SP, "third_party"))
import model as M  # noqa: E402

import spx_fit as _SF
G_SPX = _SF.COEF[1:]
G_WC = (S.FG.COEF[1], S.FG.COEF[2])
TOP = 60
# the per-layer verifier needs lg w to divide 128 (src/MixedVerifierSha.sol): w = 4, 16, 256
OPTS = [("WOTS+", 4), ("WOTS+", 16), ("WOTS+C", 4), ("WOTS+C", 16), ("WOTS+C", 256)]


def layer(kind, w, hp):
    """bytes, verification gas and signing compressions of one hypertree layer of height hp."""
    if kind == "WOTS+":
        l = M.wots_len(w)
        thl = M.compute_th(l)
        sv = M.wots_tw_mean_steps(w, 1) + thl + hp
        sg = 2 ** hp * (l + l * (w - 1) + thl) + (2 ** hp - 1)
        return 16 * hp + 16 * l, G_SPX[0] * sv + G_SPX[1] * l, sg
    l = M.wots_len(w, wc=True)
    thl = M.compute_th(l)
    swn = M.SWN[w] if w in M.SWN else round(l * (w - 1) / 2)
    sv = ((w - 1) * l - swn) + 1 + thl + hp
    search = -(-(w ** l) // M._nu(l, swn, w))
    sg = 2 ** hp * (l + l * (w - 1) + thl) + (2 ** hp - 1) + search
    return 16 * hp + 16 * l + 4, G_WC[0] * sv + G_WC[1] * l, sg


def main():
    c = S.cand[S.cand.sec_at_10x >= 100].copy()
    c["dd"] = c["size"] + S.PK
    c["x"] = S.exec_gas(c)
    # few-time part = uniform set minus its d layers (computed with the same per-layer model)
    own = []
    for _, r in c.iterrows():
        b, g, s = layer("WOTS+" if r.family == "SPX" else "WOTS+C", int(r.w), int(r.h // r.d))
        own.append((r.dd - r.d * b, r.x - r.d * g, r.sg - r.d * s))
    c[["fb", "fg", "fs"]] = np.array(own)
    base = c.sort_values("x").drop_duplicates(["class", "family", "h", "d", "a", "k"])
    rho = {q: S.rho(q)["op"] for q in ("p10", "p50", "p90", "mean")}
    # bases worth mixing: the TOP cheapest few-time + uniform-hypertree sets at any relevant price ratio
    # (a mixed set is within the per-layer range of its base's uniform variants, so a base far from the
    # optimum at every ratio cannot produce a competitive mixed set)
    keep = set()
    for cl in S.CLASSES:
        U = c[c["class"] == cl]
        for rr in (0.0, *rho.values(), 0.01, 1 / 16):
            f = U.dd + rr * U.x
            for _, r in U.loc[f.nsmallest(TOP).index].iterrows():
                keep.add((cl, r.family, r.h, r.d, r.a, r.k))
    base = base[[(r["class"], r.family, r.h, r.d, r.a, r.k) in keep for _, r in base.iterrows()]]
    print(len(base), "bases", flush=True)
    out = []
    for cl in S.CLASSES:
        cs = S.CLASSES_CS[cl] if hasattr(S, "CLASSES_CS") else {"ordinary": 97_354, "high": 1_052_631,
                                                                  "extreme": 1_052_631}[cl]
        B = base[base["class"] == cl]
        U = c[c["class"] == cl]
        mixed = []
        for _, r in B.iterrows():
            d, hp = int(r.d), int(r.h // r.d)
            L = [layer(k, w, hp) for k, w in OPTS]
            for combo in itertools.combinations_with_replacement(range(len(OPTS)), d):
                if len(set(combo)) == 1:
                    continue                                   # uniform sets are in U already
                b = r.fb + sum(L[i][0] for i in combo)
                g = r.fg + sum(L[i][1] for i in combo)
                s = r.fs + sum(L[i][2] for i in combo)
                if s > cs:
                    continue
                mixed.append((f"{r.family}({r.h},{d},{r.a},{r.k}) layers " +
                              "+".join(f"{OPTS[i][0]}{OPTS[i][1]}" for i in combo), b, g))
        Mx = pd.DataFrame(mixed, columns=["set", "dd", "x"])
        Uu = pd.DataFrame({"set": [S.label(r) for _, r in U.iterrows()], "dd": U.dd.values, "x": U.x.values})
        allp = pd.concat([Uu.assign(mixed=False), Mx.assign(mixed=True)], ignore_index=True)
        # (a) single price ratios
        for name, rr in (("bitcoin", 0.0), ("op p50", rho["p50"]), ("op p90", rho["p90"]), ("op mean", rho["mean"]),
                         ("ethereum", 1 / 16)):
            fu = (Uu.dd + rr * Uu.x).min()
            fm = (Mx.dd + rr * Mx.x).min() if len(Mx) else np.inf
            out.append(dict(cls=cl, test="single price", scenario=name, best_uniform=fu, best_mixed=fm,  # best_mixed: best strictly per-layer set

                            mixed_gain=round(1 - min(fm, fu) / fu, 5)))
        # (b) minimax regret over the OP interval (Proposition 2: endpoints and hull breakpoints suffice;
        #     a dense grid is used here because the hull of the enlarged set differs)
        for name, hi in (("op p10-p90", rho["p90"]), ("op p10-mean", rho["mean"])):
            grid = np.linspace(rho["p10"], hi, 801)
            F = allp.dd.values[:, None] + allp.x.values[:, None] * grid[None, :]
            R = (F / F.min(0)).max(1) - 1
            Fu = F[~allp.mixed.values]
            Ru = (Fu / Fu.min(0)).max(1) - 1        # regret against the uniform optimum only
            i, j = int(np.argmin(R)), int(np.argmin(Ru))
            # regret of the best mixed set measured against the uniform optimum (the paper's baseline)
            Rm_vs_u = (F / Fu.min(0)).max(1) - 1
            k = int(np.argmin(Rm_vs_u))
            out.append(dict(cls=cl, test="minimax regret", scenario=name,
                            best_uniform=round(float(Ru[j]), 4), best_uniform_set=Uu.set.iloc[j],
                            best_mixed=round(float(Rm_vs_u[k]), 4), best_mixed_set=allp.set.iloc[k],
                            mixed_gain=round(float(Ru[j] - Rm_vs_u[k]), 4)))
        print(cl, len(Mx), "mixed sets", flush=True)
    o = pd.DataFrame(out)
    o.to_csv(S.OUT / "mixed_w.csv", index=False)
    print(o.to_string(index=False))


if __name__ == "__main__":
    main()
