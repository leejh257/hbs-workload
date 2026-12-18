# Hash-based signatures on EVM chains: code and data

This repository holds everything behind the manuscript "Hash-Based Signatures on EVM Chains: A Measured Break-Even between
Signature Bytes and Verification Gas" (Journal of Cryptographic Engineering submission) and its Online Resource 1 (ESM): EVM verifiers, reference signers, test
vectors, gas measurements, the parameter search, the BigQuery and mempool data and every analysis script.

## Layout

| Folder | Content |
|---|---|
| `gasbench/src/` | Solidity/Yul verifiers: `SlhDsaVerifierSha.sol` (SLH-DSA construction), `ForsCVerifierSha.sol` (WOTS+C with FORS or FORS+C), `PorsFpVerifierSha.sol` (WOTS+C/PORS+FP), `MixedVerifierSha.sol` (per-layer hypertrees); `src/test/` holds the ERC-4337 account and token |
| `gasbench/tools/` | reference signers (`forsc_ref.py`, `porsfp_ref.py`, `mixed_ref.py`), vector generators, EVM harnesses (`gas_*_evm.cjs`, `tamper_*_evm.cjs`, `handleops*.{py,cjs}`, `acvp_spx_evm.cjs`), second verifier (`indep_verify.py`), mutation test (`mutate.py`) |
| `gasbench/vectors/`, `gasbench/results/` | test vectors and raw measurements |
| `explore/` | parameter search on the SPHINCS-Parameters model (pinned commit) and its variants |
| `sql/`, `results/bigquery/` | BigQuery queries and their saved outputs |
| `scripts/` | mempool archive pipeline; `run_analysis.sh` rebuilds every analysis output |
| `analysis/` | selection, robustness, tables and figures |
| `results/` | all derived outputs (`selection/`, `sensitivity/`, `checks/`, `decision_map/`, `mempool/`, `explore/`) |

## Environment

Python 3.11 or later with numpy, pandas, scipy, matplotlib, adjustText, duckdb (mempool only) and `slhdsa` (SLH-DSA
vectors); Node 20 or later with solc 0.8.28 (npm `solc`), `@ethereumjs/evm`, `@ethereumjs/common`, `@ethereumjs/util`,
`ethers`, `@account-abstraction/contracts@0.7.0` and `@openzeppelin/contracts@5.0.2`. Versions used:
`requirements.txt` and `gasbench/package.json`.

```bash
export PYTHONPATH=analysis:explore
export SPHINCS_PARAMS=$PWD/explore/third_party/SPHINCS-Parameters   # after sh explore/setup_upstream.sh
export NODE_PATH=$PWD/gasbench/node_modules   # after (cd gasbench && npm install)
```

## Reproducing the paper

1. **Search** (hours; results are included): `cd explore && sh setup_upstream.sh && python explore.py --workers 8 &&
   python check_larger_k.py && python check_extra_k.py && python neighbourhood.py`.
2. **Measurements** (from `gasbench/`; results are included): for each family
   `node tools/gas_<family>_evm.cjs vectors/<set>.json > results/<family>_evm_gas.csv`; negative tests
   `node tools/tamper_<family>_evm.cjs`; `python -I tools/indep_verify.py`; `python tools/mutate.py`;
   `python tools/handleops.py <sets> > results/handleops.csv`; ACVP:
   `python tools/acvp_prepare.py internalProjection.json && node tools/acvp_spx_evm.cjs vectors/acvp/slhdsa_sigver.json`
   (`internalProjection.json` of SLH-DSA-sigVer-FIPS205 from github.com/usnistgov/ACVP-Server).
3. **Data**: BigQuery queries in `sql/` (console; outputs saved under `results/bigquery/`, file names in each query's
   header); mempool: `python scripts/mempool_fetch_reduce.py 2026-05-01 2026-10-31 && python scripts/mempool_analyze.py`.
4. **Analysis**: `ESM_OUT=<esm folder> sh scripts/run_analysis.sh` (about 3 hours on two cores), then
   `python analysis/tables_jce.py <manuscript folder>`.

## Where each result comes from

