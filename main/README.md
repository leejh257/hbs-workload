# Main measurement (window 2026-05-01 to 2026-10-31, UTC)

## 1. Ethereum public mempool (local, Python + DuckDB)

```bash
pip install duckdb pandas
cd main
python scripts/mempool_fetch_reduce.py 2026-05-01 2026-10-31   # about 184 days, restartable
python scripts/mempool_analyze.py --memory 8GB                  # writes results/mempool/*.csv
```

* `mempool_fetch_reduce.py` downloads one day at a time, reduces it to `work/reduced/<day>.parquet`
  (hash prefix, sender, nonce, landed flag, first-seen time) and deletes the raw CSV. Rerun the same
  command to resume or to retry failed days.
* `mempool_analyze.py` reproduces the pilot metrics for the whole window and adds a monthly view
  and two more activity classes (1,001 to 10,000 and above 10,000).
* `work/` is excluded from Git.

## 2. BigQuery (Ethereum EOAs, ERC-4337, layer 2, UTXO chains)

Run in this order in the BigQuery console; each query states its expected scan size.

| Query | Population | Save result as |
|---|---|---|
| `sql/00_check.sql` | dataset freshness; optional column and input-type checks | not needed |
| `sql/10_eth_eoa.sql` | Ethereum EOAs: window count, annual rate, lifetime (nonce) | `results/bigquery/10_eth_eoa.csv` |
| `sql/20_erc4337.sql` | ERC-4337 accounts; EIP-7702 accounts with EOA transactions added | `results/bigquery/20_erc4337.csv` |
| `sql/30_l2.sql` | Arbitrum One, Optimism, Polygon PoS EOAs | `results/bigquery/30_l2.csv` |
| `sql/40_utxo.sql` | Bitcoin and Litecoin single-key addresses | `results/bigquery/40_utxo.csv` |

Window prices (Table S3 of the Supporting Information) come from `sql/50_prices.sql` (Bitcoin feerate, Ethereum base,
priority and blob fees) and `sql/51_l2_prices.sql` (layer-2 gas prices); save them as
`results/bigquery/50_prices.csv` and `results/bigquery/51_l2_prices.csv`.

All four main queries return the same long table:
`chain, population, metric, stat, bin_lo, keys, signatures`, with quantiles, a log2 histogram
and the number of keys above 2^10, 2^16, 2^20 and 2^24.

## 3. Parameter search (Sections 3.1 and 5.2)

```bash
cd main/explore
sh setup_upstream.sh          # fetches the SPHINCS-Parameters model (pinned commit)
python explore.py --workers 8 # writes ../results/explore/{candidates,optimum,timing}.csv
python check_larger_k.py      # sets whose smallest k misses 100 bits at 10 mq: ../results/checks/larger_k.csv
python check_extra_k.py       # 1 to 3 more trees for every (h, a): ../results/checks/extra_k.csv.gz
```

`engine.py` and `paths.py` are reused from the code of the earlier systematization study cited in
the manuscript. Budget classes and signing bounds follow Table 2 and Table S4; the search space is
described in Section S1 of the Supporting Information.

`results/explore/timing_*.csv` hold run times of the search on one machine; they were recorded
with an earlier feasibility filter, so their counts of feasible sets differ from the 18,753 of the
current code, while the enumeration itself is unchanged.

Sensitivity runs (Tables S6 to S9) rerun the exploration with other margins and wallet bounds, for example
`python explore.py --margin 10 --out ../results/sensitivity/margin10` and
`python explore.py --wallet-s 1 --classes ordinary --out ../results/sensitivity/wallet1s` and
`python explore.py --server-s 1 --classes high,extreme --out ../results/sensitivity/server1s`.

## 4. Cost model, figures and sensitivity

Run from the repository root (`pip install pandas matplotlib`):

```bash
python main/analysis/make_figures.py     # Figs. 2 and 3 (workload and mempool), Tables S1 and S2
python main/analysis/cost_model.py       # chain cost functions (main/figures/table_cost_*.csv)
python main/analysis/rollup_optimum.py   # rollup optima per price percentile and stage
python main/analysis/sensitivity.py      # recommended sets (Table 4), Tables S6 to S11, the EIP-8311 floor case
python main/analysis/make_fig_tradeoff.py # supplementary trade-off figure (not in the manuscript)
```

## 5. On-chain verification gas (Section 5.1, Tables 3 and S17)

`gasbench/` contains the Solidity verifiers, the signatures and the Foundry measurements that
calibrate the EVM gas model. See `gasbench/README.md`.

## 6. Additional checks (Supporting Information)

```bash
python main/explore/explore.py --hspan 16 --server-s 10 --classes high,extreme --out main/results/checks/server10s_hspan16
python main/explore/explore.py --margin 1 --classes high --server-s 0.3185 --out main/results/checks/kn_m1
python main/explore/explore.py --margin 2 --classes high --server-s 0.3185 --out main/results/checks/kn_m2
python main/analysis/model_checks.py
```

`model_checks.py` writes `results/checks/`: the signing cost of SLH-DSA-SHA2-128-24 with a cached
hypertree (Section 6.3), the check of the size model and the security engine against FIPS 205 and
Kudinov and Nick (Table S12), other schemes priced with the same model (`baselines.csv`), the optimum
when the extrapolated gas of the search families is scaled, Bitcoin with verification charged in
weight (Table S16), the optima at the 10 s server bound with a wider range of h, the recommended sets
with one more few-time tree, the signing time at the 99th percentile of the grinding searches
(Table S10), and the steps from the conditions of Kudinov and Nick to ours (Table S13).

## 7. Fee-optimal frontier and robust selection (Sections 5.2 and 6)

```bash
python main/analysis/selection.py
python main/analysis/make_fig_selection.py   # figures/fig_family_vs_ratio.png and fig_overview.png
```

`sensitivity.py` (and so `model_checks.py`, which imports it) prices PORS+FP with the measured verifier gas;
set `HBS_GAS_MODEL=extrapolated` to price every family with the SLH-DSA fit instead.

Writes `results/selection/`: the measured PORS+FP verification gas against the extrapolation and the
fit of `analysis/pfp_gas.py` with its leave-one-set-out errors (`pfp_gas.csv`); the fee-optimal frontier of each class, with the interval of the price ratio rho
(price of one gas of verification over the price of one byte) in which each set is optimal
(`hull.csv`); the rho of each chain at the 10th, 50th and 90th percentile and mean prices (`chain_rho.csv`);
and the maximum regret of the median-optimal and the minimax-regret sets over price levels,
Ethereum calldata floors and gas models (`regret.csv`). Both the extrapolated and the measured
PORS+FP gas models are evaluated. `rollup_mean_prices.csv` compares the optima of the rollups at
median and transaction-weighted mean prices (Table S15); `op_minimax_gas_scale.csv` gives how much the
extrapolated gas of the search families may rise before OP Mainnet's minimax-regret set changes; `extra_k_effect.csv`
shows that sets with 1 to 3 extra few-time trees change neither the frontier nor any optimum;
`size_vs_fee.csv` compares the size-optimal set of each class with the fee-optimal set on each chain.
