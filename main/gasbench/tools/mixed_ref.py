"""Reference signer and verifier for PORS+FP with a mixed hypertree: each layer uses either WOTS+ with
checksum (FIPS 205 style, any w) or WOTS+C (no checksum, counter search).

Same instantiation as porsfp_ref.py (n = 16, SHA-256, 22-byte ADRSc, H_msg stream, PORS+FP few-time layer
with Octopus bound mmax and zero-filled unused slots). Layer i (0 = bottom) has kind "WOTS+" or "WOTS+C"
and its own w.
WOTS+ layer: l1 = 128 / lg w message digits of the signed node (most significant first), l2 checksum
digits: the base-w representation of sum(w - 1 - m_i), most significant first, with
l2 = floor(log2(l1 (w - 1)) / lg w) + 1.
Signature: R | k leaf secrets | mmax Octopus slots | per layer: [ctr (4), WOTS+C only] | l chain values |
           h/d auth nodes.
"""
import hashlib

import porsfp_ref as P0
from porsfp_ref import adrs, N


def wl(kind, w):
    lgw = w.bit_length() - 1
    l1 = -(-128 // lgw)
    if kind == "WOTS+C":
        return lgw, l1, 0
    l2 = (l1 * (w - 1)).bit_length() - 1
    return lgw, l1, l2 // lgw + 1


class Params:
    def __init__(self, h, d, a, k, layers, mmax, swn):
        """layers: list of (kind, w) per layer, bottom first; swn: dict w -> WOTS+C target sum."""
        assert len(layers) == d
        self.h, self.d, self.a, self.k, self.mmax = h, d, a, k, mmax
        self.layers = layers
        self.swn = {w: swn[w] for kind, w in layers if kind == "WOTS+C"}
        self.hp = h // d
        self.t = k << a
        self.B = (self.t - 1).bit_length()
        self.lay = [wl(kd, w) for kd, w in layers]          # (lgw, l1, l2)
        self.siglen = 16 + 16 * (k + mmax) + sum(
            (4 if kd == "WOTS+C" else 0) + 16 * (l1 + l2) + 16 * self.hp
            for (kd, _), (_, l1, l2) in zip(layers, self.lay))


def digits_of(x, nbits, lgw, count):
    return [(x >> (nbits - (i + 1) * lgw)) & ((1 << lgw) - 1) for i in range(count)]


class Scheme(P0.Scheme):
    def _lw(self, layer):
        kd, w = self.P.layers[layer]
        lgw, l1, l2 = self.P.lay[layer]
        return kd, w, lgw, l1, l2

    def wots_pk(self, layer, tree, kp):
        kd, w, lgw, l1, l2 = self._lw(layer)
        ends = [self.chain(self.prf(adrs(layer, tree, 5, kp, i, 0)), layer, tree, kp, i, 0, w - 1)
                for i in range(l1 + l2)]
        return self.th(adrs(layer, tree, 1, kp), b"".join(ends))

    def msg_digits(self, layer, tree, kp, m):
        """(prefix bytes, digits) for signing node m at this layer (WOTS+C searches the counter)."""
        kd, w, lgw, l1, l2 = self._lw(layer)
        if kd == "WOTS+":
            dg = digits_of(int.from_bytes(m, "big"), 128, lgw, l1)
            cs = sum(w - 1 - x for x in dg)
            return b"", dg + digits_of(cs, l2 * lgw, lgw, l2)
        ctr = 0
        while True:
            x = int.from_bytes(self.thc(adrs(layer, tree, 7, kp), m + ctr.to_bytes(4, "big")), "big")
            dg = digits_of(x, 256, lgw, l1)
            if (sum(dg) != self.P.swn[w]) if P0.NOSUM_SIGN else (sum(dg) == self.P.swn[w]):
                return ctr.to_bytes(4, "big"), dg
            ctr += 1

    def wots_sign(self, m, layer, tree, kp):
        pre, dg = self.msg_digits(layer, tree, kp, m)
        vals = [self.chain(self.prf(adrs(layer, tree, 5, kp, i, 0)), layer, tree, kp, i, 0, dg[i])
                for i in range(len(dg))]
        return pre + b"".join(vals), 0


def verify(P, pk_seed, root, msg, sig):
    """Independent verifier; returns (ok, sha256 call input lengths)."""
    P0.CALLS = []
    try:
        if len(sig) != P.siglen:
            return False, P0.CALLS
        V = P0.Scheme.__new__(P0.Scheme)
        V.P, V.pk_seed = P, pk_seed
        R = sig[:16]
        idx, sel = V.indices(R, root, msg)
        tree, leaf = idx >> P.hp, idx & ((1 << P.hp) - 1)
        off = 16
        cur = []
        for x in sorted(sel):
            cur.append((x, V.th(adrs(0, tree, 3, leaf, 0, x), sig[off:off + 16])))
            off += 16
        aoff, aend = off, off + 16 * P.mmax
        n = V.level_sizes()
        for j in range(P.B):
            nxt, i = [], 0
            while i < len(cur):
                x, v = cur[i]
                if x % 2 == 0 and i + 1 < len(cur) and cur[i + 1][0] == x + 1:
                    nxt.append((x >> 1, V.th(adrs(0, tree, 3, leaf, j + 1, x >> 1), v + cur[i + 1][1])))
                    i += 2
                    continue
                if (x ^ 1) < n[j]:
                    if aoff >= aend:
                        return False, P0.CALLS
                    s = sig[aoff:aoff + 16]
                    aoff += 16
                    nxt.append((x >> 1, V.th(adrs(0, tree, 3, leaf, j + 1, x >> 1), v + s if x % 2 == 0 else s + v)))
                else:
                    nxt.append((x >> 1, v))
                i += 1
            cur = nxt
        node = cur[0][1]
        if any(sig[aoff:aend]):
            return False, P0.CALLS
        off = aend
        for layer in range(P.d):
            kd, w = P.layers[layer]
            lgw, l1, l2 = P.lay[layer]
            if kd == "WOTS+C":
                dg = digits_of(int.from_bytes(V.thc(adrs(layer, tree, 7, leaf), node + sig[off:off + 4]), "big"),
                               256, lgw, l1)
                if sum(dg) != P.swn[w] and not P0.NOSUM_VERIFY:
                    return False, P0.CALLS
                off += 4
            else:
                dg = digits_of(int.from_bytes(node, "big"), 128, lgw, l1)
                dg += digits_of(sum(w - 1 - x for x in dg), l2 * lgw, lgw, l2)
            ends = []
            for i in range(l1 + l2):
                ends.append(V.chain(sig[off:off + 16], layer, tree, leaf, i, dg[i], w - 1 - dg[i]))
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
