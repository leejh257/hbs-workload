"""A second verifier for W+C, W+C_F+C, W+C_P+FP and the per-layer PORS+FP family, written from the format description alone.

It imports nothing from the reference signer (porsfp_ref.py, forsc_ref.py): hashing, ADRS encoding, the H_msg
stream, index sampling, WOTS+C, FORS(+C), PORS+FP with its Octopus set and the hypertree are implemented again
here, in a different structure (the Octopus set is processed as a per-level map of known nodes). It is run on
every valid signature and every tampered, rule-violating and boundary signature in vectors/, and its verdicts
are compared with those of the Solidity verifiers (results/tamper_*_evm.csv list only rejections per field;
here every entry must be rejected).

Usage (from gasbench/): python tools/indep_verify.py  -> results/indep_verify.csv
"""
import csv
import glob
import hashlib
import json
import sys

N = 16


def H(b):
    return hashlib.sha256(b).digest()


def ad(layer, tree, typ, w1=0, w2=0, w3=0):
    return layer.to_bytes(1, "big") + tree.to_bytes(8, "big") + typ.to_bytes(1, "big") + \
        w1.to_bytes(4, "big") + w2.to_bytes(4, "big") + w3.to_bytes(4, "big")


class Key:
    def __init__(self, v):
        self.v = v
        self.seed = bytes.fromhex(v["pk_seed"])
        self.root = bytes.fromhex(v["pk_root"])
        self.h, self.d, self.a, self.k, self.w = v["h"], v["d"], v["a"], v["k"], v.get("w", v.get("base_w", 16))
        self.hp = self.h // self.d
        self.lgw = self.w.bit_length() - 1
        self.l = (128 + self.lgw - 1) // self.lgw
        self.swn = v.get("swn")
        self.fam = v["family"]

    def T(self, a, m):
        return H(self.seed + bytes(48) + a + m)[:N]

    def Tfull(self, a, m):
        return H(self.seed + bytes(48) + a + m)

    def bitstream(self, R, msg):
        inner = H(R + self.seed + self.root + msg)
        c = 0
        while True:
            for byte in H(R + self.seed + inner + c.to_bytes(4, "big")):
                for s in range(7, -1, -1):
                    yield (byte >> s) & 1
            c += 1

    @staticmethod
    def take(bits, n):
        x = 0
        for _ in range(n):
            x = (x << 1) | next(bits)
        return x

    def hypertree(self, node, sig, off, tree, leaf):
        for layer in range(self.d):
            ctr = sig[off:off + 4]
            dig = int.from_bytes(self.Tfull(ad(layer, tree, 7, leaf), node + ctr), "big")
            digits = [(dig >> (256 - self.lgw * (i + 1))) & (self.w - 1) for i in range(self.l)]
            if sum(digits) != self.swn:
                return None
            off += 4
            tops = b""
            for i, s in enumerate(digits):
                x = sig[off:off + N]
                off += N
                for j in range(s, self.w - 1):
                    x = self.T(ad(layer, tree, 0, leaf, i, j), x)
                tops += x
            node = self.T(ad(layer, tree, 1, leaf), tops)
            pos = leaf
            for z in range(1, self.hp + 1):
                sib = sig[off:off + N]
                off += N
                node = self.T(ad(layer, tree, 2, 0, z, pos >> 1), (node + sib) if pos % 2 == 0 else (sib + node))
                pos >>= 1
            leaf = tree % (1 << self.hp)
            tree = tree >> self.hp
        return node

    def verify(self, msg, sig):
        if self.fam == "W+C_P+FP mixed":
            return self.verify_pfp(msg, sig, mixed=True)
        if self.fam == "W+C_P+FP":
            return self.verify_pfp(msg, sig)
        return self.verify_fors(msg, sig)

    def verify_fors(self, msg, sig):
        forced = self.fam == "W+C_F+C"
        signed = self.k - (1 if forced else 0)
        if len(sig) != N + signed * (self.a + 1) * N + self.d * (4 + N * (self.l + self.hp)):
            return False
        R = sig[:N]
        bits = self.bitstream(R, msg)
        idx = self.take(bits, 64) % (1 << self.h)
        chunk = [self.take(bits, self.a) for _ in range(self.k)]
        if forced and chunk[-1] != 0:
            return False
        tree, leaf = idx >> self.hp, idx % (1 << self.hp)
        off, roots = N, b""
        for i in range(signed):
            g = i * (1 << self.a) + chunk[i]
            node = self.T(ad(0, tree, 3, leaf, 0, g), sig[off:off + N])
            off += N
            for z in range(1, self.a + 1):
                sib = sig[off:off + N]
                off += N
                node = self.T(ad(0, tree, 3, leaf, z, g >> z), (node + sib) if (g >> (z - 1)) % 2 == 0 else (sib + node))
            roots += node
        top = self.hypertree(self.T(ad(0, tree, 4, leaf), roots), sig, off, tree, leaf)
        return top is not None and top == self.root

    def verify_pfp(self, msg, sig, mixed=False):
        mmax = self.v["mmax"]
        t = self.k * (1 << self.a)
        B = (t - 1).bit_length()
        if mixed:
            ht_len = sum((4 if kind == "WOTS+C" else 0) + N * (self.chains(kind, w) + self.hp) for kind, w in self.v["layers"])
        else:
            ht_len = self.d * (4 + N * (self.l + self.hp))
        if len(sig) != N + N * (self.k + mmax) + ht_len:
            return False
        R = sig[:N]
        bits = self.bitstream(R, msg)
        idx = self.take(bits, 64) % (1 << self.h)
        chosen = []
        while len(chosen) < self.k:
            x = self.take(bits, B)
            if x < t and x not in chosen:
                chosen.append(x)
        tree, leaf = idx >> self.hp, idx % (1 << self.hp)
        off = N
        known = {}
        for x in sorted(chosen):
            known[x] = self.T(ad(0, tree, 3, leaf, 0, x), sig[off:off + N])
            off += N
        auth, aend = off, off + N * mmax
        width = t
        for lev in range(B):
            nxt, done = {}, set()
            for x in sorted(known):
                if x in done:
                    continue
                y = x ^ 1
                if y in known:
                    lo, hi = min(x, y), max(x, y)
                    nxt[x >> 1] = self.T(ad(0, tree, 3, leaf, lev + 1, x >> 1), known[lo] + known[hi])
                    done.update((x, y))
                elif y < width:
                    if auth + N > aend:
                        return False
                    sib = sig[auth:auth + N]
                    auth += N
                    nxt[x >> 1] = self.T(ad(0, tree, 3, leaf, lev + 1, x >> 1), (known[x] + sib) if x % 2 == 0 else (sib + known[x]))
                    done.add(x)
                else:
                    nxt[x >> 1] = known[x]
                    done.add(x)
            known, width = nxt, (width + 1) // 2
        if len(known) != 1 or 0 not in known:
            return False
        if sig[auth:aend] != bytes(aend - auth):
            return False
        top = (self.hypertree_mixed if mixed else self.hypertree)(known[0], sig, aend, tree, leaf)
        return top is not None and top == self.root

    @staticmethod
    def chains(kind, w):
        lgw = w.bit_length() - 1
        l1 = 128 // lgw
        if kind == "WOTS+C":
            return l1
        return l1 + ((l1 * (w - 1)).bit_length() - 1) // lgw + 1

    def hypertree_mixed(self, node, sig, off, tree, leaf):
        """Layer i uses (kind, w) = layers[i]: WOTS+C signs Tfull(ADRS type 7, node || ctr) under the target
        sum of its w; WOTS+ signs the node's own digits followed by a FIPS 205 checksum."""
        for layer, (kind, w) in enumerate(self.v["layers"]):
            lgw = w.bit_length() - 1
            l1 = 128 // lgw
            if kind == "WOTS+C":
                ctr = sig[off:off + 4]
                off += 4
                dig = int.from_bytes(self.Tfull(ad(layer, tree, 7, leaf), node + ctr), "big")
                digits = [(dig >> (256 - lgw * (i + 1))) & (w - 1) for i in range(l1)]
                if sum(digits) != self.v["swns"][layer]:
                    return None
            else:
                x = int.from_bytes(node, "big")
                digits = [(x >> (128 - lgw * (i + 1))) & (w - 1) for i in range(l1)]
                csum = sum(w - 1 - m for m in digits)
                l2 = self.chains(kind, w) - l1
                digits += [(csum >> (lgw * (l2 - 1 - i))) & (w - 1) for i in range(l2)]
            tops = b""
            for i, s_ in enumerate(digits):
                x = sig[off:off + N]
                off += N
                for j in range(s_, w - 1):
                    x = self.T(ad(layer, tree, 0, leaf, i, j), x)
                tops += x
            node = self.T(ad(layer, tree, 1, leaf), tops)
            pos = leaf
            for z in range(1, self.hp + 1):
                sib = sig[off:off + N]
                off += N
                node = self.T(ad(layer, tree, 2, 0, z, pos >> 1), (node + sib) if pos % 2 == 0 else (sib + node))
                pos >>= 1
            leaf = tree % (1 << self.hp)
            tree = tree >> self.hp
        return node


