// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// LMS and HSS verification (RFC 8554, NIST SP 800-208) with SHA-256 (n = 32) or SHA-256/192 (n = 24), written for
/// the stateful comparison of the paper (Sect. 8; Online Resource 1). One deployment fixes n, the Winternitz width
/// 2^lgw, the tree height h and the number of HSS levels L (every level the same LMS and LM-OTS type). The public key
/// is the top level's I and root T[1]; for L > 1 the signature is u32(L-1) || (LMS sig || next public key)^(L-1) ||
/// LMS sig, as in RFC 8554, Sect. 6.
contract LmsVerifierSha {
    uint256 public immutable N;
    uint256 public immutable LGW;
    uint256 public immutable P;
    uint256 public immutable LS;
    uint256 public immutable H;
    uint256 public immutable L;
    uint256 public immutable OTST;
    uint256 public immutable LMST;
    uint256 public immutable LMSLEN;   // bytes of one LMS signature

    constructor(uint256 n, uint256 lgw, uint256 h, uint256 levels, uint256 otsType, uint256 lmsType) {
        require((n == 24 || n == 32) && (lgw == 1 || lgw == 2 || lgw == 4 || lgw == 8), "params");
        require(h >= 5 && h <= 25 && h % 5 == 0 && levels >= 1 && levels <= 8, "params");
        uint256 u = (8 * n) / lgw;
        uint256 maxsum = ((1 << lgw) - 1) * u;
        uint256 bits = 0;
        while ((1 << bits) <= maxsum) bits++;
        uint256 v = (bits + lgw - 1) / lgw;
        N = n; LGW = lgw; P = u + v; LS = 16 - v * lgw; H = h; L = levels; OTST = otsType; LMST = lmsType;
        LMSLEN = 12 + n + (u + v) * n + h * n;
    }

    function verify(bytes calldata message, bytes calldata sig, bytes16 I, bytes32 root) external view returns (bool ok) {
        uint256 n = N; uint256 len = LMSLEN; uint256 levels = L;
        uint256 off;
        uint256 moff;
        assembly { off := sig.offset moff := message.offset }
        uint256 expected = levels == 1 ? len : 4 + levels * len + (levels - 1) * (24 + n);
        if (sig.length != expected) return false;
        if (levels > 1) {
            uint256 nspk;
            assembly { nspk := shr(224, calldataload(off)) }
            if (nspk != levels - 1) return false;
            off += 4;
        }
        bytes32 curI = I; bytes32 curRoot = root;
        for (uint256 lv = 0; lv < levels; lv++) {
            uint256 m; uint256 mlen;
            if (lv + 1 < levels) {
                m = off + len; mlen = 24 + n;              // the next level's public key
            } else {
                m = moff; mlen = message.length;
            }
            if (!_lms(off, m, mlen, curI, curRoot)) return false;
            if (lv + 1 < levels) {
                uint256 lt_; uint256 ot_;
                assembly {
                    lt_ := shr(224, calldataload(m))
                    ot_ := shr(224, calldataload(add(m, 4)))
                    curI := and(calldataload(add(m, 8)), not(sub(shl(128, 1), 1)))
                    curRoot := calldataload(add(m, 24))
                }
                if (lt_ != LMST || ot_ != OTST) return false;
                off = m + mlen;
            }
        }
        return true;
    }

    function _lms(uint256 s, uint256 m, uint256 mlen, bytes32 I, bytes32 root) internal view returns (bool r) {
        uint256 n = N; uint256 lgw = LGW; uint256 p = P; uint256 ls = LS; uint256 h = H;
        uint256 otst = OTST; uint256 lmst = LMST;
        assembly {
            function sha(inp, ilen, outp) {
                if iszero(staticcall(gas(), 0x02, inp, ilen, outp, 0x20)) { revert(0, 0) }
            }
            function lms(s_, m_, mlen_, I_, root_, n_, lgw_, p_, ls_, h_, otst_, lmst_) -> ok {
                let q := shr(224, calldataload(s_))
                if iszero(eq(shr(224, calldataload(add(s_, 4))), otst_)) { leave }
                let ypos := add(s_, add(8, n_))                     // y[0]; C at s_ + 8
                let typepos := add(ypos, mul(p_, n_))
                if iszero(eq(shr(224, calldataload(typepos)), lmst_)) { leave }
                if iszero(lt(q, shl(h_, 1))) { leave }
                let Ish := shr(80, I_)                                // I placed at bytes 10..25 of a word
                // Q = H(I || u32(q) || D_MESG || C || message), at 0x200, with its checksum after it
                let qb := 0x3000
                mstore(sub(qb, 10), or(Ish, or(shl(16, q), 0x8181)))
                calldatacopy(add(qb, 22), add(s_, 8), n_)
                calldatacopy(add(add(qb, 22), n_), m_, mlen_)
                sha(qb, add(add(22, n_), mlen_), 0x200)
                let mask := sub(shl(lgw_, 1), 1)
                let u := div(mul(8, n_), lgw_)
                let sum := 0
                for { let i := 0 } lt(i, u) { i := add(i, 1) } {
                    let bp := mul(i, lgw_)
                    let b := byte(0, mload(add(0x200, shr(3, bp))))
                    sum := add(sum, sub(mask, and(shr(sub(8, add(and(bp, 7), lgw_)), b), mask)))
                }
                mstore(add(0x200, n_), shl(240, shl(ls_, sum)))
                // chains: buffer at 0xa0 = I || u32(q) || u16(i) || u8(j) || tmp
                let cb := 0xa0
                mstore(sub(cb, 10), or(Ish, shl(16, q)))
                let kb := 0x1000                                      // I || u32(q) || D_PBLC || z[0..p-1]
                mstore(sub(kb, 10), or(Ish, or(shl(16, q), 0x8080)))
                for { let i := 0 } lt(i, p_) { i := add(i, 1) } {
                    let bp := mul(i, lgw_)
                    let a := and(shr(sub(8, add(and(bp, 7), lgw_)), byte(0, mload(add(0x200, shr(3, bp))))), mask)
                    calldatacopy(add(cb, 23), add(ypos, mul(i, n_)), n_)
                    mstore8(add(cb, 20), shr(8, i))
                    mstore8(add(cb, 21), and(i, 0xff))
                    for { let j := a } lt(j, mask) { j := add(j, 1) } {
                        mstore8(add(cb, 22), j)
                        sha(cb, add(23, n_), add(cb, 23))
                    }
                    mstore(add(add(kb, 22), mul(i, n_)), mload(add(cb, 23)))
                }
                // leaf and path: buffer at 0x400 = I || u32(r) || D || left || right
                let nb := 0x400
                let node := add(shl(h_, 1), q)
                mstore(sub(nb, 10), or(Ish, or(shl(16, node), 0x8282)))
                sha(kb, add(22, mul(p_, n_)), add(nb, 22))            // Kc
                let dst := add(nb, add(22, mul(and(node, 1), n_)))
                sha(nb, add(22, n_), dst)                              // leaf
                let pp := add(typepos, 4)
                for { let i := 0 } lt(i, h_) { i := add(i, 1) } {
                    calldatacopy(add(nb, add(22, mul(iszero(and(node, 1)), n_))), add(pp, mul(i, n_)), n_)
                    node := shr(1, node)
                    mstore(sub(nb, 10), or(Ish, or(shl(16, node), 0x8383)))
                    dst := add(nb, add(22, mul(and(node, 1), n_)))
                    sha(nb, add(22, mul(2, n_)), dst)
                }
                let sh := sub(256, mul(8, n_))
                ok := eq(shr(sh, mload(dst)), shr(sh, root_))
            }
            r := lms(s, m, mlen, I, root, n, lgw, p, ls, h, otst, lmst)
        }
    }
}
