// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// @title Gas-optimized PORS+FP verifier with a mixed hypertree (per layer WOTS+ with checksum or WOTS+C), n = 16,
///        SHA-256 precompile
/// @notice Verifies signatures of tools/mixed_ref.py. Layer configuration packed in LCFG, 32 bits per layer
///         (bottom layer in the low bits): lgw (4) | kind (1, 1 = WOTS+C) | l1 (7) | l2 (4) | swn (16). Same hash-buffer layout and tweakable hashes as
///         SlhDsaVerifierSha: PK.seed | zero pad | ADRSc (22 B) at 0x440 | message at 0x456.
///         Memory: 0x900 WOTS chain ends, 0xe00 H_msg input, 0xe60 H_msg stream, 0x2000 indices, 0x2400 node values.
contract MixedVerifierSha {
    uint256 public immutable H;
    uint256 public immutable D;
    uint256 public immutable HP;
    uint256 public immutable K;
    uint256 public immutable T;
    uint256 public immutable B;
    uint256 public immutable LCFG;
    uint256 public immutable MMAX;
    uint256 public immutable SWN;
    uint256 public immutable SIGLEN;

    /// @param kinds bit i = 1 if layer i uses WOTS+C; lgws, swns: per layer, bottom first
    constructor(uint256 h, uint256 d, uint256 a, uint256 k, uint256[] memory lgws, uint256 kinds,
                uint256[] memory swns, uint256 mmax) {
        require(h % d == 0 && d <= 8 && lgws.length == d && swns.length == d && k <= 32 && h <= 64, "params");
        require(k >= 1 && a >= 1 && a <= 20 && h / d >= 1 && h / d <= 32 && d <= 255, "insecure");
        uint256 t = k << a;
        require(t <= (1 << 20) && t >= 2 * k, "t");
        uint256 b;
        while ((1 << b) < t) b++;
        uint256 cfg;
        uint256 len = 16 + 16 * (k + mmax);
        for (uint256 i = 0; i < d; i++) {
            uint256 lg = lgws[i];
            require(lg >= 2 && lg <= 8 && 128 % lg == 0, "lgw");
            uint256 wc = (kinds >> i) & 1;
            uint256 l1 = 128 / lg;
            // a WOTS+C layer needs a reachable target sum below 2^16 (its 16-bit field); a WOTS+ layer none
            require(wc == 1 ? swns[i] <= l1 * ((1 << lg) - 1) && swns[i] < (1 << 16) : swns[i] == 0, "swn");
            uint256 l2;
            if (wc == 0) {
                uint256 x = l1 * ((1 << lg) - 1);
                uint256 lb;
                while ((2 << lb) <= x) lb++;          // floor(log2 x)
                l2 = lb / lg + 1;
            }
            cfg |= (lg | (wc << 4) | (l1 << 5) | (l2 << 12) | (swns[i] << 16)) << (32 * i);
            len += (wc == 1 ? 4 : 0) + 16 * (l1 + l2) + 16 * (h / d);
        }
        H = h; D = d; HP = h / d; K = k; T = t; B = b; LCFG = cfg; MMAX = mmax; SWN = 0;
        SIGLEN = len;
    }

    function verify(bytes calldata msg, bytes calldata sig, bytes32 pkSeed, bytes32 pkRoot) external view returns (bool ok) {
        if (sig.length != SIGLEN) return false;
        uint256 p_h = H;
        uint256 p_hp = HP;
        uint256 p_d = D;
        uint256 p_k = K;
        uint256 p_t = T;
        uint256 p_b = B;
        uint256 p_cfg = LCFG;
        uint256 p_mmax = MMAX;
        assembly {
            function th(mlen) -> out {
                if iszero(staticcall(gas(), 0x02, 0x400, add(86, mlen), 0x00, 0x20)) { revert(0, 0) }
                out := and(mload(0x00), not(0xffffffffffffffffffffffffffffffff))
            }
            function chain(x, base, j, end) -> r {
                for {} lt(j, end) { j := add(j, 1) } {
                    mstore(0x440, shl(80, or(base, j)))
                    mstore(0x456, x)
                    if iszero(staticcall(gas(), 0x02, 0x400, 102, 0x00, 0x20)) { revert(0, 0) }
                    x := and(mload(0x00), not(0xffffffffffffffffffffffffffffffff))
                }
                r := x
            }
            function auth(off, node, base, idx, height) -> out {
                let ti := idx
                for { let j := 0 } lt(j, height) { j := add(j, 1) } {
                    let bit := and(shr(j, idx), 1)
                    ti := shr(1, sub(ti, bit))
                    mstore(0x440, shl(80, or(or(base, shl(32, add(j, 1))), ti)))
                    switch bit
                    case 0 { mstore(0x456, node) mstore(0x466, calldataload(off)) }
                    default { mstore(0x456, calldataload(off)) mstore(0x466, node) }
                    off := add(off, 16)
                    node := th(32)
                }
                out := node
            }
            function bits(pos, nb) -> v {
                v := and(shr(sub(256, add(and(pos, 7), nb)), mload(add(0xe60, shr(3, pos)))), sub(shl(nb, 1), 1))
            }

            let TOP := not(0xffffffffffffffffffffffffffffffff)
            let seed := and(pkSeed, TOP)
            let root := and(pkRoot, TOP)
            mstore(0x400, 0) mstore(0x420, 0) mstore(0x440, 0)
            mstore(0x400, seed)
            let rnd := and(calldataload(sig.offset), TOP)

            // H_msg: inner = SHA-256(R | seed | root | M); stream block c = SHA-256(R | seed | inner | c)
            mstore(0xe00, rnd) mstore(0xe10, seed) mstore(0xe20, root)
            calldatacopy(0xe30, msg.offset, msg.length)
            if iszero(staticcall(gas(), 0x02, 0xe00, add(48, msg.length), 0x00, 0x20)) { revert(0, 0) }
            let inner := mload(0x00)
            mstore(0xe00, rnd) mstore(0xe10, seed) mstore(0xe20, inner)
            let have := 0
            // first block
            mstore(0xe40, 0)
            if iszero(staticcall(gas(), 0x02, 0xe00, 68, 0xe60, 0x20)) { revert(0, 0) }
            have := 1
            let idx := and(shr(192, mload(0xe60)), sub(shl(p_h, 1), 1))
            let tree := shr(p_hp, idx)
            let leaf := and(idx, sub(shl(p_hp, 1), 1))

            // sample k distinct indices < t, kept sorted (insertion) at 0x2000
            let cnt := 0
            let pos := 64
            for {} lt(cnt, p_k) {} {
                for {} gt(add(pos, p_b), shl(8, have)) {} {
                    mstore(0xe40, shl(224, have))
                    if iszero(staticcall(gas(), 0x02, 0xe00, 68, add(0xe60, shl(5, have)), 0x20)) { revert(0, 0) }
                    have := add(have, 1)
                    if gt(have, 100) { revert(0, 0) }   // hard cap on the H_msg stream (buffer below 0x2000)
                }
                let v := bits(pos, p_b)
                pos := add(pos, p_b)
                if lt(v, p_t) {
                    // find insertion point; reject duplicates
                    let j := cnt
                    let dup := 0
                    for {} gt(j, 0) {} {
                        let u := mload(add(0x2000, shl(5, sub(j, 1))))
                        if eq(u, v) { dup := 1 break }
                        if lt(u, v) { break }
                        j := sub(j, 1)
                    }
                    if iszero(dup) {
                        for { let q := cnt } gt(q, j) { q := sub(q, 1) } {
                            mstore(add(0x2000, shl(5, q)), mload(add(0x2000, shl(5, sub(q, 1)))))
                        }
                        mstore(add(0x2000, shl(5, j)), v)
                        cnt := add(cnt, 1)
                    }
                }
            }

            // PORS leaves
            let pbase := or(or(shl(104, tree), shl(96, 3)), shl(64, leaf))
            let off := add(sig.offset, 16)
            for { let i := 0 } lt(i, p_k) { i := add(i, 1) } {
                mstore(0x440, shl(80, or(pbase, mload(add(0x2000, shl(5, i))))))
                mstore(0x456, calldataload(off))
                mstore(add(0x2400, shl(5, i)), th(16))
                off := add(off, 16)
            }
            // Octopus: level by level, compacting in place
            let aoff := off
            let aend := add(off, shl(4, p_mmax))
            let nj := p_t
            for { let lv := 0 } lt(lv, p_b) { lv := add(lv, 1) } {
                let o := 0
                let hb := or(pbase, shl(32, add(lv, 1)))
                for { let i := 0 } lt(i, cnt) {} {
                    let x := mload(add(0x2000, shl(5, i)))
                    let v := mload(add(0x2400, shl(5, i)))
                    let par := shr(1, x)
                    switch and(x, 1)
                    case 0 {
                        let ni := add(i, 1)
                        switch and(lt(ni, cnt), eq(mload(add(0x2000, shl(5, ni))), add(x, 1)))
                        case 1 {
                            mstore(0x440, shl(80, or(hb, par)))
                            mstore(0x456, v) mstore(0x466, mload(add(0x2400, shl(5, ni))))
                            v := th(32)
                            i := add(i, 2)
                        }
                        default {
                            if lt(add(x, 1), nj) {
                                if iszero(lt(aoff, aend)) { revert(0, 0) }
                                mstore(0x440, shl(80, or(hb, par)))
                                mstore(0x456, v) mstore(0x466, calldataload(aoff))
                                aoff := add(aoff, 16)
                                v := th(32)
                            }
                            i := ni
                        }
                    }
                    default {
                        if iszero(lt(aoff, aend)) { revert(0, 0) }
                        mstore(0x440, shl(80, or(hb, par)))
                        mstore(0x456, calldataload(aoff)) mstore(0x466, v)
                        aoff := add(aoff, 16)
                        v := th(32)
                        i := add(i, 1)
                    }
                    mstore(add(0x2000, shl(5, o)), par)
                    mstore(add(0x2400, shl(5, o)), v)
                    o := add(o, 1)
                }
                cnt := o
                nj := shr(1, add(nj, 1))
            }
            let node := mload(0x2400)
            // unused authentication slots must be zero
            for {} lt(aoff, aend) { aoff := add(aoff, 16) } {
                if and(calldataload(aoff), TOP) { revert(0, 0) }
            }
            off := aend

            // mixed hypertree
            for { let layer := 0 } lt(layer, p_d) { layer := add(layer, 1) } {
                let lc := shr(mul(32, layer), p_cfg)
                let lgw := and(lc, 0xf)
                let wm1 := sub(shl(lgw, 1), 1)
                let l1 := and(shr(5, lc), 0x7f)
                let l2 := and(shr(12, lc), 0xf)
                let hi := or(or(shl(168, layer), shl(104, tree)), shl(64, leaf))
                let dig
                let nb
                switch and(shr(4, lc), 1)
                case 1 {
                    // WOTS+C: digest = SHA-256(seed | pad | ADRS(type 7) | node | ctr), untruncated
                    mstore(0x440, shl(80, or(hi, shl(96, 7))))
                    mstore(0x456, node)
                    mstore(0x466, and(calldataload(off), shl(224, 0xffffffff)))
                    if iszero(staticcall(gas(), 0x02, 0x400, 106, 0x00, 0x20)) { revert(0, 0) }
                    dig := mload(0x00)
                    off := add(off, 4)
                    let s := 0
                    for { let i := 0 } lt(i, l1) { i := add(i, 1) } {
                        s := add(s, and(shr(sub(256, mul(add(i, 1), lgw)), dig), wm1))
                    }
                    if iszero(eq(s, and(shr(16, lc), 0xffff))) { revert(0, 0) }
                    for { let i := 0 } lt(i, l1) { i := add(i, 1) } {
                        let dg := and(shr(sub(256, mul(add(i, 1), lgw)), dig), wm1)
                        mstore(add(0x900, shl(4, i)), chain(and(calldataload(add(off, shl(4, i))), TOP), or(hi, shl(32, i)), dg, wm1))
                    }
                    nb := l1
                }
                default {
                    // WOTS+ with checksum: message digits of the node, then base-w digits of sum(w-1-m_i)
                    let cs := 0
                    for { let i := 0 } lt(i, l1) { i := add(i, 1) } {
                        let dg := and(shr(sub(256, mul(add(i, 1), lgw)), node), wm1)
                        cs := add(cs, sub(wm1, dg))
                        mstore(add(0x900, shl(4, i)), chain(and(calldataload(add(off, shl(4, i))), TOP), or(hi, shl(32, i)), dg, wm1))
                    }
                    for { let j := 0 } lt(j, l2) { j := add(j, 1) } {
                        let dg := and(shr(mul(sub(sub(l2, j), 1), lgw), cs), wm1)
                        let i := add(l1, j)
                        mstore(add(0x900, shl(4, i)), chain(and(calldataload(add(off, shl(4, i))), TOP), or(hi, shl(32, i)), dg, wm1))
                    }
                    nb := add(l1, l2)
                }
                off := add(off, shl(4, nb))
                mstore(0x440, shl(80, or(hi, shl(96, 1))))
                mcopy(0x456, 0x900, shl(4, nb))
                node := th(shl(4, nb))
                node := auth(off, node, or(or(shl(168, layer), shl(104, tree)), shl(96, 2)), leaf, p_hp)
                off := add(off, shl(4, p_hp))
                leaf := and(tree, sub(shl(p_hp, 1), 1))
                tree := shr(p_hp, tree)
            }
            ok := eq(node, root)
        }
    }
}
