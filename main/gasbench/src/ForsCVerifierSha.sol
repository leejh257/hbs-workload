// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// @title Gas-optimized W+C / W+C_F+C verifier (WOTS+C hypertree, FORS or FORS+C few-time layer), n = 16,
///        SHA-256 precompile
/// @notice Verifies signatures of tools/forsc_ref.py. Same hash-buffer layout, tweakable hashes, H_msg stream
///         and hypertree code as PorsFpVerifierSha: PK.seed | zero pad | ADRSc (22 B) at 0x440 | message at 0x456.
///         Memory: 0x900 WOTS chain ends and FORS roots, 0xe00 H_msg input, 0xe60 H_msg stream.
///         FC = 1 (FORS+C): the last of the K chunks must be zero and only K - 1 trees are signed.
contract ForsCVerifierSha {
    uint256 public immutable H;
    uint256 public immutable D;
    uint256 public immutable HP;
    uint256 public immutable A;
    uint256 public immutable K;
    uint256 public immutable FC;
    uint256 public immutable LGW;
    uint256 public immutable L;
    uint256 public immutable SWN;
    uint256 public immutable SIGLEN;

    constructor(uint256 h, uint256 d, uint256 a, uint256 k, uint256 lgw, uint256 swn, uint256 fc) {
        require(h % d == 0 && lgw >= 2 && lgw <= 8 && k <= 40 && h <= 64 && a <= 24 && fc <= 1, "params");
        // parameters that would void security or overflow an address field: at least one signed few-time tree,
        // a >= 1, a layer height that fits the 4-byte ADRS words, a reachable target sum
        require(k > fc && a >= 1 && h / d >= 1 && h / d <= 32 && d <= 255, "insecure");
        uint256 l = (128 + lgw - 1) / lgw;
        require(swn <= l * ((1 << lgw) - 1), "swn");
        H = h; D = d; HP = h / d; A = a; K = k; FC = fc; LGW = lgw; L = l; SWN = swn;
        SIGLEN = 16 + 16 * (k - fc) * (1 + a) + d * (4 + 16 * l + 16 * (h / d));
    }

    function verify(bytes calldata msg, bytes calldata sig, bytes32 pkSeed, bytes32 pkRoot) external view returns (bool ok) {
        if (sig.length != SIGLEN) return false;
        uint256 p_h = H;
        uint256 p_hp = HP;
        uint256 p_d = D;
        uint256 p_a = A;
        uint256 p_k = K;
        uint256 p_fc = FC;
        uint256 p_lgw = LGW;
        uint256 p_l = L;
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
            // all stream blocks for 64 + k*a bits (contiguous at 0xe60)
            let nblk := shr(8, add(add(64, mul(p_k, p_a)), 255))
            for { let c := 0 } lt(c, nblk) { c := add(c, 1) } {
                mstore(0xe40, shl(224, c))
                if iszero(staticcall(gas(), 0x02, 0xe00, 68, add(0xe60, shl(5, c)), 0x20)) { revert(0, 0) }
            }
            let idx := and(shr(192, mload(0xe60)), sub(shl(p_h, 1), 1))
            let tree := shr(p_hp, idx)
            let leaf := and(idx, sub(shl(p_hp, 1), 1))
            let kk := sub(p_k, p_fc)
            // FORS+C: the last chunk must be zero
            if p_fc { if bits(add(64, mul(kk, p_a)), p_a) { revert(0, 0) } }

            // FORS trees
            let fbase := or(or(shl(104, tree), shl(96, 3)), shl(64, leaf))
            let off := add(sig.offset, 16)
            for { let i := 0 } lt(i, kk) { i := add(i, 1) } {
                let gi := add(shl(p_a, i), bits(add(64, mul(i, p_a)), p_a))
                mstore(0x440, shl(80, or(fbase, gi)))
                mstore(0x456, calldataload(off))
                let nd := th(16)
                off := add(off, 16)
                nd := auth(off, nd, fbase, gi, p_a)
                off := add(off, shl(4, p_a))
                mstore(add(0x900, shl(4, i)), nd)
            }
            mstore(0x440, shl(80, or(or(shl(104, tree), shl(96, 4)), shl(64, leaf))))
            mcopy(0x456, 0x900, shl(4, kk))
            let node := th(shl(4, kk))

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
