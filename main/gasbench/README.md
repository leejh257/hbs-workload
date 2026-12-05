# gasbench: measured EVM verification gas for SLH-DSA parameter sets

This folder measures the gas of on-chain SLH-DSA verification (FIPS 205, SHA2 instantiation,
n = 16 bytes) for the parameter sets recommended in the paper and for the SLH-DSA-128s and
-128f baselines. The measured constants replace the earlier per-hash estimates in
`explore/explore.py`, `analysis/cost_model.py` and `analysis/sensitivity.py`.

## Contents

| Path | What it is |
|---|---|
| `src/SlhDsaVerifier.sol` | Readable reference verifier (Solidity), configurable (h, d, a, k, lg w); optional Keccak variant |
| `src/SlhDsaVerifierSha.sol` | Gas-optimized verifier (Yul, fixed memory), SHA-256 precompile, standard-conforming |
| `src/SlhDsaVerifierKeccak.sol` | Same with KECCAK256 instead of SHA-256 (non-standard, for gas comparison only) |
| `tools/gen_vectors.py` | Key generation and signing with the `slhdsa` reference package (FIPS 205 internal functions) for custom parameters; an independent Python verifier cross-checks every signature and counts tweakable-hash calls |
| `tools/gen_opt.py` | Generates the two optimized verifiers from one template |
| `tools/onchain.py` | Deploys the optimized verifiers on a local Prague chain (anvil) and sends real verification transactions; records receipt `gasUsed` |
| `test/Gas.t.sol` | Foundry test: correctness (valid signatures accepted, a modified signature rejected) and in-EVM gas of every verifier |
| `test/Micro.t.sol` | Micro-benchmark: gas of one tweakable-hash call (SHA-256 precompile and KECCAK256) |
| `vectors/*.json` | Public keys, messages and signatures (16 per set; 4 for 128s) |
| `results/onchain.csv`, `results/onchain_summary.csv` | Receipt gas of every verification transaction |
| `results/*_{sha256,keccak}_{ref,opt}.csv` | In-EVM gas from the Foundry test |

Parameter sets: `eth_ordinary` (18, 3, 9, 18, w=4), `eth_high` (20, 2, 12, 14, w=4),
`eth_extreme` (30, 3, 12, 11, w=4), `slh_dsa_128s` (63, 7, 12, 14, w=16), `slh_dsa_128f` (66, 22, 6, 33, w=16).

## Results (receipt gasUsed, mean over the signatures of each set)

| Set | Calldata (B) | gasUsed, SHA-256 | gasUsed, Keccak |
|---|---|---|---|
| eth_ordinary | 6,692 | 387,462 | 283,431 |
| eth_high | 5,668 | 319,503 | 241,926 |
| eth_extreme | 6,276 | 365,917 | 267,583 |
| SLH-DSA-128s | 8,100 | 1,000,240 | 578,158 |
| SLH-DSA-128f | 17,316 | 2,714,190 | 1,484,999 |

Execution gas (gasUsed minus the 21,000 base and the standard calldata cost, for transactions where
the EIP-7623 floor does not bind) is fitted by

    exec = G0 + g * c_v + c * chains

with c_v the verification compressions of the cost model and chains = d * len (WOTS chains):

| Hash | G0 | g (per compression) | c (per chain) | Max error |
|---|---|---|---|---|
| SHA-256 precompile | 37,906 | 363.2 | 70.1 | 1.2% |
| KECCAK256 | 38,081 | 165.7 | 116.7 | 1.7% |

The signatures are generated for the SHA-256 instantiation, so the Keccak verifier rejects them;
it runs the same computation and fails only at the final root comparison, so its gas equals that of a
valid verification. The Keccak rows serve only to compare hash costs.

A single F call costs 345 gas with the SHA-256 precompile (257 for the STATICCALL and the
precompile, 88 for loop and memory work) and 130 gas with KECCAK256 (`test/Micro.t.sol`).

## Reproduce

```sh
pip install slh-dsa                      # reference signer (pure Python, FIPS 205)
python tools/gen_vectors.py              # writes vectors/*.json (128s takes a few minutes)
python tools/gen_opt.py                  # writes src/SlhDsaVerifierSha.sol and src/SlhDsaVerifierKeccak.sol
forge test                               # correctness and in-EVM gas (solc 0.8.28, via-IR, Prague)
anvil --hardfork prague --gas-limit 60000000 &
forge build && python tools/onchain.py eth_ordinary eth_high eth_extreme slh_dsa_128s slh_dsa_128f
```

Measured with Foundry 1.5.1 and solc 0.8.28 (optimizer, 200 runs, via-IR).

## W+C_P+FP verifier (WOTS+C hypertree, PORS+FP few-time layer)

