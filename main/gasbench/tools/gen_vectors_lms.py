"""LMS and HSS test vectors for src/LmsVerifierSha.sol, made and checked with pyhsslms, an independent RFC 8554 /
SP 800-208 implementation.

Usage: python tools/gen_vectors_lms.py NAME:n,w,h,levels[:sparse] [...]   (w: RFC 8554's bits per digit, 1, 2, 4 or 8)
Full keys (every one-time key generated) for h <= 10; with ':sparse' the signing leaf's LM-OTS key is real and the
other 2^h - 1 leaves are replaced by random authentication-path nodes, the public key being the root they give. A
verifier does exactly the same work on such a signature as on one from a full tree, which would take 2^h one-time
key generations (2^20 or 2^25) in Python. pyhsslms verifies every signature (and rejects a tampered copy) before it
is written. Writes vectors/NAME.json."""
import json, os, sys
import pyhsslms.pyhsslms as P

OTS = {(24, 1): P.lmots_sha256_n24_w1, (24, 2): P.lmots_sha256_n24_w2, (24, 4): P.lmots_sha256_n24_w4,
       (24, 8): P.lmots_sha256_n24_w8, (32, 1): P.lmots_sha256_n32_w1, (32, 2): P.lmots_sha256_n32_w2,
       (32, 4): P.lmots_sha256_n32_w4, (32, 8): P.lmots_sha256_n32_w8}
LMS = {(24, h): getattr(P, f"lms_sha256_m24_h{h}") for h in (5, 10, 15, 20, 25)}
LMS.update({(32, h): getattr(P, f"lms_sha256_m32_h{h}") for h in (5, 10, 15, 20, 25)})
NSIG = int(os.environ.get("NSIG", "4"))


class SparseLms:
    """One LMS key of which only the leaves that sign are real; the rest of the tree is random."""
    def __init__(self, n, lgw, h):
        self.n, self.h = n, h
        self.ots_t, self.lms_t = OTS[(n, lgw)], LMS[(n, h)]
        self.I, self.SEED = os.urandom(16), os.urandom(n)
        self.q = int.from_bytes(os.urandom(4), "big") % (1 << h)
        self.path = [os.urandom(n) for _ in range(h)]
        priv = P.LmotsPrivateKey(I=self.I, q=P.u32(self.q), SEED=self.SEED, lmots_type=self.ots_t)
        self.priv = priv
        K = priv.publicKey().K
        node = (1 << h) + self.q
        tmp = P.H("sha256", self.I + P.u32(node) + P.D_LEAF + K, n)
        for sib in self.path:
            par = node // 2
            tmp = P.H("sha256", self.I + P.u32(par) + P.D_INTR + ((sib + tmp) if node % 2 else (tmp + sib)), n)
            node = par
        self.root = tmp
        self.used = False

    def sign(self, msg):
        assert not self.used, "one signature per sparse key (its leaf is used once)"
        self.used = True
        return P.u32(self.q) + self.priv.sign(msg) + self.lms_t + b"".join(self.path)

    def pub(self):
        return P.LmsPublicKey(self.I, self.root, self.lms_t, self.ots_t)


def make_key(n, lgw, h, sparse):
    if sparse:
        return SparseLms(n, lgw, h)
    k = P.LmsPrivateKey(lms_type=LMS[(n, h)], lmots_type=OTS[(n, lgw)])
    return k


def pubkey(k):
    return k.pub() if isinstance(k, SparseLms) else k.publicKey()


for arg in sys.argv[1:]:
    name, ps, *opt = arg.split(":")
    n, lgw, h, L = map(int, ps.split(","))
    sparse = bool(opt and opt[0] == "sparse")
    msgs, sigs, Is, roots = [], [], [], []
    top_full = None if sparse else make_key(n, lgw, h, False)
    for i in range(NSIG):
        if sparse:
            keys = [make_key(n, lgw, h, True) for _ in range(L)]
        else:
            keys = [top_full] + [make_key(n, lgw, h, False) for _ in range(L - 1)]
        msg = os.urandom(32 + 4 * i)
        if L == 1:
            sig = keys[0].sign(msg)
        else:
            # HSS (RFC 8554, Sect. 6): level j signs the serialized public key of level j+1
            parts = [P.u32(L - 1)]
            for j in range(L - 1):
                pk_next = pubkey(keys[j + 1]).serialize()
                parts += [keys[j].sign(pk_next), pk_next]
            parts.append(keys[-1].sign(msg))
            sig = b"".join(parts)
        top = pubkey(keys[0])
        # independent check with pyhsslms: each level's LMS signature under its public key
        off = 0 if L == 1 else 4
        cur = top
        for j in range(L):
            ls = P.LmsSignature.sizeof(sig[off:])
            lsig = sig[off:off + ls]
            m = msg if j == L - 1 else sig[off + ls:off + ls + 24 + n]
            assert cur.verify(m, lsig), (name, i, j)
            bad = bytearray(lsig); bad[len(bad) // 2] ^= 1
            assert not cur.verify(m, bytes(bad))
            if j < L - 1:
                cur = P.LmsPublicKey.deserialize(m)
            off += ls + (24 + n if j < L - 1 else 0)
        assert off == len(sig)
        msgs.append(msg.hex()); sigs.append(sig.hex()); Is.append(top.I.hex()); roots.append(top.K.hex())
    json.dump(dict(name=name, family="LMS" if L == 1 else "HSS", n=n, lgw=lgw, h=h, levels=L, sparse=sparse,
                   otstype=int.from_bytes(OTS[(n, lgw)], "big"), lmstype=int.from_bytes(LMS[(n, h)], "big"),
                   siglen=len(sig), msgs=msgs, sigs=sigs, I=Is, root=roots), open(f"vectors/{name}.json", "w"))
    print(f"{name}: n={n} w={lgw} h={h} L={L} sparse={sparse} siglen={len(sig)}", flush=True)
