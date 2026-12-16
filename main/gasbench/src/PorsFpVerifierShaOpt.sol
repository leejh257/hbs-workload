// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// @title W+C_P+FP verifier with a leaner few-time layer (same interface and checks as PorsFpVerifierSha)
/// @notice Changes against PorsFpVerifierSha: each PORS+FP index and its node value share one memory word
///         (value in the top 16 bytes, index in the low bits), so the sorted insertion, the leaf hashing and the
///         level-by-level Octopus pass move one word per index instead of two; addresses are prebuilt per level.
/// @notice Verifies signatures of tools/porsfp_ref.py. Same hash-buffer layout and tweakable hashes as
///         SlhDsaVerifierSha: PK.seed | zero pad | ADRSc (22 B) at 0x440 | message at 0x456.
///         Memory: 0x900 WOTS chain ends, 0xe00 H_msg input, 0xe60 H_msg stream, 0x2000 index words.
contract PorsFpVerifierShaOpt {
    uint256 public immutable H;
    uint256 public immutable D;
    uint256 public immutable HP;
    uint256 public immutable K;
    uint256 public immutable T;
    uint256 public immutable B;
    uint256 public immutable LGW;
    uint256 public immutable L;
    uint256 public immutable MMAX;
    uint256 public immutable SWN;
    uint256 public immutable SIGLEN;

    constructor(uint256 h, uint256 d, uint256 a, uint256 k, uint256 lgw, uint256 mmax, uint256 swn) {
        require(h % d == 0 && lgw >= 2 && lgw <= 8 && k <= 32 && h <= 64, "params");
        // at least one revealed index, a >= 1 and a <= 20 before the shift (so t cannot wrap), t >= 2k,
        // an ADRS-sized layer height and a reachable target sum
        require(k >= 1 && a >= 1 && a <= 20 && h / d >= 1 && h / d <= 32 && d <= 255, "insecure");
        uint256 t = k << a;
        require(t <= (1 << 20) && t >= 2 * k, "t");
        require(swn <= ((128 + lgw - 1) / lgw) * ((1 << lgw) - 1), "swn");
        uint256 b;
        while ((1 << b) < t) b++;
        uint256 l = (128 + lgw - 1) / lgw;
        H = h; D = d; HP = h / d; K = k; T = t; B = b; LGW = lgw; L = l; MMAX = mmax; SWN = swn;
        SIGLEN = 16 + 16 * (k + mmax) + d * (4 + 16 * l + 16 * (h / d));
    }

    function verify(bytes calldata msg, bytes calldata sig, bytes32 pkSeed, bytes32 pkRoot) external view returns (bool ok) {
        if (sig.length != SIGLEN) return false;
        uint256 p_h = H;
        uint256 p_hp = HP;
        uint256 p_d = D;
        uint256 p_k = K;
        uint256 p_t = T;
        uint256 p_b = B;
        uint256 p_lgw = LGW;
        uint256 p_l = L;
        uint256 p_mmax = MMAX;
        uint256 p_swn = SWN;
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

            // sample k distinct indices < t, kept sorted (insertion) at 0x2000; one word per index
            let cnt := 0
            let pos := 64
            let tEnd := 0x2000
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
                    // walk down from the end; shift larger entries up by one word; reject duplicates
                    let q := tEnd
                    let dup := 0
                    for {} gt(q, 0x2000) {} {
                        let u := mload(sub(q, 32))
                        if iszero(gt(u, v)) { dup := eq(u, v) break }
                        mstore(q, u)
                        q := sub(q, 32)
                    }
                    switch dup
                    case 0 {
                        mstore(q, v)
                        tEnd := add(tEnd, 32)
                        cnt := add(cnt, 1)
                    }
                    default {
                        // undo the shift
                        for {} lt(q, tEnd) { q := add(q, 32) } { mstore(q, mload(add(q, 32))) }
                    }
                }
            }

            // PORS leaves: word = leaf value (top 16 bytes) | index
            let pbase := or(or(shl(104, tree), shl(96, 3)), shl(64, leaf))
            let off := add(sig.offset, 16)
            let adr0 := shl(80, pbase)
            for { let w := 0x2000 } lt(w, tEnd) { w := add(w, 32) } {
                let x := mload(w)
                mstore(0x440, or(adr0, shl(80, x)))
                mstore(0x456, calldataload(off))
                if iszero(staticcall(gas(), 0x02, 0x400, 102, 0x00, 0x20)) { revert(0, 0) }
                mstore(w, or(and(mload(0x00), TOP), x))
                off := add(off, 16)
            }
            // Octopus: level by level, compacting in place
            let aoff := off
            let aend := add(off, shl(4, p_mmax))
            let nj := p_t
            let LOW := sub(shl(128, 1), 1)
            for { let lv := 0 } lt(lv, p_b) { lv := add(lv, 1) } {
                let hb := shl(80, or(pbase, shl(32, add(lv, 1))))
                let o := 0x2000
                let i := 0x2000
                for {} lt(i, tEnd) {} {
                    let w := mload(i)
                    let x := and(w, LOW)
                    let par := shr(1, x)
                    let nw := 0
                    switch and(x, 1)
                    case 0 {
                        let ni := add(i, 32)
                        let w2 := mload(ni)
                        switch and(lt(ni, tEnd), eq(and(w2, LOW), add(x, 1)))
                        case 1 {
                            mstore(0x440, or(hb, shl(80, par)))
                            mstore(0x456, w) mstore(0x466, w2)
                            if iszero(staticcall(gas(), 0x02, 0x400, 118, 0x00, 0x20)) { revert(0, 0) }
                            nw := or(and(mload(0x00), TOP), par)
                            i := add(i, 64)
                        }
                        default {
                            switch lt(add(x, 1), nj)
                            case 1 {
                                if iszero(lt(aoff, aend)) { revert(0, 0) }
                                mstore(0x440, or(hb, shl(80, par)))
                                mstore(0x456, w) mstore(0x466, calldataload(aoff))
                                aoff := add(aoff, 16)
                                if iszero(staticcall(gas(), 0x02, 0x400, 118, 0x00, 0x20)) { revert(0, 0) }
                                nw := or(and(mload(0x00), TOP), par)
                            }
                            default { nw := or(and(w, TOP), par) }
                            i := ni
                        }
                    }
                    default {
                        if iszero(lt(aoff, aend)) { revert(0, 0) }
                        mstore(0x440, or(hb, shl(80, par)))
                        mstore(0x456, calldataload(aoff)) mstore(0x466, w)
                        aoff := add(aoff, 16)
                        if iszero(staticcall(gas(), 0x02, 0x400, 118, 0x00, 0x20)) { revert(0, 0) }
                        nw := or(and(mload(0x00), TOP), par)
                        i := add(i, 32)
                    }
                    mstore(o, nw)
                    o := add(o, 32)
                }
                tEnd := o
                nj := shr(1, add(nj, 1))
            }
            let node := and(mload(0x2000), TOP)
            // unused authentication slots must be zero
            for {} lt(aoff, aend) { aoff := add(aoff, 16) } {
                if and(calldataload(aoff), TOP) { revert(0, 0) }
            }
            off := aend

            // WOTS+C hypertree
            let wm1 := sub(shl(p_lgw, 1), 1)
            // masks for the digit sum: at step j, keep the low lgw*2^j bits of every field of width lgw*2^(j+1);
            // six steps sum up to 64 digits, and l <= 64 because lgw >= 2
            for { let j := 0 } lt(j, 6) { j := add(j, 1) } {
                let wd := shl(j, p_lgw)
                let pat := sub(shl(wd, 1), 1)
                for { let s := shl(1, wd) } lt(s, 256) { s := shl(1, s) } { pat := or(pat, shl(s, pat)) }
                mstore(add(0x100, shl(5, j)), pat)
            }
            for { let layer := 0 } lt(layer, p_d) { layer := add(layer, 1) } {
                let hi := or(or(shl(168, layer), shl(104, tree)), shl(64, leaf))
                // digest = SHA-256(seed | pad | ADRS(type 7) | node | ctr), untruncated
                mstore(0x440, shl(80, or(hi, shl(96, 7))))
                mstore(0x456, node)
                mstore(0x466, and(calldataload(off), shl(224, 0xffffffff)))
                if iszero(staticcall(gas(), 0x02, 0x400, 106, 0x00, 0x20)) { revert(0, 0) }
                let dig := mload(0x00)
                off := add(off, 4)
                // target-sum check before any chain work (a rejected signature costs no chain hashes):
                // SWAR sum of the l digits with the masks at 0x100..0x1a0
                {
                    let x := shr(sub(256, mul(p_l, p_lgw)), dig)
                    let mk := mload(0x100)
                    x := add(and(x, mk), and(shr(p_lgw, x), mk))
                    mk := mload(0x120)
                    x := add(and(x, mk), and(shr(shl(1, p_lgw), x), mk))
                    mk := mload(0x140)
                    x := add(and(x, mk), and(shr(shl(2, p_lgw), x), mk))
                    mk := mload(0x160)
                    x := add(and(x, mk), and(shr(shl(3, p_lgw), x), mk))
                    mk := mload(0x180)
                    x := add(and(x, mk), and(shr(shl(4, p_lgw), x), mk))
                    mk := mload(0x1a0)
                    x := add(and(x, mk), and(shr(shl(5, p_lgw), x), mk))
                    if iszero(eq(x, p_swn)) { revert(0, 0) }
                }
                for { let i := 0 } lt(i, p_l) { i := add(i, 1) } {
                    let dg := and(shr(sub(256, mul(add(i, 1), p_lgw)), dig), wm1)
                    mstore(add(0x900, shl(4, i)), chain(and(calldataload(add(off, shl(4, i))), TOP), or(hi, shl(32, i)), dg, wm1))
                }
                off := add(off, shl(4, p_l))
                mstore(0x440, shl(80, or(hi, shl(96, 1))))
                mcopy(0x456, 0x900, shl(4, p_l))
                node := th(shl(4, p_l))
                node := auth(off, node, or(or(shl(168, layer), shl(104, tree)), shl(96, 2)), leaf, p_hp)
                off := add(off, shl(4, p_hp))
                leaf := and(tree, sub(shl(p_hp, 1), 1))
                tree := shr(p_hp, tree)
            }
            ok := eq(node, root)
        }
    }
}
