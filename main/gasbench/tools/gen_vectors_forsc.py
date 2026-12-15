"""Generate W+C and W+C_F+C test vectors for the gas benchmark and check them against the cost model.

Usage: python tools/gen_vectors_forsc.py NAME:FAMILY:h,d,a,k,w[:S] [...]   FAMILY = wc | fc; S: WOTS+C target sum
       (SPHINCS_PARAMS points to the model checkout; NSIG signatures per set, default 8)
Writes vectors/NAME.json with keys, messages, signatures and the verifier's hash-call statistics.
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forsc_ref as R

SP = os.environ["SPHINCS_PARAMS"]
sys.path.insert(0, os.path.join(SP, "tests"))
sys.path.insert(0, os.path.join(SP, "third_party"))
import model as M  # noqa: E402

NSIG = int(os.environ.get("NSIG", "8"))
FAM = {"wc": "W+C", "fc": "W+C_F+C"}


def comp(n):  # SHA-256 compressions for an input of n bytes
    return (n + 9 + 63) // 64


for arg in sys.argv[1:]:
    name, fam, ps, *ov = arg.split(":")
    h, d, a, k, w = map(int, ps.split(","))
    swn = M.SWN.get(w, round(M.wots_len1(w) * (w - 1) / 2))   # mode of the digit sum for w without a table entry
    if ov:
        swn = int(ov[0])
    m = M.scheme_metrics(FAM[fam], h, d, k, a, w, swn)
    P = R.Params(h, d, a, k, w, swn, fam == "fc")
    assert P.siglen == m["size"], (P.siglen, m["size"])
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
    out = dict(name=name, family=FAM[fam], h=h, d=d, a=a, k=k, w=w, forsc=P.forsc, lgw=P.lgw, l=P.l,
               swn=swn, siglen=P.siglen, model_size=m["size"], model_sv=m["sv"],
               pk_seed=S.pk_seed.hex(), pk_root=root.hex(), msgs=msgs, sigs=sigs,
               verify_sha_calls=calls, verify_compressions=comps, grind_attempts=attempts)
    os.makedirs("vectors", exist_ok=True)
    json.dump(out, open(f"vectors/{name}.json", "w"))
    print(f"{name}: {FAM[fam]} size {P.siglen}, sha calls {sum(calls)/len(calls):.1f}, "
          f"compressions {sum(comps)/len(comps):.1f} (model sv {m['sv']}), "
          f"grind {sum(attempts)/len(attempts):.0f}, {time.time()-t0:.1f} s", flush=True)
