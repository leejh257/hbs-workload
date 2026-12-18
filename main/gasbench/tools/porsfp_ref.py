"""Reference signer and verifier for the W+C_P+FP family (WOTS+C hypertree, PORS+FP few-time layer).

Instantiation (n = 16, SHA-256, FIPS 205 "simple" tweakable hashes):
  Th(seed, ADRS, M)  = Trunc16(SHA-256(PK.seed | 0^48 | ADRSc | M))      (F, H, T_l)
  Thc(seed, ADRS, M) = SHA-256(PK.seed | 0^48 | ADRSc | M), untruncated   (WOTS+C digest)
  PRF(seed, sk, ADRS)= Trunc16(SHA-256(PK.seed | 0^48 | ADRSc | SK.seed))
  ADRSc (22 B)       = layer(1) | tree(8) | type(1) | w1(4) | w2(4) | w3(4)
Types: 0 WOTS_HASH, 1 WOTS_PK, 2 TREE, 3 PORS_TREE, 5 WOTS_PRF, 6 PORS_PRF, 7 WOTS_C.

WOTS+C: l = ceil(128 / lg w) chains, no checksum; the signer searches a 4-byte counter until the
first l*lg w bits of Thc(seed, WOTS_C, M | ctr) give base-w digits that sum to S_wn.
PORS+FP: one tree of t = k*2^a leaves (left-aligned; a node without a right sibling is promoted
unhashed), k distinct indices sampled from the H_msg stream (ceil(log2 t)-bit chunks, rejecting
values >= t and repeats), Octopus authentication set of at most mmax nodes; the signer grinds the
randomizer R until the set fits.  H_msg: inner = SHA-256(R | seed | root | M); stream block c =
SHA-256(R | seed | inner | c (4 B)).  The first 8 stream bytes give the h-bit hypertree index.

Unused authentication slots must be zero.
Signature: R (16) | k leaf secrets in increasing index order (16 each) | mmax auth nodes (16 each,
zero-padded) | per layer: ctr (4) | l chain values (16 each) | h/d auth nodes (16 each).
"""
import hashlib, os, struct, math

N = 16
PAD = b"\x00" * 48
CALLS = None  # list of SHA-256 input lengths when counting


if os.environ.get("HBS_HASH") == "keccak":      # KECCAK256 variant (src/*Keccak.sol, tools/make_keccak.py)
    from Crypto.Hash import keccak as _keccak

    def _h(b):
        return _keccak.new(digest_bits=256, data=b).digest()
else:
    def _h(b):
        return hashlib.sha256(b).digest()


def sha(b):
    if CALLS is not None:
        CALLS.append(len(b))
    return _h(b)


def adrs(layer=0, tree=0, typ=0, w1=0, w2=0, w3=0):
    return bytes([layer]) + tree.to_bytes(8, "big") + bytes([typ]) + struct.pack(">III", w1, w2, w3)



# Test hooks (tools/tamper_extra.py only): NOSUM_SIGN makes the signer take the first WOTS+C counter whose
# digit sum is NOT the target, NOSUM_VERIFY makes the verifier skip the target-sum check.
NOSUM_SIGN = False
NOSUM_VERIFY = False
# CHECK_LEAST = True makes verify() also reject a WOTS+C counter that is not the least 32-bit big-endian counter
# with digit sum S (hypothesis H5, ESM S3). A signer runs this before release: it catches a counter search that
# skipped a valid counter, which full verification alone does not (the signature is valid but gives a second,
# incomparable digit vector for the node). Verifiers on chain do not need it.
CHECK_LEAST = False
# CHECKED caches nodes of layers >= 1 whose counter has been checked once ((layer, tree, leaf, node) -> counter):
# an upper-layer node is signed again and again, so its counter is searched once and then compared; the layer-0
# node (the few-time root) changes with every signature and is always searched again.
CHECKED = {}


def _least_ok(V, P, layer, tree, leaf, node, ctr):
    key = (layer, tree, leaf, node)
    if layer > 0 and key in CHECKED:
        return CHECKED[key] == ctr
    ok = not any(sum(V.digits(V.thc(adrs(layer, tree, 7, leaf), node + c.to_bytes(4, "big")))) == P.swn
                 for c in range(int.from_bytes(ctr, "big")))
    if ok and layer > 0:
        CHECKED[key] = ctr
    return ok

