"""Differential fuzzing, step 1: random mutations of valid signatures, with the verdict of an independent verifier.

For each base vector file, every valid (message, signature, public key) is mutated at random: bit flips, byte
overwrites with zero, 0xff or random bytes, swaps of two 16-byte nodes, splices of a block from another valid
signature of the same key at the same offset, truncation and extension, extreme lengths, changed messages and
changed public keys. The unmutated inputs are kept as positive controls. For the WOTS+C families the expected verdict
is that of tools/indep_verify.py, which shares no code with the signer or the Solidity verifiers; for the SLH-DSA
construction, for which we have no second verifier of non-standard sets, the expected verdict is "valid iff the
input is unchanged". Every changed input must be rejected because every byte of a signature is checked (the length
exactly, unused Octopus slots as zero).

Usage (from gasbench/): python -I tools/fuzz_gen.py [N_PER_SIG] [SEED]  -> vectors/fuzz_cases.jsonl
"""
import json
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
from indep_verify import Key  # noqa: E402

N_PER_SIG = int(sys.argv[1]) if len(sys.argv) > 1 else 250
rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 20261215)

# one base per verifier and configuration: (vector file, verifier contract)
BASES = [("fc_ord", "ForsCVerifierSha"), ("s_fc_x8", "ForsCVerifierSha"), ("wc_ord", "ForsCVerifierSha"),
         ("eth_high", "SlhDsaVerifierSha"), ("eth_ordinary", "SlhDsaVerifierSha"),
         ("pfp_ord", "PorsFpVerifierSha"), ("pfp_h32", "PorsFpVerifierSha"), ("s_pfp_x16", "PorsFpVerifierSha"),
         ("pfp_ord", "PorsFpVerifierShaOpt"), ("pfp_h32", "PorsFpVerifierShaOpt"),
         ("mx_ord", "MixedVerifierSha"), ("mx_x16", "MixedVerifierSha")]


def mutate(sig, msg, others):
    """One random mutation; returns (kind, msg, sig, seed_flip, root_flip)."""
    s, m = bytearray(sig), bytearray(msg)
    kind = rng.choice(["bitflip", "bitflip", "overwrite", "overwrite", "nodeswap", "splice", "splice",
                       "truncate", "extend", "length", "msg", "pk"])
    if kind == "bitflip":
        for _ in range(rng.choice([1, 1, 2, 4, 8])):
            p = rng.randrange(len(s) * 8)
            s[p // 8] ^= 1 << (p % 8)
    elif kind == "overwrite":
        n = rng.choice([1, 4, 16, 32])
        p = rng.randrange(len(s) - n + 1)
        fill = rng.choice(["zero", "ff", "random"])
        s[p:p + n] = bytes(n) if fill == "zero" else b"\xff" * n if fill == "ff" else rng.randbytes(n)
        kind += "_" + fill
    elif kind == "nodeswap":
        i, j = rng.sample(range(len(s) // 16), 2)
        s[i * 16:i * 16 + 16], s[j * 16:j * 16 + 16] = s[j * 16:j * 16 + 16], s[i * 16:i * 16 + 16]
    elif kind == "splice":
        o = rng.choice(others)
        n = rng.choice([4, 16, 64, 256])
        p = rng.randrange(0, len(s) - n + 1)
        s[p:p + n] = o[p:p + n]
    elif kind == "truncate":
        del s[len(s) - rng.choice([1, 4, 16, 17, 64, rng.randrange(1, len(s))]):]
    elif kind == "extend":
        n = rng.choice([1, 4, 16, 64])
        s += bytes(n) if rng.random() < 0.5 else rng.randbytes(n)
    elif kind == "length":
        s = bytearray(rng.choice([b"", b"\x00", rng.randbytes(len(sig) * 2), rng.randbytes(len(sig))]))
    elif kind == "msg":
        how = rng.choice(["flip", "append", "empty", "other"])
        if how == "flip" and m:
            p = rng.randrange(len(m) * 8); m[p // 8] ^= 1 << (p % 8)
        elif how == "append":
            m += rng.randbytes(1)
        elif how == "empty":
            m = bytearray()
        else:
            m = bytearray(rng.randbytes(len(m) + 1))
        kind += "_" + how
    elif kind == "pk":
        return kind + rng.choice(["_seed", "_root"]), bytes(m), bytes(s), rng.random() < 0.5
    return kind, bytes(m), bytes(s), None


out = open("vectors/fuzz_cases.jsonl", "w")
stats = {}
for base, impl in BASES:
    v = json.load(open(f"vectors/{base}.json"))
    key = Key(v) if impl != "SlhDsaVerifierSha" else None
    sigs = [bytes.fromhex(x) for x in v["sigs"]]
    for i, (mh, sh) in enumerate(zip(v["msgs"], v["sigs"])):
        msg, sig = bytes.fromhex(mh), bytes.fromhex(sh)
        others = [x for j, x in enumerate(sigs) if j != i]
        cases = [("control", msg, sig, None)] + [mutate(sig, msg, others) for _ in range(N_PER_SIG)]
        for kind, m, s, pkflip in cases:
            seed, root = bytearray(bytes.fromhex(v["pk_seed"])), bytearray(bytes.fromhex(v["pk_root"]))
            if pkflip is not None:
                tgt = seed if kind.endswith("seed") else root
                p = rng.randrange(128); tgt[p // 8] ^= 1 << (p % 8)
            changed = (m, s, bytes(seed), bytes(root)) != (msg, sig, bytes.fromhex(v["pk_seed"]), bytes.fromhex(v["pk_root"]))
            if key is None:
                exp = not changed
            else:
                k2 = Key(dict(v, pk_seed=seed.hex(), pk_root=root.hex()))
                try:
                    exp = bool(k2.verify(m, s))
                except Exception:   # a malformed input the Python verifier cannot parse counts as a rejection
                    exp = False
            out.write(json.dumps(dict(base=base, impl=impl, i=i, kind=kind, changed=changed, expected=exp,
                                      msg=m.hex(), sig=s.hex(), pk_seed=seed.hex(), pk_root=root.hex())) + "\n")
            st = stats.setdefault((base, impl), [0, 0, 0])
            st[0] += 1; st[1] += exp; st[2] += changed and exp
    print(base, impl, stats[(base, impl)], flush=True)
out.close()
bad = sum(s[2] for s in stats.values())
print(f"{sum(s[0] for s in stats.values())} cases; changed inputs that the Python verifier accepts: {bad}")
