"""Field-by-field negative tests for the W+C and W+C_F+C verifier.

For every signature in vectors/fc_*.json and vectors/wc_*.json, build tampered copies that change one
field: the randomizer R, the leaf secret and an authentication node of the first and the last signed FORS
tree, the WOTS+C counter, a chain value and a hypertree authentication node of the first and the last
layer, the last byte, and the message; plus a signature one byte short and one byte long.

FORS+C also gets signatures whose randomizer was not ground (last chunk non-zero) but which are otherwise
valid: a fresh key of each FORS+C set signs with the grinding skipped. The reference verifier must reject
them, and must accept them when its zero-chunk check is switched off, which shows that this check, and
nothing else, rejects them. They are written to vectors/fcng_*.json with their own public keys.

Every case is checked against the reference verifier (forsc_ref.verify) and written to
vectors/tamper_forsc.json for the on-chain check (tools/tamper_forsc_evm.cjs).

Usage: python tools/tamper_forsc.py   (from gasbench/; NG signatures per FORS+C set: NNG, default 4)
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forsc_ref as R  # noqa: E402

NNG = int(os.environ.get("NNG", "4"))


def flip(b, i):
    b = bytearray(b)
    b[i] ^= 0x01
    return bytes(b)


def cases(P, msg, sig):
    tree = 16 * (1 + P.a)
    hyper0 = 16 + P.kk * tree
    layer = 4 + 16 * P.l + 16 * P.hp
    yield "randomizer", msg, flip(sig, 3)
    for name, t in (("first", 0), ("last", P.kk - 1)):
        base = 16 + t * tree
        yield f"FORS leaf secret ({name} tree)", msg, flip(sig, base + 5)
        yield f"FORS auth node ({name} tree)", msg, flip(sig, base + 16 + 16 * (P.a // 2) + 5)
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
paths = sorted(glob.glob("vectors/fc_*.json")) + sorted(glob.glob("vectors/wc_*.json"))
for path in paths:
    j = json.load(open(path))
    P = R.Params(j["h"], j["d"], j["a"], j["k"], j["w"], j["swn"], j["forsc"])
    seed, root = bytes.fromhex(j["pk_seed"]), bytes.fromhex(j["pk_root"])
    for i, (m, s) in enumerate(zip(j["msgs"], j["sigs"])):
        m, s = bytes.fromhex(m), bytes.fromhex(s)
        assert R.verify(P, seed, root, m, s)[0], (j["name"], i)
        for field, mm, ss in cases(P, m, s):
            assert not R.verify(P, seed, root, mm, ss)[0], ("reference verifier accepted", j["name"], i, field)
            out.append({"set": j["name"], "i": i, "field": field, "msg": mm.hex(), "sig": ss.hex()})
            summary[field] = summary.get(field, 0) + 1

    if j["forsc"]:
        # unground randomizer: valid except for the forced zero chunk
        S = R.Scheme(P, seed=os.urandom(48))
        rt = S.pk_root()
        ng = {k: j[k] for k in ("h", "d", "a", "k", "w", "forsc", "lgw", "l", "swn", "siglen")}
        ng.update(name="fcng_" + j["name"][3:], pk_seed=S.pk_seed.hex(), pk_root=rt.hex(), msgs=[], sigs=[])
        while len(ng["sigs"]) < NNG:
            m = os.urandom(32)
            s, _ = S.sign(m, opt=b"nogrind")
            if R.chunks(P, s[:16], S.pk_seed, rt, m)[1][-1] == 0:
                continue                               # happens with probability 2^-a
            assert R.verify(P, S.pk_seed, rt, m, s, check_forced=False)[0]
            assert not R.verify(P, S.pk_seed, rt, m, s)[0]
            ng["msgs"].append(m.hex()); ng["sigs"].append(s.hex())
            out.append({"set": ng["name"], "i": len(ng["sigs"]) - 1, "field": "FORS+C randomizer not ground",
                        "msg": m.hex(), "sig": s.hex()})
            summary["FORS+C randomizer not ground"] = summary.get("FORS+C randomizer not ground", 0) + 1
        json.dump(ng, open(f"vectors/{ng['name']}.json", "w"))

json.dump(out, open("vectors/tamper_forsc.json", "w"))
print(f"{len(out)} tampered signatures, all rejected by the reference verifier")
for f, n in summary.items():
    print(f"  {f}: {n}")