class Params:
    def __init__(self, h, d, a, k, w, mmax, swn):
        self.h, self.d, self.a, self.k, self.w, self.mmax, self.swn = h, d, a, k, w, mmax, swn
        self.hp = h // d
        self.lgw = w.bit_length() - 1
        self.l = -(-128 // self.lgw)
        self.t = k << a
        self.B = (self.t - 1).bit_length()
        self.siglen = 16 + 16 * (k + mmax) + d * (4 + 16 * self.l + 16 * self.hp)


class Scheme:
    def __init__(self, P, seed=None):
        self.P = P
        rnd = seed or os.urandom(48)
        self.sk_seed, self.sk_prf, self.pk_seed = rnd[:16], rnd[16:32], rnd[32:48]
        self._top = None

    # tweakable hashes
    def th(self, ad, m):
        return sha(self.pk_seed + PAD + ad + m)[:N]

    def thc(self, ad, m):
        return sha(self.pk_seed + PAD + ad + m)

    def prf(self, ad):
        return sha(self.pk_seed + PAD + ad + self.sk_seed)[:N]

    # WOTS+C
    def digits(self, dig):
        P = self.P
        x = int.from_bytes(dig, "big")
        return [(x >> (256 - (i + 1) * P.lgw)) & (P.w - 1) for i in range(P.l)]

    def chain(self, x, layer, tree, kp, i, s, steps):
        for j in range(s, s + steps):
            x = self.th(adrs(layer, tree, 0, kp, i, j), x)
        return x

    def wots_pk(self, layer, tree, kp):
        P = self.P
        ends = [self.chain(self.prf(adrs(layer, tree, 5, kp, i, 0)), layer, tree, kp, i, 0, P.w - 1) for i in range(P.l)]
        return self.th(adrs(layer, tree, 1, kp), b"".join(ends))

    def wots_sign(self, m, layer, tree, kp):
        P = self.P
        ctr = 0
        while True:
            dg = self.digits(self.thc(adrs(layer, tree, 7, kp), m + ctr.to_bytes(4, "big")))
            if (sum(dg) != P.swn) if NOSUM_SIGN else (sum(dg) == P.swn):
                break
            ctr += 1
        vals = [self.chain(self.prf(adrs(layer, tree, 5, kp, i, 0)), layer, tree, kp, i, 0, dg[i]) for i in range(P.l)]
        return ctr.to_bytes(4, "big") + b"".join(vals), ctr

    # Merkle tree of one layer
    def subtree(self, layer, tree):
        P = self.P
        lv = [self.wots_pk(layer, tree, i) for i in range(1 << P.hp)]
        levels = [lv]
        for z in range(1, P.hp + 1):
            lv = [self.th(adrs(layer, tree, 2, 0, z, i), lv[2 * i] + lv[2 * i + 1]) for i in range(len(lv) // 2)]
            levels.append(lv)
        return levels

    def pk_root(self):
        if self._top is None:
            self._top = self.subtree(self.P.d - 1, 0)
        return self._top[-1][0]

    # H_msg stream and index sampling
    def stream(self, R, root, msg):
        inner = sha(R + self.pk_seed + root + msg)
        c = 0
        while True:
            yield sha(R + self.pk_seed + inner + c.to_bytes(4, "big"))
            c += 1

    def indices(self, R, root, msg):
        P = self.P
        g = self.stream(R, root, msg)
        buf = next(g)
        idx = int.from_bytes(buf[:8], "big") & ((1 << P.h) - 1)
        pos = 64  # bit position in the stream
        bits = int.from_bytes(buf, "big")
        nbits = 256
        out = []
        while len(out) < P.k:
            while pos + P.B > nbits:
                bits = (bits << 256) | int.from_bytes(next(g), "big")
                nbits += 256
            v = (bits >> (nbits - pos - P.B)) & ((1 << P.B) - 1)
            pos += P.B
            if v < P.t and v not in out:
                out.append(v)
        return idx, out

    # PORS tree and Octopus
    def level_sizes(self):
        P = self.P
        n = [P.t]
        for _ in range(P.B):
            n.append((n[-1] + 1) // 2)
        return n

    def octopus_count(self, sel):
        P = self.P
        n = self.level_sizes()
        S = sorted(sel)
        m = 0
        for j in range(P.B):
            par = []
            i = 0
            while i < len(S):
                x = S[i]
                if x % 2 == 0 and i + 1 < len(S) and S[i + 1] == x + 1:
                    i += 2
                else:
                    if (x ^ 1) < n[j]:
                        m += 1
                    i += 1
                par.append(x >> 1)
            S = sorted(set(par))
        return m

    def pors_tree(self, tree, kp):
        P = self.P
        sk = [self.prf(adrs(0, tree, 6, kp, 0, i)) for i in range(P.t)]
        lv = [self.th(adrs(0, tree, 3, kp, 0, i), sk[i]) for i in range(P.t)]
        levels = [lv]
        for j in range(P.B):
            nx = []
            for i in range((len(lv) + 1) // 2):
                if 2 * i + 1 < len(lv):
                    nx.append(self.th(adrs(0, tree, 3, kp, j + 1, i), lv[2 * i] + lv[2 * i + 1]))
                else:
                    nx.append(lv[2 * i])
            lv = nx
            levels.append(lv)
        return sk, levels

    def octopus_auth(self, sel, levels):
        n = [len(L) for L in levels]
        S = sorted(sel)
        auth = []
        for j in range(self.P.B):
            par = []
            i = 0
            while i < len(S):
                x = S[i]
                if x % 2 == 0 and i + 1 < len(S) and S[i + 1] == x + 1:
                    i += 2
                else:
                    if (x ^ 1) < n[j]:
                        auth.append(levels[j][x ^ 1])
                    i += 1
                par.append(x >> 1)
            S = sorted(set(par))
        return auth

    def sign(self, msg, opt=b""):
        P = self.P
        root = self.pk_root()
        attempts = 0
        while True:
            R = hashlib.sha256(self.sk_prf + opt + msg + attempts.to_bytes(4, "big")).digest()[:N]
            attempts += 1
            idx, sel = self.indices(R, root, msg)
            if self.octopus_count(sel) <= P.mmax:
                break
        tree, leaf = idx >> P.hp, idx & ((1 << P.hp) - 1)
        sk, levels = self.pors_tree(tree, leaf)
        auth = self.octopus_auth(sel, levels)
        sig = R + b"".join(sk[i] for i in sorted(sel)) + b"".join(auth) + b"\x00" * (16 * (P.mmax - len(auth)))
        node = levels[-1][0]
        for layer in range(P.d):
            ws, _ = self.wots_sign(node, layer, tree, leaf)
            lv = self._top if (layer == P.d - 1 and self._top is not None) else self.subtree(layer, tree)
            path = [lv[z][(leaf >> z) ^ 1] for z in range(P.hp)]
            sig += ws + b"".join(path)
            node = lv[-1][0]
            leaf, tree = tree & ((1 << P.hp) - 1), tree >> P.hp
        assert node == root and len(sig) == P.siglen
        return sig, attempts


def verify(P, pk_seed, root, msg, sig):
    """Independent verifier; returns (ok, sha256 call input lengths)."""
    global CALLS
    CALLS = []
    try:
        if len(sig) != P.siglen:
            return False, CALLS
        V = Scheme.__new__(Scheme)
        V.P, V.pk_seed = P, pk_seed
        R = sig[:16]
        idx, sel = V.indices(R, root, msg)
        tree, leaf = idx >> P.hp, idx & ((1 << P.hp) - 1)
        S = sorted(sel)
        off = 16
        cur = []
        for x in S:
            cur.append((x, V.th(adrs(0, tree, 3, leaf, 0, x), sig[off:off + 16])))
            off += 16
        aoff, aend = off, off + 16 * P.mmax
        n = V.level_sizes()
        for j in range(P.B):
            nxt = []
            i = 0
            while i < len(cur):
                x, v = cur[i]
                if x % 2 == 0 and i + 1 < len(cur) and cur[i + 1][0] == x + 1:
                    nxt.append((x >> 1, V.th(adrs(0, tree, 3, leaf, j + 1, x >> 1), v + cur[i + 1][1])))
                    i += 2
                    continue
                if (x ^ 1) < n[j]:
                    if aoff >= aend:
                        return False, CALLS
                    s = sig[aoff:aoff + 16]
                    aoff += 16
                    pair = v + s if x % 2 == 0 else s + v
                    nxt.append((x >> 1, V.th(adrs(0, tree, 3, leaf, j + 1, x >> 1), pair)))
                else:
                    nxt.append((x >> 1, v))
                i += 1
            cur = nxt
        node = cur[0][1]
        if any(sig[aoff:aend]):  # unused authentication slots must be zero (no malleability)
            return False, CALLS
        off = aend
        for layer in range(P.d):
            ctr = sig[off:off + 4]
            dg = V.digits(V.thc(adrs(layer, tree, 7, leaf), node + ctr))
            if sum(dg) != P.swn and not NOSUM_VERIFY:
                return False, CALLS
            if CHECK_LEAST and not _least_ok(V, P, layer, tree, leaf, node, ctr):
                return False, CALLS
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
        return node == root, CALLS
    finally:
        calls = CALLS
        CALLS = None
