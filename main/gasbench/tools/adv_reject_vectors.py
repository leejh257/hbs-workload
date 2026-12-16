# Adversarial rejection test (round-7 EVM review). From a valid signature, keep every byte except the WOTS+C counter
# of the top layer, which is ground over NG values to minimise the digit sum. Lower layers stay valid, so a verifier
# that checks the target sum after the chains does all the work of a valid signature plus extra chain steps before
# rejecting. Usage: python tools/adv_reject_vectors.py <vector set> <NG> <out dir>; then node tools/gas_forsc_evm.cjs
import os, sys, json, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import porsfp_ref as P0, forsc_ref as FR
from porsfp_ref import adrs
name, NG = sys.argv[1], int(sys.argv[2])
j = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vectors", name + ".json")))
P = FR.Params(j["h"], j["d"], j["a"], j["k"], j["w"], j["swn"], j["family"] == "W+C_F+C")
seed = bytes.fromhex(j["pk_seed"]); root = bytes.fromhex(j["pk_root"])
msg = bytes.fromhex(j["msgs"][0]); sig = bytearray(bytes.fromhex(j["sigs"][0]))
V = P0.Scheme.__new__(P0.Scheme); V.P, V.pk_seed = P, seed
R = bytes(sig[:16]); idx, ch = FR.chunks(P, R, seed, root, msg)
tree, leaf = idx >> P.hp, idx & ((1 << P.hp) - 1)
off = 16; roots = []
for i in range(P.kk):
    gi = (i << P.a) + ch[i]; node = V.th(adrs(0, tree, 3, leaf, 0, gi), bytes(sig[off:off+16])); off += 16
    for z in range(P.a):
        s = bytes(sig[off:off+16]); off += 16
        node = V.th(adrs(0, tree, 3, leaf, z+1, gi >> (z+1)), node+s if ((gi>>z)&1)==0 else s+node)
    roots.append(node)
node = V.th(adrs(0, tree, 4, leaf), b"".join(roots))
steps_valid = steps_forged = 0
for layer in range(P.d):
    pre = seed + bytes(48) + adrs(layer, tree, 7, leaf) + node
    best = None
    for c in (range(NG) if layer == P.d - 1 else [int.from_bytes(sig[off:off+4], "big")]):
        d = hashlib.sha256(pre + c.to_bytes(4, "big")).digest()
        s = sum(V.digits(d))
        if best is None or s < best[0]: best = (s, c)
    sig[off:off+4] = best[1].to_bytes(4, "big")
    dg = V.digits(hashlib.sha256(pre + sig[off:off+4]).digest())
    steps_valid += P.l*(P.w-1) - P.swn; steps_forged += P.l*(P.w-1) - sum(dg)
    off += 4; ends = []
    for i in range(P.l):
        ends.append(V.chain(bytes(sig[off:off+16]), layer, tree, leaf, i, dg[i], P.w-1-dg[i])); off += 16
    node = V.th(adrs(layer, tree, 1, leaf), b"".join(ends)); ti = leaf
    for z in range(P.hp):
        s = bytes(sig[off:off+16]); off += 16
        pair = node+s if (ti&1)==0 else s+node; ti >>= 1
        node = V.th(adrs(layer, tree, 2, 0, z+1, ti), pair)
    leaf, tree = tree & ((1 << P.hp) - 1), tree >> P.hp
    print(f"layer {layer}: min digit sum {best[0]} (target {P.swn})", file=sys.stderr)
print(f"chain steps valid {steps_valid}, forged {steps_forged}", file=sys.stderr)
out = dict(j); out["msgs"] = [j["msgs"][0], j["msgs"][0]]; out["sigs"] = [j["sigs"][0], sig.hex()]; out["name"] = name + "_advlast"
json.dump(out, open(os.path.join(sys.argv[3], name + "_advlast.json"), "w"))
