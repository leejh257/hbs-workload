"""Valid PORS+FP signatures whose index stream contains a repeated sample, so that the verifier's
duplicate-skipping branch is exercised (no randomly generated test vector had one). The signer draws
randomizers until the stream repeats an index before k distinct ones are found and the Octopus set fits
m_max; the signatures are written to vectors/pfp_dup_ord.json and must verify; the same for the per-layer
verifier (vectors/mx_dup_ord.json). The on-chain harnesses check every pfp_*.json and mx_*.json signature for acceptance.

Usage (from gasbench/): python tools/valid_dup.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import porsfp_ref as P0  # noqa: E402
import mixed_ref as MR  # noqa: E402

sys.path.insert(0, os.path.join(os.environ["SPHINCS_PARAMS"], "tests"))
import model as M  # noqa: E402


def setup(base):
    j = json.load(open(f"vectors/{base}.json"))
    if "layers" in j:
        P = MR.Params(j["h"], j["d"], j["a"], j["k"], [tuple(x) for x in j["layers"]], j["mmax"], M.SWN)
        return j, P, MR.Scheme(P, seed=os.urandom(48)), MR.verify
    P = P0.Params(j["h"], j["d"], j["a"], j["k"], j["w"], j["mmax"], j["swn"])
    return j, P, P0.Scheme(P, seed=os.urandom(48)), P0.verify


for base, outname in (("pfp_ord", "pfp_dup_ord"), ("mx_ord", "mx_dup_ord")):
    j, P, S, VER = setup(base)
    root = S.pk_root()

    def has_dup(R, m):
        g = S.stream(R, root, m)
        bits, nbits, pos, out = int.from_bytes(next(g), "big"), 256, 64, []
        dup = 0
        while len(out) < P.k:
            while pos + P.B > nbits:
                bits = (bits << 256) | int.from_bytes(next(g), "big")
                nbits += 256
            v = (bits >> (nbits - pos - P.B)) & ((1 << P.B) - 1)
            pos += P.B
            if v < P.t:
                if v in out:
                    dup += 1
                else:
                    out.append(v)
        return dup


    msgs, sigs = [], []
    while len(sigs) < 4:
        m = os.urandom(32)
        while True:
            R = os.urandom(16)
            idx, sel = S.indices(R, root, m)
            if has_dup(R, m) and S.octopus_count(sel) <= P.mmax:
                break
        tree, leaf = idx >> P.hp, idx & ((1 << P.hp) - 1)
        sk, levels = S.pors_tree(tree, leaf)
        auth = S.octopus_auth(sel, levels)
        sig = R + b"".join(sk[i] for i in sorted(sel)) + b"".join(auth) + b"\x00" * (16 * (P.mmax - len(auth)))
        node = levels[-1][0]
        for layer in range(P.d):
            ws, _ = S.wots_sign(node, layer, tree, leaf)
            lv = S._top if (layer == P.d - 1 and S._top is not None) else S.subtree(layer, tree)
            sig += ws + b"".join(lv[z][(leaf >> z) ^ 1] for z in range(P.hp))
            node = lv[-1][0]
            leaf, tree = tree & ((1 << P.hp) - 1), tree >> P.hp
        assert VER(P, S.pk_seed, root, m, sig)[0]
        msgs.append(m.hex()); sigs.append(sig.hex())
    out = {k: j[k] for k in j if k not in ("msgs", "sigs", "pk_seed", "pk_root", "verify_sha_calls",
                                           "verify_compressions", "grind_attempts")}
    out.update(name=outname, pk_seed=S.pk_seed.hex(), pk_root=root.hex(), msgs=msgs, sigs=sigs)
    json.dump(out, open(f"vectors/{outname}.json", "w"))
    print(f"{outname}: {len(sigs)} valid signatures with a repeated index sample")