| Paper item | Script | Output |
|---|---|---|
| Table 3 (price ratios) | `analysis/selection.py` | `results/selection/chain_rho.csv` |
| ESM Table S1 (measured gas), ESM Fig. S1 (file Fig2.pdf) | `analysis/measured_table.py`, `analysis/spx_fit.py`, `analysis/make_figures.py` | `results/selection/measured_all.csv`, `Fig2.pdf` |
| Gas fits (Sect. 4.4, Table S3) | `analysis/forsc_gas.py`, `analysis/pfp_gas.py`, `analysis/spx_fit.py`, `analysis/fit_bootstrap.py` | `results/selection/fit_coefficients.csv` |
| Table 4 (recommended and selected sets), frontier and Fig. 2 (file Fig3.pdf) | `analysis/selection.py`, `analysis/tables_jce.py`, `analysis/make_figures.py` | `hull.csv`, `tab_chains_rows.tex`, `Fig3.pdf` |
| Table 6 (published sets, against the recommended set) | `analysis/baselines.py`, `analysis/tables_jce.py` | `results/selection/baselines.csv` |
| Sect. 6.1 regret, Table S4 | `analysis/selection.py` | `results/selection/regret.csv` |
| Fit error (Sect. 6.1, Table S15) | `analysis/fit_uncertainty.py`, `analysis/fit_bootstrap.py` | `results/selection/fit_bootstrap_summary.csv` |
| Certificate and decision map, Fig. 3 (file Fig4.pdf), Table S8 | `analysis/decision_map.py` | `results/decision_map/` |
| OP Mainnet per-key analysis (Sect. 6.4), Tables S17 and S18 | `sql/52_op_key_rho.sql`, `analysis/op_key_rho.py`, `analysis/op_key_regret.py` | `results/selection/op_key_*.csv` |
| ESM Fig. S2 (OP regret) | `analysis/make_figures.py` | `Fig5.pdf` |
| Budget classes (Table 8), Tables S9 and S10 | `sql/10` to `sql/40`, `scripts/mempool_*.py` | `results/bigquery/`, `results/mempool/` |
| Stages, margin and wallet sensitivity (Tables S5, S6) | `analysis/sensitivity.py` | `results/sensitivity/` |
| Per-layer hypertrees (Table S7) | `analysis/mixed_w.py` | `results/checks/mixed_w.csv` |
| Hash-count model comparison (Table S11) | `analysis/model_vs_measured.py`, `analysis/model_checks.py` | `results/checks/` |
| Mutation test (Table S12) | `gasbench/tools/mutate.py` | `gasbench/results/mutation*.csv` |
| Security (Tables S13, S14) | `analysis/security_variants.py` | `results/checks/security_*.csv` |
| ERC-4337 transactions (Sect. 4.4, Table S16) | `gasbench/tools/handleops.py` | `gasbench/results/handleops.csv`, `results/selection/erc4337.csv` |
| Implementation and hash sensitivity (Sect. 8, Table S19) | `analysis/impl_sensitivity.py` | `results/sensitivity/impl_sensitivity.csv` |
| Bitcoin scenario (ESM Sect. S8) | `analysis/tables_jce.py` | `tab_chains_btc_rows.tex` |
| All ESM tables | `analysis/esm_tables.py <esm folder>` | `esm_tables.tex` |
| Near-optimal sets measured (Sect. 6.1, ESM Sect. S6): list, then measure, then compare | `analysis/neighbours.py`, `gasbench/tools/gen_vectors_forsc.py`, `gasbench/tools/gas_forsc_evm.cjs`, `analysis/neighbours_measured.py` | `results/selection/neighbours*.csv`, `gasbench/results/neighbours_evm_gas.csv` (also appended to `forsc_evm_gas.csv`), `handleops_extreme_new.csv` |
| Differential fuzzing (Sect. 4.3, Table S33) | `gasbench/tools/fuzz_gen.py`, `gasbench/tools/fuzz_evm.cjs`, `analysis/fuzz_table.py` | `gasbench/results/fuzz_evm.csv` |
| Static analysis (ESM Sect. S4) | solc 0.8.28 and Slither, see the file | `gasbench/results/static/SUMMARY.md` |
| Manual review checklist | | `gasbench/REVIEW_CHECKLIST.md` |
| Gas by phase from the EVM step trace (Sect. 4.4, ESM Table S25) | `gasbench/tools/phase_gas.cjs`, `analysis/phase_gas.py` | `gasbench/results/phase_gas_*.csv`, `results/sensitivity/phase_gas_sets.csv`, `phase_constants.json` |
| Break-even of PORS+FP (Sect. 5.3, ESM Table S22) | `analysis/breakeven.py` | `results/sensitivity/breakeven.csv` |
| Ethereum choice against the gas E counted by the floor rule (Sect. 5.2, ESM Table S28) | `analysis/e_sweep.py` | `results/sensitivity/e_sweep.csv` |
| Recommended sets and their robustness (Sect. 6.1, Table 5, ESM Table S29) | `analysis/robustness.py` | `results/sensitivity/robustness*.csv`, `recommended.csv` |
| Adversarial rejection gas (Sect. 4.2, ESM Table S30) | `gasbench/tools/adv_reject_vectors.py`, `gasbench/tools/gas_forsc_evm.cjs` | `gasbench/results/adv_reject.csv` |
| OP Mainnet out of sample (Sect. 6.4, ESM Table S27) | `analysis/op_key_oos.py` | `results/selection/op_key_oos.csv` |
| Cost of a WOTS+C counter fault (Sect. 7.2, ESM Sect. S3) | `analysis/counter_fault.py` | `results/sensitivity/counter_fault.csv` |
| Signing work of the release check and the sets it implies (Sect. 7.2) | `analysis/release_check.py` | `results/sensitivity/release_check.csv` |
| OP Mainnet ERC-4337 accounts and ratio persistence (Sect. 6.4, ESM Tables S24, S26) | `sql/54_op_erc4337_rho.sql`, `sql/56_op_key_persistence.sql`, `analysis/op_erc4337_rho.py`, `analysis/op_key_persistence.py` | `results/selection/op_erc4337_rho.csv`, `op_key_persistence.csv` |
| Key derivation bound to the parameter set, signature counter, release check (least WOTS+C counter), gas-limit rule, state bound to key, device and chain (Sect. 4.1, 4.2, 7.2) | `gasbench/tools/keymgmt.py` (self-test: `python tools/keymgmt.py`) | |
| A check of 43 groups of numbers quoted in the text (not every number) | `analysis/check_numbers.py MAIN.pdf ESM.pdf` (needs `pdftotext`), `analysis/extra_numbers.py` | `results/selection/extra_numbers.json` |

