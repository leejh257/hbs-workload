"""Sign a real ERC-4337 user operation with a hash-based key and measure the whole handleOps transaction.

For each vector set named on the command line, a fresh key is made, tools/handleops_evm.cjs returns the
user-operation hash, the reference signer signs it, and the transaction is run (EntryPoint v0.7).
Usage (from gasbench/): python tools/handleops.py fc_ord4 pfp_ord [...] > results/handleops.csv
       STEADY=1 python tools/handleops.py ... > results/handleops_steady.csv  (second operation of the account)
"""
import json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forsc_ref as FR
import porsfp_ref as PR

first = True
for name in sys.argv[1:]:
    v = json.load(open(f"vectors/{name}.json"))
    if v["family"] == "W+C_P+FP":
        P = PR.Params(v["h"], v["d"], v["a"], v["k"], v["w"], v["mmax"], v["swn"]); S = PR.Scheme(P, seed=os.urandom(48))
    else:
        P = FR.Params(v["h"], v["d"], v["a"], v["k"], v["w"], v["swn"], v["family"] == "W+C_F+C"); S = FR.Scheme(P, seed=os.urandom(48))
    cfg = {k: v[k] for k in ("name", "family", "h", "d", "a", "k", "w", "lgw", "swn", "forsc", "mmax") if k in v}
    cfg.update(pk_seed=S.pk_seed.hex(), pk_root=S.pk_root().hex())
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(cfg, f)
    run = lambda mode: subprocess.run(["node", "--max-old-space-size=3000", "tools/handleops_evm.cjs", mode, f.name],
                                      capture_output=True, text=True, check=True).stdout.strip()
    hs = [bytes.fromhex(x) for x in run("hash").split()]          # two hashes with STEADY=1
    for key, h in zip(("sig", "sig2"), hs):
        sig = S.sign(h)[0]
        assert (PR if v["family"] == "W+C_P+FP" else FR).verify(P, S.pk_seed, S.pk_root(), h, sig)[0]
        cfg[key] = sig.hex()
    json.dump(cfg, open(f.name, "w"))
    out = run("run").splitlines()
    print("\n".join(out if first else out[1:]), flush=True)
    first = False
    os.unlink(f.name)
