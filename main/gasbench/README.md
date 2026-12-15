# gasbench: EVM verifiers, signers, test vectors and gas measurements

See the repository README for how each result of the paper is produced. This folder holds:

| Path | Content |
|---|---|
| `src/SlhDsaVerifierSha.sol` | SLH-DSA construction (FIPS 205, SHA2, n = 16), SHA-256 precompile; `src/SlhDsaVerifierKeccak.sol` is a KECCAK256 build used only for the estimate of Sect. 8 |
| `src/ForsCVerifierSha.sol`, `src/PorsFpVerifierSha.sol`, `src/MixedVerifierSha.sol` | WOTS+C with FORS or FORS+C; WOTS+C with PORS+FP (Octopus); per-layer hypertrees |
| `src/test/` | ERC-4337 account (`HbsAccount.sol`) and ERC-20 token for the handleOps measurement |
| `tools/gen_vectors*.py`, `tools/*_ref.py` | key generation and signing (SLH-DSA via the `slhdsa` package; WOTS+C families via our reference signers) |
| `tools/gas_*_evm.cjs` | execution gas in the EthereumJS EVM (call from an EOA after a warm-up call) |
| `tools/tamper_*_evm.cjs` | negative tests: one-field and one-rule violations |
| `tools/indep_verify.py` | second verifier written from the format description |
| `tools/acvp_prepare.py`, `tools/acvp_spx_evm.cjs` | NIST ACVP SLH-DSA sigVer cases through the EVM verifier |
| `tools/mutate.py` | mutation testing of the compiled verifiers |
| `tools/handleops.py`, `tools/handleops_evm.cjs` | complete ERC-4337 transactions |
| `results/` | all measurements (`*_evm_gas.csv`, `onchain_*.csv` from a local anvil chain, `handleops.csv`, `indep_verify.csv`, `acvp_spx_evm.csv`, `mutation*.csv`) |

Older Foundry results (`results/eth_*`, `test/*.t.sol`) are kept for reference; they read 1,100 to 2,400 gas more than
the EthereumJS harness because of the test contract's call encoding and are not used in the paper, except the
KECCAK256 build's per-compression cost.
