"""Field-by-field negative tests for the W+C_P+FP verifier.

For every signature in vectors/pfp_*.json, build tampered copies that change one field:
the randomizer R, the first and the last leaf secret, the first and the last authentication
node in use, an unused authentication slot (set to a non-zero value; the verifier must require
zero), the WOTS+C counter, a chain value and a hypertree authentication node of the first and
the last layer, the last byte, and the message; plus a signature one byte short and one byte long.
Every case is checked against the reference verifier (porsfp_ref.verify) and written to
vectors/tamper_pfp.json for the on-chain check (tools/tamper_pfp_evm.mjs or test/PorsFpTamper.t.sol).

Usage: python tools/tamper_pfp.py   (from gasbench/)
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import porsfp_ref as R  # noqa: E402


def flip(b, i):
    b = bytearray(b)
    b[i] ^= 0x01
    return bytes(b)


def cases(P, pk_seed, root, msg, sig):
    """Yield (field, msg, sig) for one valid signature."""
    S = R.Scheme.__new__(R.Scheme)
    S.P, S.pk_seed = P, pk_seed
    _, sel = S.indices(sig[:16], root, msg)
    used = S.octopus_count(sel)
    leaf0 = 16
    auth0 = 16 + 16 * P.k
    hyper0 = auth0 + 16 * P.mmax
    layer = 4 + 16 * P.l + 16 * P.hp
    yield "randomizer", msg, flip(sig, 3)
    yield "leaf secret (first)", msg, flip(sig, leaf0 + 5)
    yield "leaf secret (last)", msg, flip(sig, leaf0 + 16 * (P.k - 1) + 5)
    if used:
        yield "auth node (first used)", msg, flip(sig, auth0 + 5)
        yield "auth node (last used)", msg, flip(sig, auth0 + 16 * (used - 1) + 5)
    if used < P.mmax:
        yield "unused auth slot set non-zero", msg, flip(sig, auth0 + 16 * used + 7)
    for name, lay in (("first", 0), ("last", P.d - 1)):
        base = hyper0 + lay * layer
        yield f"WOTS+C counter ({name} layer)", msg, flip(sig, base + 1)
        yield f"chain value ({name} layer)", msg, flip(sig, base + 4 + 16 * (P.l // 2) + 3)
        yield f"hypertree auth node ({name} layer)", msg, flip(sig, base + 4 + 16 * P.l + 16 * (P.hp - 1) + 3)
    yield "last byte", msg, flip(sig, len(sig) - 1)
    yield "message", flip(msg, 0), sig
    yield "signature one byte short", msg, sig[:-1]
    yield "signature one byte long", msg, sig + b"\x00"


out, summary = [], {}
for path in sorted(glob.glob("vectors/pfp_*.json")):
    j = json.load(open(path))
    P = R.Params(j["h"], j["d"], j["a"], j["k"], j["w"], j["mmax"], j["swn"])
    seed, root = bytes.fromhex(j["pk_seed"]), bytes.fromhex(j["pk_root"])
    for i, (m, s) in enumerate(zip(j["msgs"], j["sigs"])):
        m, s = bytes.fromhex(m), bytes.fromhex(s)
        assert R.verify(P, seed, root, m, s)[0], (j["name"], i)
        for field, mm, ss in cases(P, seed, root, m, s):
            ok = R.verify(P, seed, root, mm, ss)[0]
            assert not ok, ("reference verifier accepted", j["name"], i, field)
            out.append({"set": j["name"], "i": i, "field": field, "msg": mm.hex(), "sig": ss.hex()})
            summary.setdefault(field, 0)
            summary[field] += 1
json.dump(out, open("vectors/tamper_pfp.json", "w"))
print(f"{len(out)} tampered signatures, all rejected by the reference verifier")
for f, n in summary.items():
    print(f"  {f}: {n}")
