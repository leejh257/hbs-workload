# Static analysis of the verifiers

Compiler: solc 0.8.28 (static Linux build from the Solidity GitHub release, sha256 9a0fb7e0…6f25), `--via-ir
--optimize --evm-version prague`. Analyzer: Slither (`slither-analyzer`, all default detectors), run on
`ForsCVerifierSha`, `PorsFpVerifierSha`, `PorsFpVerifierShaOpt`, `MixedVerifierSha` and `SlhDsaVerifierSha`.
Raw output: `slither_<contract>.txt` and `.json` in this folder.

## Compiler warnings

Only two kinds: the parameter name `msg` shadows a builtin (every verifier), and an unused parameter of an internal
function in `SlhDsaVerifier.sol` (a library file not used by the measured verifiers). Neither affects behaviour.

## Slither findings and triage

| Detector (impact) | Count | Verdict |
|---|---|---|
| incorrect-shift (High) | 3 to 4 per verifier | False positive. Every instance is a Yul mask `sub(shl(n, 1), 1)` = 2^n - 1 with n a parameter (h, h/d, log2 w). Yul's `shl(shift, value)` takes the shift first, so `shl(n, 1)` is 1 << n as intended; the detector assumes reversed operands whenever the value is a constant. |
| divide-before-multiply (Medium) | 1 to 3 per verifier | Intended. `h / d` is exact because the constructor requires `h % d == 0`; `128 / lg` is exact because the per-layer constructor requires `128 % lg == 0`; `(128 + lgw - 1) / lgw` is the ceiling that FIPS 205 defines as len1. |
| uninitialized-local (Medium) | 2 (`MixedVerifierSha` constructor) | Intended. `cfg` accumulates the per-layer configuration from zero; `l2` stays zero for WOTS+C layers, which have no checksum chains. |
| shadowing-builtin (Low) | 1 per verifier | The parameter name `msg`; harmless. |
| assembly, naming-convention, cyclomatic-complexity (Informational) | | Style. |

No finding indicates a defect. Slither analyzes the inline Yul only coarsely, so this result does not replace the
review of `REVIEW_CHECKLIST.md`; the differential fuzzing (`results/fuzz_evm.csv`) exercises the assembly itself.
