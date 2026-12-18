#!/bin/sh
# analysis/holdout_sample.py drew the hold-out sets once (seed 2026); it is not rerun, so that the measured sets stay those drawn.
# (analysis/neighbours_measured.py documents the first neighbour experiment and is not rerun: its sets are now measured)
# Rebuilds every analysis output of the paper from the measured data and the search results, in dependency order.
# Usage (from the repository root): ESM_OUT=dir sh scripts/run_analysis.sh
# Needs SPHINCS_PARAMS (path to the pinned SPHINCS-Parameters checkout, see README). Takes about 3 to 4 hours on two
# cores; every script that imports analysis/selection.py needs about 9 minutes and 5 GB of memory to start, so run
# one at a time.
set -e
export PYTHONPATH=analysis:explore
for s in spx_fit selection keccak_measured holdout sensitivity robustness signer_tail model_checks decision_map fit_uncertainty "fit_bootstrap 200" baselines \
         measured_table model_vs_measured mixed_w security_variants op_key_rho op_erc4337_rho op_key_regret impl_sensitivity phase_gas \
         breakeven e_sweep op_fastlz_check op_key_persistence op_key_oos extra_numbers neighbours fuzz_table tables_jce make_figures \
         security_uncapped counter_fault release_check lms_compare; do   # fit_kterm.py runs separately (see README)
  echo "== $s"; set -- $s; f=$1; shift
  if [ "$f" = fuzz_table ]; then python3 analysis/fuzz_table.py > "${ESM_OUT:-.}/tab_fuzz_rows.tex"; continue; fi
  python3 analysis/$f.py "$@"
done
# the leaner PORS+FP verifier (ESM Table S20): its own selection directory
echo "== pfp_opt_effect"
PFP_IMPL=opt SELECTION_DIR=selection_pfp_opt python3 analysis/pfp_opt_effect.py
if [ -n "$ESM_OUT" ]; then python3 analysis/esm_tables.py "$ESM_OUT"; fi
echo "== done"
