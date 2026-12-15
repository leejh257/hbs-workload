"""Negative tests for checks whose omission leaves honest signatures valid.

Each case is a signature that is consistent in every hash value but violates exactly one rule, so that
only the check of that rule can reject it (flipping a bit would be caught by the root comparison anyway):

  WOTS+C target sum   the signer takes a counter whose digit sum differs from S_w (chains computed for
                      those digits); for W+C, W+C_F+C (w = 4 and 16), PORS+FP and a per-layer set
  Octopus overflow    PORS+FP signatures whose randomizer gives an Octopus authentication set larger than
                      m_max, with the first m_max nodes in the slots

For every case the reference verifier rejects it and, with the one check switched off, accepts it (for the
overflow case: accepts it when the slots are enlarged), which shows that this check alone rejects it.
Fresh keys are written to vectors/{fcng_ns_*,pfp_ns_*,mx_ns_*}.json (no valid signatures) and the cases to
vectors/tamper_extra_{forsc,pfp,mixed}.json for the on-chain harnesses (tools/tamper_*_evm.cjs).
It also counts, over the valid PORS+FP and per-layer vectors, the index samples that the verifier must
skip because they are >= t or repeated, so that both branches of index sampling are exercised.

Usage (from gasbench/): SPHINCS_PARAMS=... python tools/tamper_extra.py   (NS signatures per set, default 4)
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import porsfp_ref as P0  # noqa: E402
import forsc_ref as FR  # noqa: E402
import mixed_ref as MR  # noqa: E402

NS = int(os.environ.get("NS", "4"))
KEYS = ("h", "d", "a", "k", "w", "forsc", "lgw", "l", "swn", "siglen", "t", "B", "mmax", "family",
        "base_w", "layers", "lgws", "kinds", "swns")


def meta(j, name, S, root):
    out = {k: j[k] for k in KEYS if k in j}
    out.update(name=name, pk_seed=S.pk_seed.hex(), pk_root=root.hex(), msgs=[], sigs=[])
    return out


def nosum(S, P, verify, n):
    """n signatures that violate the WOTS+C target sum and nothing else."""
    root = S.pk_root()
    out = []
    P0.NOSUM_SIGN = True
    try:
        while len(out) < n:
            m = os.urandom(32)
            s = S.sign(m)[0]
            out.append((m, s))
    finally:
        P0.NOSUM_SIGN = False
    for m, s in out:
        assert not verify(P, S.pk_seed, root, m, s)[0], "reference accepted a wrong digit sum"
        P0.NOSUM_VERIFY = True
        try:
            assert verify(P, S.pk_seed, root, m, s)[0], "signature invalid for another reason"
        finally:
            P0.NOSUM_VERIFY = False
    return root, out


cases = {"forsc": [], "pfp": [], "mixed": []}
summary = {}


def add(kind, name, field, pairs):
    for i, (m, s) in enumerate(pairs):
        cases[kind].append({"set": name, "i": i, "field": field, "msg": m.hex(), "sig": s.hex()})
    summary[field] = summary.get(field, 0) + len(pairs)


# W+C and W+C_F+C (w = 16 and w = 4)
for base in ("fc_ord", "wc_ord", "fc_ord4", "wc_ord4"):
    j = json.load(open(f"vectors/{base}.json"))
    P = FR.Params(j["h"], j["d"], j["a"], j["k"], j["w"], j["swn"], j["forsc"])
    S = FR.Scheme(P, seed=os.urandom(48))
    root, pairs = nosum(S, P, FR.verify, NS)
    name = "fcng_ns_" + base
    json.dump(meta(j, name, S, root), open(f"vectors/{name}.json", "w"))
    add("forsc", name, "WOTS+C digit sum not the target", pairs)

# PORS+FP: target sum, and Octopus overflow
j = json.load(open("vectors/pfp_ord.json"))
P = P0.Params(j["h"], j["d"], j["a"], j["k"], j["w"], j["mmax"], j["swn"])
S = P0.Scheme(P, seed=os.urandom(48))
root, pairs = nosum(S, P, P0.verify, NS)
name = "pfp_ns_ord"
json.dump(meta(j, name, S, root), open(f"vectors/{name}.json", "w"))
add("pfp", name, "WOTS+C digit sum not the target", pairs)

def exhaust_kind(S, P, sel):
    """Whether the first authentication node beyond m_max is the sibling of a left (even) or a right node."""
    n = S.level_sizes()
    cur = sorted(sel)
    used = 0
    for j in range(P.B):
        par, i = [], 0
        while i < len(cur):
            x = cur[i]
            if x % 2 == 0 and i + 1 < len(cur) and cur[i + 1] == x + 1:
                i += 2
            else:
                if (x ^ 1) < n[j]:
                    used += 1
                    if used == P.mmax + 1:
                        return "even" if x % 2 == 0 else "odd"
                i += 1
            par.append(x >> 1)
        cur = sorted(set(par))
    return None


def overflow(S, P, root, j, make_params, verify, per_kind):
    """Signatures whose Octopus set exceeds m_max (first m_max nodes in the slots), per_kind for each way the
    slots run out (at the sibling of an even node, and of an odd node)."""
    got = {"even": [], "odd": []}
    while min(len(v) for v in got.values()) < per_kind:
        m, R = os.urandom(32), os.urandom(16)
        idx, sel = S.indices(R, root, m)
        if S.octopus_count(sel) <= P.mmax:
            continue
        kind = exhaust_kind(S, P, sel)
        if len(got[kind]) >= per_kind:
            continue
        tree, leaf = idx >> P.hp, idx & ((1 << P.hp) - 1)
        sk, levels = S.pors_tree(tree, leaf)
        auth = S.octopus_auth(sel, levels)
        node = levels[-1][0]
        tail = b""
        for layer in range(P.d):
            ws, _ = S.wots_sign(node, layer, tree, leaf)
            lv = S._top if (layer == P.d - 1 and S._top is not None) else S.subtree(layer, tree)
            tail += ws + b"".join(lv[z][(leaf >> z) ^ 1] for z in range(P.hp))
            node = lv[-1][0]
            leaf, tree = tree & ((1 << P.hp) - 1), tree >> P.hp
        head = R + b"".join(sk[i] for i in sorted(sel))
        sig = head + b"".join(auth[:P.mmax]) + tail
        assert len(sig) == P.siglen and not verify(P, S.pk_seed, root, m, sig)[0]
        assert verify(make_params(len(auth)), S.pk_seed, root, m, head + b"".join(auth) + tail)[0]
        got[kind].append((m, sig))
    return got


got = overflow(S, P, root, j, lambda mm: P0.Params(j["h"], j["d"], j["a"], j["k"], j["w"], mm, j["swn"]),
               P0.verify, max(1, NS // 2))
for kind, pairs in got.items():
    add("pfp", name, f"Octopus set larger than m_max (runs out at an {kind} node)", pairs)


# per-layer hypertree with WOTS+ and WOTS+C layers
sys.path.insert(0, os.path.join(os.environ["SPHINCS_PARAMS"], "tests"))
import model as M  # noqa: E402
j = json.load(open("vectors/mx_ord.json"))
P = MR.Params(j["h"], j["d"], j["a"], j["k"], [tuple(x) for x in j["layers"]], j["mmax"], M.SWN)
S = MR.Scheme(P, seed=os.urandom(48))
root, pairs = nosum(S, P, MR.verify, NS)
name = "mx_ns_ord"
json.dump(meta(j, name, S, root), open(f"vectors/{name}.json", "w"))
add("mixed", name, "WOTS+C digit sum not the target", pairs)
got = overflow(S, P, root, j, lambda mm: MR.Params(j["h"], j["d"], j["a"], j["k"], [tuple(x) for x in j["layers"]], mm, M.SWN),
               MR.verify, max(1, NS // 2))
for kind, pairs in got.items():
    add("mixed", name, f"Octopus set larger than m_max (runs out at an {kind} node)", pairs)

for k, v in cases.items():
    json.dump(v, open(f"vectors/tamper_extra_{k}.json", "w"))

# coverage of index sampling over the valid vectors
skip_range = skip_dup = total = 0
for path in sorted(glob.glob("vectors/pfp_*.json")) + sorted(glob.glob("vectors/mx_*.json")):
    j = json.load(open(path))
    if not j["sigs"]:
        continue
    t, B, kk = j["k"] << j["a"], ((j["k"] << j["a"]) - 1).bit_length(), j["k"]
    for m, s in zip(j["msgs"], j["sigs"]):
        V = P0.Scheme.__new__(P0.Scheme)
        V.pk_seed = bytes.fromhex(j["pk_seed"])
        g = V.stream(bytes.fromhex(s)[:16], bytes.fromhex(j["pk_root"]), bytes.fromhex(m))
        bits, nbits, pos, out = int.from_bytes(next(g), "big"), 256, 64, []
        while len(out) < kk:
            while pos + B > nbits:
                bits = (bits << 256) | int.from_bytes(next(g), "big")
                nbits += 256
            v = (bits >> (nbits - pos - B)) & ((1 << B) - 1)
            pos += B
            if v >= t:
                skip_range += 1
            elif v in out:
                skip_dup += 1
            else:
                out.append(v)
        total += 1
print(f"{sum(len(v) for v in cases.values())} extra negative cases, each rejected only by its own check")
for f, n in summary.items():
    print(f"  {f}: {n}")
print(f"index sampling over {total} valid signatures: {skip_range} samples >= t and {skip_dup} repeats skipped")
