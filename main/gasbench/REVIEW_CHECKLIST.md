# Manual review checklist for the Solidity/Yul verifiers

This checklist is for a human reviewer of `src/*.sol`. The tests (NIST ACVP vectors, the independent Python
verifier, tampered and rule-violating signatures, mutation testing, and the differential fuzzing of
`tools/fuzz_gen.py` and `tools/fuzz_evm.cjs`) show what the code does on the inputs they cover. Review checks what
they cannot: that every input is handled, and that the code matches the specification.

For each item, record **OK**, **issue** (with a note) or **n/a** for each verifier, plus the reviewer, the date and
the commit. Start with `ForsCVerifierSha.sol` (145 lines): the other WOTS+C verifiers share its hash buffer,
H_msg stream and hypertree code.

| # | Item | Fors | Pfp | PfpOpt | Mixed | SlhDsa |
|---|------|------|-----|--------|-------|--------|
| 1 | Length check | | | | | |
| 2 | Calldata reads in bounds | | | | | |
| 3 | Precompile calls | | | | | |
| 4 | ADRS encoding | | | | | |
| 5 | H_msg stream and index extraction | | | | | |
| 6 | Merkle child order | | | | | |
| 7 | WOTS+C / WOTS+ chains | | | | | |
| 8 | Few-time layer rules | | | | | |
| 9 | Memory layout | | | | | |
| 10 | Every path to `true` | | | | | |
| 11 | Constructor parameters | | | | | |
| 12 | Loops and gas | | | | | |

## Items

1. **Length check.** `verify` returns `false` unless `sig.length == SIGLEN`. Check that the `SIGLEN` formula in the
   constructor equals the signature layout of the reference signer and of the paper (Online Resource 1, Sect. S2),
   for every family, including FORS+C (only k-1 trees) and PORS+FP (k leaves plus `MMAX` Octopus slots).
2. **Calldata reads.** Every `calldataload` and `calldatacopy` uses an offset below `sig.offset + SIGLEN`, or
   inside `msg`. `calldataload` past the end of calldata returns zeros instead of failing, so an out-of-range read
   is silent; with the exact length check, it can only come from a wrong offset formula.
3. **Precompile calls.** Every `staticcall` to `0x02` checks success and reverts on failure, passes the intended
   input length (86 + message bytes for a tweakable hash), writes 32 bytes, and the result is truncated to the
   high 16 bytes by the mask where FIPS 205 truncates (and not for the untruncated WOTS+C digest).
4. **ADRS encoding.** The 22-byte compressed address (layer 1 byte, tree 8 bytes, type 1 byte, three 4-byte words)
   matches FIPS 205 Sect. 11.2 byte for byte, for each address type (WOTS hash 0, WOTS PK 1, tree 2, FORS tree 3,
   FORS roots 4, PRF 5/6, WOTS+C digest 7).
5. **H_msg stream and indices.** The inner hash covers R, PK.seed, PK.root and the message; the stream blocks are
   counted from 0; `bits(pos, nb)` reads big-endian bits for every `nb` used (up to 64); the hypertree index is
   taken modulo 2^h and split into tree and leaf correctly at every layer.
6. **Merkle child order.** At every tree level the node is the left child when its index is even, in FORS, PORS+FP
   and the hypertree.
7. **Chains.** WOTS+C: digits come from the untruncated digest, their sum must equal `SWN` before any chain is
   computed, and chain i runs from its digit to w-1. WOTS+ layers (Mixed): the checksum is
   `sum(w-1-x_i)`, shifted and split into `l2` digits as in FIPS 205.
8. **Few-time rules.** FORS+C: the last chunk must be zero, checked before the trees. PORS+FP: samples `>= t` are
   skipped, repeats are skipped, the sorted array never exceeds k entries, every Octopus slot read is below `MMAX`,
   and every unused slot must be zero.
9. **Memory layout.** The fixed regions (hash buffer at 0x400, chain ends at 0x900, H_msg at 0xe00, the PORS+FP
   arrays at 0x2000) do not overlap for the largest allowed parameters, including a long message copied at 0xe30.
   The assembly does not update Solidity's free-memory pointer: check that no Solidity code after the assembly
   allocates memory that those regions overlap (only the `bool` return value is encoded).
10. **Paths to `true`.** The only path that returns `true` compares the computed hypertree root with `pkRoot`
    (first 16 bytes). Every other failure returns `false` or reverts.
11. **Constructor.** The `require` checks rule out parameters that would break the code (for example `lgw` outside
    2..8, `h % d != 0`, `t > 2^20`). Note any parameter that is not checked, such as `MMAX` or `SWN`, and whether a
    wrong value only makes every signature fail or could make a forged one pass.
12. **Loops and gas.** Every loop bound is an immutable, except the PORS+FP sampling loop, which ends when k
    distinct indices below t are found (paper, Sect. 4.2, "Bounded work"). Check that no other loop depends on
    attacker-controlled data.

## Recording the result

If the review finds nothing, the manuscript can say in Sect. 4.3: "One of us reviewed the verifiers against FIPS 205
and the format description, using a checklist that is part of the artifact (`gasbench/REVIEW_CHECKLIST.md`)."
Any issue found should be fixed and the tests, fuzzing and gas measurements rerun before that sentence is added.
