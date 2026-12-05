"""Generate W+C_P+FP test vectors for the gas benchmark and check them against the cost model.

Usage: python tools/gen_vectors_pfp.py NAME:h,d,a,k,w [...]   (SPHINCS_PARAMS points to the model checkout)
Writes vectors/NAME.json with keys, messages, signatures and the verifier's hash-call statistics.
"""
import json, os, sys, time, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import porsfp_ref as R

SP = os.environ["SPHINCS_PARAMS"]
sys.path.insert(0, os.path.join(SP, "tests"))
sys.path.insert(0, os.path.join(SP, "third_party"))
import model as M  # noqa: E402

NSIG = int(os.environ.get("NSIG", "8"))


def comp(n):  # SHA-256 compressions for an input of n bytes
    return (n + 9 + 63) // 64


for arg in sys.argv[1:]:
    name, ps = arg.split(":")
    h, d, a, k, w = map(int, ps.split(","))
    swn = M.SWN[w]
    m = M.scheme_metrics("W+C_P+FP", h, d, k, a, w, swn)
    P = R.Params(h, d, a, k, w, m["mmax"], swn)
    assert P.siglen == m["size"], (P.siglen, m["size"])
    S = R.Scheme(P, seed=bytes(range(48)) if False else os.urandom(48))
    t0 = time.time()
    root = S.pk_root()
    msgs, sigs, calls, comps, auth_used, attempts = [], [], [], [], [], []
    for i in range(NSIG):
        msg = os.urandom(32 + 4 * i)
        sig, att = S.sign(msg)
        ok, cl = R.verify(P, S.pk_seed, root, msg, sig)
        assert ok
        bad = bytearray(sig); bad[len(sig) // 2] ^= 1
        assert not R.verify(P, S.pk_seed, root, msg, bytes(bad))[0]
        msgs.append(msg.hex()); sigs.append(sig.hex()); calls.append(len(cl)); comps.append(sum(comp(x) for x in cl))
        attempts.append(att)
    out = dict(name=name, family="W+C_P+FP", h=h, d=d, a=a, k=k, w=w, lgw=P.lgw, l=P.l, t=P.t, B=P.B,
               mmax=P.mmax, swn=swn, siglen=P.siglen, model_size=m["size"], model_sv=m["sv"],
               pk_seed=S.pk_seed.hex(), pk_root=root.hex(), msgs=msgs, sigs=sigs,
               verify_sha_calls=calls, verify_compressions=comps, grind_attempts=attempts)
    os.makedirs("vectors", exist_ok=True)
    json.dump(out, open(f"vectors/{name}.json", "w"))
    print(f"{name}: size {P.siglen} (model {m['size']}), mmax {P.mmax}, sha calls {sum(calls)/len(calls):.1f}, "
          f"compressions {sum(comps)/len(comps):.1f} (model sv {m['sv']}), {time.time()-t0:.1f} s", flush=True)
