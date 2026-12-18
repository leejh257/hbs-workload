"""KECCAK256 verifiers measured (Sect. 8; Online Resource 1, Table S-keccak).

gasbench/src/{ForsC,PorsFp}VerifierKeccak.sol (tools/make_keccak.py) replace every SHA-256 precompile call of the
SHA-256 verifiers by the KECCAK256 opcode over the same input; the signers switch with HBS_HASH=keccak. For nine
sets (the three recommended sets and the six sets that the per-compression estimate selects under the KECCAK256
scenario) this script pairs the measured Keccak gas with the measured SHA-256 gas of the same set and fits the gas
saved per verification compression, D (least squares through the origin over the nine sets). D replaces the
estimate from the SLH-DSA-construction fits (S.EVM) in robustness.py and impl_sensitivity.py.
Output: results/sensitivity/keccak_measured.csv, keccak_D.json"""
import json, pathlib
import numpy as np, pandas as pd

R = pathlib.Path(__file__).resolve().parents[1]
G = R / "gasbench"
V = lambda n: json.load(open(G / "vectors" / f"{n}.json"))
kf = pd.read_csv(G / "results" / "keccak_forsc_evm_gas.csv")
kp = pd.read_csv(G / "results" / "keccak_pfp_evm_gas.csv")
sf = pd.read_csv(G / "results" / "forsc_evm_gas.csv")
sp = pd.read_csv(G / "results" / "pfp_evm_gas.csv")   # the SHA-256 twins s16_* are measured with the other sets
assert kf.valid.all() and kp.valid.all() and sp.valid.all()


def key(v):
    return (v["family"], v["h"], v["d"], v["a"], v["k"], v["w"], v["swn"], v.get("mmax", 0))


sha_sets = {}
for n in sf.set.unique():                              # SHA-256 W+C_F+C sets, measured earlier
    p = G / "vectors" / f"{n}.json"
    if p.exists():
        sha_sets.setdefault(key(V(n)), n)
rows = []
for K, S_ in ((kf, sf), (kp, sp)):
    for n, g in K.groupby("set"):
        v = V(n)
        if n.startswith("k16_pfp"):
            sn = n.replace("k16_", "s16_")
        else:
            sn = sha_sets[key(v)]
        sha = float(S_[S_.set == sn].exec_gas.mean())
        rows.append(dict(set=n, sha_set=sn, family=v["family"], h=v["h"], d=v["d"], a=v["a"], k=v["k"], w=v["w"],
                         swn=v["swn"], mmax=v.get("mmax"), siglen=v["siglen"], sv=v["model_sv"],
                         keccak_gas=round(float(g.exec_gas.mean()), 1), sha_gas=round(sha, 1),
                         nsig=len(g)))
T = pd.DataFrame(rows)
D = float((T.sha_gas - T.keccak_gas) @ T.sv / (T.sv @ T.sv))
T["per_comp_saving"] = (T.sha_gas - T.keccak_gas) / T.sv
D_EST = 361.4 - 165.7
T["est_keccak_gas"] = T.sha_gas - D_EST * T.sv
T["est_err"] = T.est_keccak_gas / T.keccak_gas - 1
T["fit_err"] = (T.sha_gas - D * T.sv) / T.keccak_gas - 1
T["ratio"] = T.keccak_gas / T.sha_gas
T.to_csv(R / "results" / "sensitivity" / "keccak_measured.csv", index=False)
json.dump(dict(D=D, D_estimate=D_EST, n_sets=len(T), max_fit_err=float(T.fit_err.abs().max()),
               est_err_min=float(T.est_err.min()), est_err_max=float(T.est_err.max()),
               ratio_min=float(T.ratio.min()), ratio_max=float(T.ratio.max())),
          open(R / "results" / "sensitivity" / "keccak_D.json", "w"), indent=1)
print(T.to_string()); print("D =", D)
