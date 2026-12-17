"""Key separation and signature budget for the reference signers (Sect. 4.1 and 7 of the paper).

Key separation. A seed must never serve two parameter sets: a second target sum, w or a would release incomparable
one-time or few-time values for the same secrets. derive_keys() binds every secret to the parameter set:

    param_id = SHA-256("HBS-EVM param v1" | family | h | d | a | k | w | S | forced trees | m_max | per-layer config)
    (SK.seed | SK.prf | PK.seed) = HKDF-SHA256(salt = "HBS-EVM KDF v1", IKM = master,
                                               info = param_id | device index (4 bytes), L = 48)

so one master seed yields unrelated keys for different sets or devices.

Signature budget. StatefulSigner wraps a reference Scheme with a persistent counter. It writes the incremented
counter to stable storage (write, fsync, atomic rename) before it computes and releases a signature, so a crash can
lose a signature but never reuse one; it refuses ordinary signatures once q - c have been made and keeps the last
c = 1 for the rotation message (Sect. 7). The WOTS+C counter of every layer is the least counter with the target sum
(the signers search from zero), so re-signing the same message yields the same signature (tested below).
Run: python tools/keymgmt.py   (self-test)
"""
import hashlib, hmac, json, os, struct, tempfile


def _u32(*xs):
    return b"".join(struct.pack(">I", int(x)) for x in xs)


def param_id(family, P, layers=None):
    """Canonical identifier of a parameter set. family: 'W+C_F', 'W+C_F+C', 'W+C_P+FP' or 'mixed'."""
    forced = int(getattr(P, "forsc", 0))      # number of forced FORS+C trees (0 for FORS and PORS+FP)
    mmax = getattr(P, "mmax", 0)
    enc = b"HBS-EVM param v1" + family.encode() + b"\x00" + _u32(P.h, P.d, P.a, P.k, P.w, P.swn if not isinstance(P.swn, (list, tuple)) else 0, forced, mmax)
    if layers is not None:          # per-layer hypertrees: (kind, lg w, target) per layer
        enc += b"".join(_u32(*layer) for layer in layers)
    return hashlib.sha256(enc).digest()


def hkdf(ikm, salt, info, length):
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    out, t, i = b"", b"", 1
    while len(out) < length:
        t = hmac.new(prk, t + info + bytes([i]), hashlib.sha256).digest()
        out += t
        i += 1
    return out[:length]


def derive_keys(master, family, P, device=0, layers=None, chain_id=None):
    """48 bytes SK.seed | SK.prf | PK.seed for this parameter set and device (pass as Scheme(P, seed=...)).
    With chain_id, the key is also bound to one chain: the budget is per key, so an account that uses one key on
    several chains shares one budget across them, and a key per chain avoids counting across chains."""
    if len(master) < 32:
        raise ValueError("master seed must have at least 256 bits")
    info = param_id(family, P, layers) + _u32(device) + (b"" if chain_id is None else b"chain" + struct.pack(">Q", chain_id))
    return hkdf(master, b"HBS-EVM KDF v1", info, 48)


class BudgetExhausted(Exception):
    pass


def _sig(r):
    """The reference signers return (signature, randomizer attempts)."""
    return r[0] if isinstance(r, tuple) else r


class FaultDetected(Exception):
    pass


def release_check(verify, P, pk_seed, pk_root):
    """Check run before a signature leaves the signer (H5): full verification against PK.root, which catches a
    faulty node (grafting), and recomputation of every WOTS+C counter as the least 32-bit big-endian counter with
    digit sum S, which catches a counter search that skipped a valid counter. The second check is needed because
    such a signature is valid. Counters of upper-layer nodes are checked once and then compared with the cache
    (porsfp_ref.CHECKED; a device keeps it in protected storage), so the check costs one more counter search, at
    layer 0, per signature (analysis/release_check.py)."""
    import porsfp_ref as P0

    def check(msg, sig):
        old, P0.CHECK_LEAST = P0.CHECK_LEAST, True
        try:
            r = verify(P, pk_seed, pk_root, msg, sig)
            return bool(r[0] if isinstance(r, tuple) else r)
        finally:
            P0.CHECK_LEAST = old
    return check