Importing `analysis/selection.py` recomputes and rewrites the files of `results/selection/`; the outputs are
deterministic.

## Licence

Code: MIT. Data derived from public BigQuery datasets and the Flashbots Mempool Dumpster archive keep their sources'
terms.
| Frontier vertices measured (Sect. 4.4, ESM hull table) | `gasbench/tools/gen_vectors_pfp.py`, `gasbench/tools/gas_pfp_evm.cjs` | vectors `v16_*`, appended to `gasbench/results/pfp_evm_gas.csv` |
| Random hold-out test of the gas fits (Sect. 4.4, ESM hold-out table) | `analysis/holdout_sample.py` (drawn once), `gasbench/tools/gen_vectors_*.py`, `gas_*_evm.cjs`, `analysis/holdout.py` | `results/selection/holdout*.csv`, `gasbench/results/holdout_*_evm_gas.csv` |
| KECCAK256 verifiers measured (Sect. 8, ESM KECCAK256 table) | `gasbench/tools/make_keccak.py` (writes `src/*Keccak*.sol`), signers with `HBS_HASH=keccak`, `analysis/keccak_measured.py` | `gasbench/results/keccak_*_evm_gas.csv`, `results/sensitivity/keccak_measured.csv`, `keccak_D.json` |
| OP Mainnet percentiles (transaction-weighted per-key ratios, Table 3) | `analysis/op_prices.py` (used by `selection.py`, `sensitivity.py`, `rollup_optimum.py`) | `results/selection/chain_rho.csv` |
| Signing work as a distribution (Sect. 8, ESM signing table) | `analysis/signer_tail.py` | `results/sensitivity/signer_tail.csv` |
| LMS/HSS and lattice comparison (Sect. 8, ESM stateful table) | `analysis/lms_compare.py` | `results/sensitivity/lms_compare.csv` |
| Code size and deployment gas (Sect. 4.4, ESM deployment table) | `gasbench/tools/deploy_cost.cjs` | `gasbench/results/deploy_cost.csv` |
| LMS/HSS verifier and its measurement (Sect. 8, ESM stateful table) | `gasbench/src/LmsVerifierSha.sol`, `gasbench/tools/gen_vectors_lms.py` (pyhsslms), `gasbench/tools/gas_lms_evm.cjs`, `analysis/lms_compare.py` | `gasbench/results/lms_evm_gas.csv`, `results/sensitivity/lms_compare.csv` |
| FORS(+C) fit with a term per tree (Sect. 4.4) | `FG_KTERM=1 SELECTION_DIR=selection_kterm python analysis/fit_kterm.py` | `results/sensitivity/fit_kterm.json` |
