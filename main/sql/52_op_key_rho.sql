-- Per-key effective price ratio rho_eff on OP Mainnet (Sect. 3.2 and 6.4 of the JCE manuscript).
-- For key K: rho_eff(K) = sum_t beta_t / sum_t alpha_t over K's transactions t, with
--   beta_t  = layer-2 gas price paid by t (receipts.effective_gas_price, wei/gas)
--   alpha_t = price of one calldata byte for t = c_t + 16 * beta_t, where c_t is the layer-1 data price per
--             byte (Fjord formula, same scalars as analysis/selection.py):
--             c_t = 0.8365 * (0.005227 * 16 * L1 base fee + 1.014213 * L1 blob base fee),
--             with the Ethereum base fee and blob base fee averaged over the hour of t.
-- Output: one table, a histogram of log10(rho_eff) in bins of 0.02 by activity class (transactions of the key
-- in the window), with the number of keys and of transactions in each bin.
-- Save as results/bigquery/52_op_key_rho.csv (or 52_op_key_rho_prev.csv for the second window).
-- Window: set t_start and t_end. Main window 2026-05-01 to 2026-11-01; second window 2025-11-01 to 2026-05-01.
-- Expected scan: roughly the size of 51_l2_prices.sql for OP Mainnet plus the Ethereum blocks of the window.

DECLARE t_start TIMESTAMP DEFAULT TIMESTAMP('2026-05-01');
DECLARE t_end   TIMESTAMP DEFAULT TIMESTAMP('2026-11-01');

-- hourly Ethereum prices
CREATE TEMP TABLE l1_hour AS
SELECT b.h, b.base_fee, IFNULL(x.blob_fee, 1) AS blob_fee
FROM (SELECT TIMESTAMP_TRUNC(timestamp, HOUR) AS h, AVG(CAST(base_fee_per_gas AS FLOAT64)) AS base_fee
      FROM `bigquery-public-data.crypto_ethereum.blocks`
      WHERE timestamp >= t_start AND timestamp < t_end
      GROUP BY h) AS b
LEFT JOIN (SELECT TIMESTAMP_TRUNC(block_timestamp, HOUR) AS h, AVG(CAST(receipt_blob_gas_price AS FLOAT64)) AS blob_fee
           FROM `bigquery-public-data.crypto_ethereum.transactions`
           WHERE block_timestamp >= t_start AND block_timestamp < t_end AND transaction_type = 3
           GROUP BY h) AS x
USING (h);

-- per key sums over its user-signed transactions
CREATE TEMP TABLE op_key AS
SELECT t.from_address AS addr, COUNT(*) AS n,
       SUM(CAST(r.effective_gas_price AS FLOAT64)) AS sum_beta,
       SUM(0.8365 * (0.005227 * 16 * l.base_fee + 1.014213 * l.blob_fee)
           + 16 * CAST(r.effective_gas_price AS FLOAT64)) AS sum_alpha
FROM `bigquery-public-data.goog_blockchain_optimism_mainnet_us.transactions` AS t
JOIN `bigquery-public-data.goog_blockchain_optimism_mainnet_us.receipts` AS r
  USING (transaction_hash)
JOIN l1_hour AS l
  ON l.h = TIMESTAMP_TRUNC(t.block_timestamp, HOUR)
WHERE t.block_timestamp >= t_start AND t.block_timestamp < t_end
  AND r.block_timestamp >= t_start AND r.block_timestamp < t_end
  AND t.transaction_type IN (0, 1, 2, 3, 4)
GROUP BY addr;

SELECT CASE WHEN n < 10 THEN 'a) 1-9' WHEN n < 100 THEN 'b) 10-99' WHEN n < 1000 THEN 'c) 100-999'
            WHEN n < 10000 THEN 'd) 1000-9999' ELSE 'e) >=10000' END AS activity,
       ROUND(FLOOR(LOG10(GREATEST(sum_beta / sum_alpha, 1e-9)) / 0.02) * 0.02, 2) AS log10_rho_lo,
       COUNT(*) AS keys, SUM(n) AS txs,
       SUM(sum_beta) AS sum_beta, SUM(sum_alpha) AS sum_alpha
FROM op_key
WHERE sum_alpha > 0
GROUP BY activity, log10_rho_lo
ORDER BY activity, log10_rho_lo;