class StatefulSigner:
    """Persistent signature counter around a reference Scheme. q: signature budget of the key; c: signatures kept
    for rotation (Sect. 7: rotate at L = q with c = 1)."""

    def __init__(self, scheme, pid, q, state_path, c=1, device=0, chain_id=None, check=None):
        """The state is bound to the parameter set, PK.seed, the device and (if the key is used on one chain only,
        as Sect. 7 recommends) the chain id; a lock file prevents two processes from signing with one state."""
        self.S, self.pid, self.q, self.c, self.path = scheme, pid.hex(), int(q), int(c), state_path
        self.check = check                 # release check, e.g. release_check(FR.verify, P, seed, root)
        self.bind = {"param_id": self.pid, "pk_seed": scheme.pk_seed.hex(), "device": int(device),
                     "chain_id": chain_id, "q": self.q}
        # one lock per key (PK.seed and device), not per state file, so that one key cannot be driven through two files
        lockname = hashlib.sha256(scheme.pk_seed + _u32(device)).hexdigest()[:32] + ".lock"
        self._lock = open(os.path.join(os.path.dirname(os.path.abspath(state_path)), lockname), "w")
        try:
            import fcntl
            fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (ImportError, OSError) as e:
            raise RuntimeError("state is in use by another signer") from e
        if os.path.exists(state_path):
            st = json.load(open(state_path))
            if any(st.get(k) != v for k, v in self.bind.items()):
                raise ValueError("state file belongs to another key, device, chain or budget")
            self.count = st["count"]
        else:
            self.count = 0
            self._persist(0)

    def _persist(self, count):
        d = os.path.dirname(os.path.abspath(self.path))
        fd, tmp = tempfile.mkstemp(dir=d)
        with os.fdopen(fd, "w") as f:
            json.dump(dict(self.bind, count=count), f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)
        dfd = os.open(d, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)

    def _next(self, limit):
        if self.count >= limit:
            raise BudgetExhausted(f"{self.count} signatures made, limit {limit}")
        self.count += 1
        self._persist(self.count)          # before the signature exists

    def _release(self, msg, sig):
        if self.check is not None and not self.check(msg, sig):
            raise FaultDetected("signature failed the release check; not released")
        return sig

    def sign(self, msg):
        self._next(self.q - self.c)
        return self._release(msg, _sig(self.S.sign(msg)))

    def sign_within(self, msg, gas_of, limit, tries=64):
        """Sign so that the verification gas of the signature, as a local, deterministic simulation of the verifier
        reports it (gas_of(sig); never a remote node, to which a draw would be released), is at most limit: the
        signer re-draws the randomizer through opt, as it already grinds it for m_max. The budget counter advances
        once per released signature only; each discarded draw is computed but never released, and is not kept."""
        self._next(self.q - self.c)
        for t in range(tries):
            sig = _sig(self.S.sign(msg, opt=struct.pack(">I", t) if t else b""))
            if gas_of(sig) <= limit:
                return self._release(msg, sig)
        raise RuntimeError(f"no signature within {limit} gas after {tries} draws")

    def sign_rotation(self, msg):
        """The reserved signature(s): only for the message that moves the account to a new key."""
        self._next(self.q)
        return self._release(msg, _sig(self.S.sign(msg)))


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import forsc_ref as FR
    import porsfp_ref as PR
    master = bytes(range(32))
    Pf = FR.Params(8, 2, 3, 5, 16, 240, True)
    Pf2 = FR.Params(8, 2, 3, 5, 16, 241, True)            # differs only in the target sum
    Pp = PR.Params(8, 2, 3, 6, 16, 8, 240)
    k1, k2 = derive_keys(master, "W+C_F+C", Pf), derive_keys(master, "W+C_F+C", Pf2)
    assert k1 != k2 and k1 == derive_keys(master, "W+C_F+C", Pf)
    assert derive_keys(master, "W+C_F+C", Pf, device=1) != k1
    assert derive_keys(master, "W+C_P+FP", Pp) != k1
    S = FR.Scheme(Pf, seed=k1)
    sig = _sig(S.sign(b"m"))
    assert sig == _sig(FR.Scheme(Pf, seed=k1).sign(b"m")), "signing must be deterministic"
    assert FR.verify(Pf, S.pk_seed, S.pk_root(), b"m", sig)[0]
    with tempfile.TemporaryDirectory() as td:
        st = os.path.join(td, "key.json")
        W = StatefulSigner(S, param_id("W+C_F+C", Pf), q=3, state_path=st)
        W.sign(b"a"); W.sign(b"b")
        try:
            W.sign(b"c"); raise AssertionError("budget not enforced")
        except BudgetExhausted:
            pass
        W._lock.close()                                      # the first signer exits
        W2 = StatefulSigner(S, param_id("W+C_F+C", Pf), q=3, state_path=st)   # restart keeps the count
        assert W2.count == 2
        assert FR.verify(Pf, S.pk_seed, S.pk_root(), b"rotate", W2.sign_rotation(b"rotate"))[0]
        try:
            W2.sign_rotation(b"x"); raise AssertionError("rotation budget not enforced")
        except BudgetExhausted:
            pass
        W2._lock.close()
        try:
            StatefulSigner(S, param_id("W+C_F+C", Pf2), q=3, state_path=st); raise AssertionError("state reuse")
        except ValueError:
            pass
    with tempfile.TemporaryDirectory() as td:            # gas-limit rule with a stand-in gas oracle
        st = os.path.join(td, "k2.json")
        W3 = StatefulSigner(S, param_id("W+C_F+C", Pf), q=8, state_path=st, chain_id=1)
        seen = []
        sig = W3.sign_within(b"g", lambda s_: (seen.append(s_), 2 if len(seen) < 3 else 1)[1], limit=1)
        assert len(seen) == 3 and FR.verify(Pf, S.pk_seed, S.pk_root(), b"g", sig)[0] and W3.count == 1
        try:
            StatefulSigner(S, param_id("W+C_F+C", Pf), q=8, state_path=st, chain_id=1); raise AssertionError("lock")
        except RuntimeError:
            pass
        W3._lock.close()
        try:
            StatefulSigner(S, param_id("W+C_F+C", Pf), q=8, state_path=st, chain_id=10); raise AssertionError("chain")
        except ValueError:
            pass
    with tempfile.TemporaryDirectory() as td:            # H5: a counter search that skips a valid counter
        chk = release_check(FR.verify, Pf, S.pk_seed, S.pk_root())
        W4 = StatefulSigner(S, param_id("W+C_F+C", Pf), q=8, state_path=os.path.join(td, "k4.json"), check=chk)
        assert FR.verify(Pf, S.pk_seed, S.pk_root(), b"f", W4.sign(b"f"))[0]
        good = PR.Scheme.wots_sign

        def skipping(self, m, layer, tree, kp):            # fault: returns the second counter with digit sum S
            P_ = self.P
            hits = [c for c in range(1 << 16)
                    if sum(self.digits(self.thc(PR.adrs(layer, tree, 7, kp), m + c.to_bytes(4, "big")))) == P_.swn][:2]
            dg = self.digits(self.thc(PR.adrs(layer, tree, 7, kp), m + hits[1].to_bytes(4, "big")))
            vals = [self.chain(self.prf(PR.adrs(layer, tree, 5, kp, i, 0)), layer, tree, kp, i, 0, dg[i])
                    for i in range(P_.l)]
            return hits[1].to_bytes(4, "big") + b"".join(vals), hits[1]
        PR.Scheme.wots_sign = skipping
        try:
            bad = _sig(S.sign(b"f2"))
            assert FR.verify(Pf, S.pk_seed, S.pk_root(), b"f2", bad)[0]      # valid, so verification alone passes
            try:
                W4.sign(b"f2"); raise AssertionError("fault not caught")
            except FaultDetected:
                pass
        finally:
            PR.Scheme.wots_sign = good
    Sp = PR.Scheme(Pp, seed=derive_keys(master, "W+C_P+FP", Pp))
    assert PR.verify(Pp, Sp.pk_seed, Sp.pk_root(), b"m", _sig(Sp.sign(b"m")))[0]
    print("keymgmt self-test passed")