The search families WOTS+C, FORS+C and PORS+FP have no standard implementation, so their gas was first
extrapolated from the SLH-DSA fit above. The PORS+FP family, which is optimal on chains that charge mainly
for bytes, is now implemented and measured.

| Path | What it is |
|---|---|
| `tools/porsfp_ref.py` | Reference signer and independent verifier. FIPS 205 SHA2 tweakable hashes (n = 16); WOTS+C with a 4-byte counter and target digit sum S_wn, no checksum; PORS+FP with one left-aligned tree of t = k·2^a leaves (a node without a right sibling is promoted), k distinct indices sampled from the H_msg stream, an Octopus authentication set of at most mmax nodes (unused slots must be zero) and grinding of the randomizer. The module docstring gives the exact layout |
| `tools/gen_vectors_pfp.py` | Keys and 8 signatures per set; checks the size against the cost model, rejects tampered signatures, records the verifier's SHA-256 calls |
| `src/PorsFpVerifierSha.sol` | Gas-optimized verifier (Yul, fixed memory, SHA-256 precompile), same hash-buffer layout as `SlhDsaVerifierSha` |
| `test/PorsFp.t.sol` | Foundry test: all valid signatures accepted, a quick tamper check at five fixed byte positions and the message, in-EVM gas |
| `tools/tamper_pfp.py` | Field-by-field negative tests: for each of the 64 signatures, the randomizer, the first and last leaf secret, the first and last authentication node in use, an unused authentication slot set non-zero, the WOTS+C counter, a chain value and a hypertree authentication node of the first and last layer, the last byte, the message, and a signature one byte short or long; 1,000 cases, all rejected by the reference verifier; writes `vectors/tamper_pfp.json` (not committed; run this first) |
| `tools/tamper_pfp_evm.cjs` | The same 1,000 cases and the 64 valid signatures on the compiled verifier (solc 0.8.28, via-IR, optimizer 200 runs, Prague) in the EthereumJS EVM, without Foundry; all valid signatures verify and every tampered one is rejected (`results/tamper_pfp_evm.csv`). Setup: `npm i solc@0.8.28 @ethereumjs/evm @ethereumjs/common @ethereumjs/util ethers@6` |
| `tools/onchain_pfp.py` | Receipt gas on a local Prague chain, same method as `tools/onchain.py` |
| `tools/gas_pfp_evm.cjs` | Execution gas of verify() in the EthereumJS EVM (same compiled verifier), used for the two sets added later |
| `vectors/pfp_*.json`, `results/onchain_pfp.csv`, `results/pfp_*_sha256_opt.csv` | Signatures and measurements |

Sets: the PORS+FP sets on the fee-optimal frontier of `analysis/selection.py`, (h, d, a, k, w) =
(20, 4, 9, 16, 16), (27, 3, 10, 13, 16), (24, 3, 10, 14, 32), (28, 4, 12, 10, 64), (25, 5, 13, 10, 256),
(27, 3, 11, 13, 16), (32, 4, 11, 11, 32) and (24, 4, 13, 12, 128), measured as transactions on anvil
(`results/onchain_pfp.csv`); and (18, 2, 13, 16, 16) and (24, 3, 13, 11, 32), which entered the frontier
after the search was completed for larger k (`explore/check_larger_k.py`), measured as calls in the
EthereumJS EVM (`tools/gas_pfp_evm.cjs`, `results/pfp_evm_gas.csv`; identical execution gas to anvil for
the sets measured both ways). Signature sizes equal those of the cost model.

Measured execution gas is 0.98 to 1.20 times the extrapolation. Fit over the 80 signatures
(`analysis/pfp_gas.py`):

    exec = 3,821 + 351.6 * c_v + 341.6 * chains + 493.9 * mmax   (max error 1.4%, leave-one-set-out 1.7%)

The earlier fit without the mmax term underestimated (18, 2, 13, 16, 16), which has 173 Octopus slots,
by 9.8%. The selection uses the measured mean for measured sets and the fit for other PORS+FP sets.

Reproduce:

```sh
SPHINCS_PARAMS=../explore/third_party/SPHINCS-Parameters NSIG=8 python tools/gen_vectors_pfp.py \
  pfp_ord:20,4,9,16,16 pfp_h16:27,3,10,13,16 pfp_h32:24,3,10,14,32 pfp_h64:28,4,12,10,64 \
  pfp_h256:25,5,13,10,256 pfp_x16:27,3,11,13,16 pfp_x32:32,4,11,11,32 pfp_x128:24,4,13,12,128
forge test --match-contract PorsFpTest
anvil --hardfork prague --gas-limit 60000000 &
forge build && python tools/onchain_pfp.py pfp_ord pfp_h16 pfp_h32 pfp_h64 pfp_h256 pfp_x16 pfp_x32 pfp_x128
```

New keys and signatures are random, so a rerun reproduces the gas within its spread, not to the unit.
