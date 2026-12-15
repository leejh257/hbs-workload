"""Field-by-field negative tests for the mixed-hypertree PORS+FP verifier (vectors/mx_*.json).

Tampered copies change one field: the randomizer, the first leaf secret, the first Octopus node, an unused
Octopus slot (set non-zero), and per hypertree layer its counter (WOTS+C layers), a message-digit chain
value, a checksum chain value (WOTS+ layers) and an authentication node; plus the last byte, the message,
and signatures one byte short and long. Checked against mixed_ref.verify, written to
vectors/tamper_mixed.json for tools/tamper_mixed_evm.cjs.
"""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mixed_ref as R

SP = os.environ["SPHINCS_PARAMS"]
sys.path.insert(0, os.path.join(SP, "tests"))
sys.path.insert(0, os.path.join(SP, "third_party"))
import model as M  # noqa: E402


def flip(b, i):
    b = bytearray(b); b[i] ^= 1
    return bytes(b)


out, summary = [], {}
for path in sorted(glob.glob("vectors/mx_*.json")):
    j = json.load(open(path))
    P = R.Params(j["h"], j["d"], j["a"], j["k"], [tuple(x) for x in j["layers"]], j["mmax"], M.SWN)
    seed, root = bytes.fromhex(j["pk_seed"]), bytes.fromhex(j["pk_root"])
    for i, (m, s) in enumerate(zip(j["msgs"], j["sigs"])):
        m, s = bytes.fromhex(m), bytes.fromhex(s)
        S = R.Scheme.__new__(R.Scheme); S.P, S.pk_seed = P, seed
        used = S.octopus_count(S.indices(s[:16], root, m)[1])
        auth0 = 16 + 16 * P.k
        cases = [("randomizer", m, flip(s, 3)), ("leaf secret (first)", m, flip(s, 21)),
                 ("Octopus node (first used)", m, flip(s, auth0 + 5))]
        if used < P.mmax:
            cases.append(("unused Octopus slot set non-zero", m, flip(s, auth0 + 16 * used + 7)))
        off = auth0 + 16 * P.mmax
        for layer, ((kd, w), (lgw, l1, l2)) in enumerate(zip(P.layers, P.lay)):
            tag = f"layer {layer} {kd} w={w}"
            if kd == "WOTS+C":
                cases.append((f"counter ({tag})", m, flip(s, off + 1))); off += 4
            cases.append((f"message-digit chain ({tag})", m, flip(s, off + 16 * (l1 // 2) + 3)))
            if l2:
                cases.append((f"checksum chain ({tag})", m, flip(s, off + 16 * l1 + 3)))
            off += 16 * (l1 + l2)
            cases.append((f"auth node ({tag})", m, flip(s, off + 16 * (P.hp - 1) + 3)))
            off += 16 * P.hp
        assert off == len(s)
        cases += [("last byte", m, flip(s, len(s) - 1)), ("message", flip(m, 0), s),
                  ("signature one byte short", m, s[:-1]), ("signature one byte long", m, s + b"\x00")]
        assert R.verify(P, seed, root, m, s)[0]
        for f, mm, ss in cases:
            assert not R.verify(P, seed, root, mm, ss)[0], (j["name"], i, f)
            out.append({"set": j["name"], "i": i, "field": f, "msg": mm.hex(), "sig": ss.hex()})
            summary[f] = summary.get(f, 0) + 1
json.dump(out, open("vectors/tamper_mixed.json", "w"))
print(f"{len(out)} tampered signatures, all rejected by the reference verifier")
