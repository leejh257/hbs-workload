"""Reference signer and verifier for the W+C and W+C_F+C families (WOTS+C hypertree; FORS or FORS+C
few-time layer).

Same instantiation as porsfp_ref.py (n = 16, SHA-256, FIPS 205 "simple" tweakable hashes, 22-byte ADRSc,
WOTS+C hypertree, H_msg stream). Additional ADRS types: 3 FORS_TREE (w1 = key pair, w2 = height,
w3 = global node index), 4 FORS_ROOTS (w1 = key pair), 6 FORS_PRF.

FORS: k trees of 2^a leaves; after the 64-bit hypertree index the H_msg stream gives k chunks of a bits,
chunk i selecting leaf i*2^a + chunk in the global FORS index space. The k roots are compressed with
T_k (type 4).
FORS+C (Hulsing, Kudinov, Ronen, Yogev 2023): the signer grinds the randomizer R until the last chunk is
zero; that tree is omitted from the signature and from the root compression (T_{k-1}); the verifier
rejects a randomizer whose last chunk is non-zero.

Signature: R (16) | per signed tree: leaf secret (16) | a auth nodes (16 each) |
           per layer: ctr (4) | l chain values (16 each) | h/d auth nodes (16 each).
"""
import hashlib
import os

import porsfp_ref as P0
from porsfp_ref import adrs, N


class Params:
    def __init__(self, h, d, a, k, w, swn, forsc):
        self.h, self.d, self.a, self.k, self.w, self.swn = h, d, a, k, w, swn
        self.forsc = int(bool(forsc))
        self.kk = k - self.forsc                      # signed trees
        self.hp = h // d
        self.lgw = w.bit_length() - 1
        self.l = -(-128 // self.lgw)
        self.siglen = 16 + self.kk * (1 + a) * 16 + d * (4 + 16 * self.l + 16 * self.hp)


def chunks(P, R, pk_seed, root, msg):
    """Hypertree index and the k FORS chunks from the H_msg stream (same stream as PORS+FP)."""
    inner = P0.sha(R + pk_seed + root + msg)
    need = 64 + P.k * P.a
    nblk = -(-need // 256)
    bits = 0
    for c in range(nblk):
        bits = (bits << 256) | int.from_bytes(P0.sha(R + pk_seed + inner + c.to_bytes(4, "big")), "big")
    tot = 256 * nblk
    idx = (bits >> (tot - 64)) & ((1 << P.h) - 1)
    out = [(bits >> (tot - 64 - (i + 1) * P.a)) & ((1 << P.a) - 1) for i in range(P.k)]
    return idx, out


class Scheme(P0.Scheme):
    """Reuses the WOTS+C hypertree of porsfp_ref.Scheme (wots_sign, subtree, pk_root)."""

    def fors_tree(self, tree, kp, i):
        P = self.P
        base = i << P.a
        sk = [self.prf(adrs(0, tree, 6, kp, 0, base + j)) for j in range(1 << P.a)]
        lv = [self.th(adrs(0, tree, 3, kp, 0, base + j), sk[j]) for j in range(1 << P.a)]
        levels = [lv]
        for z in range(1, P.a + 1):
            off = base >> z
            lv = [self.th(adrs(0, tree, 3, kp, z, off + j), lv[2 * j] + lv[2 * j + 1]) for j in range(len(lv) // 2)]
            levels.append(lv)
        return sk, levels

    def sign(self, msg, opt=b""):
        P = self.P
        root = self.pk_root()
        attempts = 0
        while True:
            R = hashlib.sha256(self.sk_prf + opt + msg + attempts.to_bytes(4, "big")).digest()[:N]
            attempts += 1
            idx, ch = chunks(P, R, self.pk_seed, root, msg)
            if not P.forsc or ch[-1] == 0 or opt == b"nogrind":
                break
        tree, leaf = idx >> P.hp, idx & ((1 << P.hp) - 1)
        sig = R
        roots = []
        for i in range(P.kk):
            sk, levels = self.fors_tree(tree, leaf, i)
            x = ch[i]
            sig += sk[x] + b"".join(levels[z][(x >> z) ^ 1] for z in range(P.a))
            roots.append(levels[-1][0])
        node = self.th(adrs(0, tree, 4, leaf), b"".join(roots))
        for layer in range(P.d):
            ws, _ = self.wots_sign(node, layer, tree, leaf)
            lv = self._top if (layer == P.d - 1 and self._top is not None) else self.subtree(layer, tree)
            sig += ws + b"".join(lv[z][(leaf >> z) ^ 1] for z in range(P.hp))
            node = lv[-1][0]
            leaf, tree = tree & ((1 << P.hp) - 1), tree >> P.hp
        assert node == root and len(sig) == P.siglen
        return sig, attempts


def verify(P, pk_seed, root, msg, sig, check_forced=True):
    """Independent verifier; returns (ok, sha256 call input lengths). check_forced=False skips the FORS+C
    zero-chunk check (only to show, in tools/tamper_forsc.py, that the check is what rejects an unground R)."""
    P0.CALLS = []
    try:
        if len(sig) != P.siglen:
            return False, P0.CALLS
        V = P0.Scheme.__new__(P0.Scheme)
        V.P, V.pk_seed = P, pk_seed
        R = sig[:16]
        idx, ch = chunks(P, R, pk_seed, root, msg)
        if P.forsc and check_forced and ch[-1] != 0:
            return False, P0.CALLS
        tree, leaf = idx >> P.hp, idx & ((1 << P.hp) - 1)
        off = 16
        roots = []
        for i in range(P.kk):
            gi = (i << P.a) + ch[i]
            node = V.th(adrs(0, tree, 3, leaf, 0, gi), sig[off:off + 16])
            off += 16
            for z in range(P.a):
                s = sig[off:off + 16]
                off += 16
                pair = node + s if ((gi >> z) & 1) == 0 else s + node
                node = V.th(adrs(0, tree, 3, leaf, z + 1, gi >> (z + 1)), pair)
            roots.append(node)
        node = V.th(adrs(0, tree, 4, leaf), b"".join(roots))
        for layer in range(P.d):
            ctr = sig[off:off + 4]
            dg = V.digits(V.thc(adrs(layer, tree, 7, leaf), node + ctr))
            if sum(dg) != P.swn and not P0.NOSUM_VERIFY:
                return False, P0.CALLS
            if P0.CHECK_LEAST and any(sum(V.digits(V.thc(adrs(layer, tree, 7, leaf), node + c.to_bytes(4, "big"))))
                                      == P.swn for c in range(int.from_bytes(ctr, "big"))):
                return False, P0.CALLS
            off += 4
            ends = []
            for i in range(P.l):
                ends.append(V.chain(sig[off:off + 16], layer, tree, leaf, i, dg[i], P.w - 1 - dg[i]))
                off += 16
            node = V.th(adrs(layer, tree, 1, leaf), b"".join(ends))
            ti = leaf
            for z in range(P.hp):
                s = sig[off:off + 16]
                off += 16
                pair = node + s if (ti & 1) == 0 else s + node
                ti >>= 1
                node = V.th(adrs(layer, tree, 2, 0, z + 1, ti), pair)
            leaf, tree = tree & ((1 << P.hp) - 1), tree >> P.hp
        return node == root, P0.CALLS
    finally:
        P0.CALLS = None