def main():
    rows = []
    vec = {}
    for f in sorted(glob.glob("vectors/*.json")):
        j = json.load(open(f))
        if j.get("name", "").startswith("k16_") if isinstance(j, dict) else False:
            continue                         # KECCAK256 vectors (HBS_HASH=keccak); this verifier hashes with SHA-256
        if isinstance(j, dict) and j.get("family") in ("W+C", "W+C_F+C", "W+C_P+FP", "W+C_P+FP mixed") and j.get("sigs"):
            vec[j["name"]] = j
    valid = bad_valid = 0
    for n, v in vec.items():
        K = Key(v)
        for i, (m, s) in enumerate(zip(v["msgs"], v["sigs"])):
            ok = K.verify(bytes.fromhex(m), bytes.fromhex(s))
            expect = not n.startswith(("fcng_", "pfp_ns_", "fcng_ns_", "mx_ns_"))
            rows.append(dict(source=n, i=i, field="valid", expected=int(expect), accepted=int(ok)))
            valid += 1
            bad_valid += ok != expect
    tampered = wrong = 0
    for f in ("vectors/tamper_forsc.json", "vectors/tamper_pfp.json", "vectors/tamper_extra_forsc.json",
              "vectors/tamper_extra_pfp.json", "vectors/tamper_mixed.json", "vectors/tamper_extra_mixed.json"):
        for e in json.load(open(f)):
            v = vec.get(e["set"])
            if v is None:                    # key-only files of the rule-violating sets
                v = json.load(open(f"vectors/{e['set']}.json"))
                v.setdefault("family", "W+C_P+FP" if "mmax" in v else ("W+C_F+C" if v.get("forsc") else "W+C"))
                vec[e["set"]] = v
            ok = Key(v).verify(bytes.fromhex(e["msg"]), bytes.fromhex(e["sig"]))
            rows.append(dict(source=f.split("/")[-1], i=e["i"], field=e["field"], expected=0, accepted=int(ok)))
            tampered += 1
            wrong += ok
    with open("results/indep_verify.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"signatures from vectors: {valid}, verdict differs from expectation: {bad_valid}")
    print(f"tampered/rule-violating/boundary: {tampered}, accepted: {wrong}")
    return 0 if bad_valid == 0 and wrong == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
