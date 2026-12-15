"""Generate test vectors for PORS+FP with a mixed hypertree (tools/mixed_ref.py).

Usage: python tools/gen_vectors_mixed.py NAME:h,d,a,k:BASEW:LAYERS [...]
       LAYERS = comma-separated per-layer options, bottom first, e.g. p4,p4,c16,c16
       (p = WOTS+ with checksum, c = WOTS+C); BASEW = the w of the uniform W+C_P+FP set whose Octopus
       bound mmax is kept (analysis/mixed_w.py keeps it too).
       SPHINCS_PARAMS points to the model checkout; NSIG signatures per set, default 8.
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mixed_ref as R

SP = os.environ["SPHINCS_PARAMS"]
sys.path.insert(0, os.path.join(SP, "tests"))
sys.path.insert(0, os.path.join(SP, "third_party"))
import model as M  # noqa: E402

NSIG = int(os.environ.get("NSIG", "8"))


def comp(n):
    return (n + 9 + 63) // 64


for arg in sys.argv[1:]:
    name, ps, basew, lays = arg.split(":")
    h, d, a, k = map(int, ps.split(","))
    basew = int(basew)
    layers = [("WOTS+C" if s[0] == "c" else "WOTS+", int(s[1:])) for s in lays.split(",")]
    mmax = M.scheme_metrics("W+C_P+FP", h, d, k, a, basew, M.SWN[basew])["mmax"]
    P = R.Params(h, d, a, k, layers, mmax, M.SWN)
    S = R.Scheme(P, seed=os.urandom(48))
    t0 = time.time()
    root = S.pk_root()
    msgs, sigs, calls, comps, attempts = [], [], [], [], []
    for i in range(NSIG):
        msg = os.urandom(32 + 4 * i)
        sig, att = S.sign(msg)
        ok, cl = R.verify(P, S.pk_seed, root, msg, sig)
        assert ok
        bad = bytearray(sig); bad[len(sig) // 2] ^= 1
        assert not R.verify(P, S.pk_seed, root, msg, bytes(bad))[0]
        msgs.append(msg.hex()); sigs.append(sig.hex()); calls.append(len(cl)); comps.append(sum(comp(x) for x in cl))
        attempts.append(att)
    out = dict(name=name, family="W+C_P+FP mixed", h=h, d=d, a=a, k=k, base_w=basew, layers=layers,
               lgws=[x[0] for x in P.lay], kinds=sum(1 << i for i, (kd, _) in enumerate(layers) if kd == "WOTS+C"),
               swns=[P.swn.get(w, 0) if kd == "WOTS+C" else 0 for kd, w in layers],
               mmax=mmax, siglen=P.siglen, pk_seed=S.pk_seed.hex(), pk_root=root.hex(), msgs=msgs, sigs=sigs,
               verify_sha_calls=calls, verify_compressions=comps, grind_attempts=attempts)
    os.makedirs("vectors", exist_ok=True)
    json.dump(out, open(f"vectors/{name}.json", "w"))
    print(f"{name}: size {P.siglen}, mmax {mmax}, sha calls {sum(calls)/len(calls):.1f}, "
          f"grind {sum(attempts)/len(attempts):.0f}, {time.time()-t0:.1f} s", flush=True)
