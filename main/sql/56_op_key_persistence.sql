-- Does a key keep its price ratio? (reviewer request; Sect. 6.4 and 8 of the JCE manuscript)
-- For every OP Mainnet key active in both six-month windows (W1: 2025-11-01 to 2026-05-01, W2: 2026-05-01 to
-- 2026-11-01), rho_eff per window exactly as in sql/52_op_key_rho.sql. Output: a two-dimensional histogram of
-- (log10 rho_eff in W1, log10 rho_eff in W2) in bins of 0.05, by activity class (transactions in W2), with keys and
-- transactions per cell. analysis/op_key_persistence.py computes from it the share of keys that stay on the same
-- side of rho_P of each class, and the rank correlation between the windows.
-- Also the price ratio of a wallet that tips nothing (beta = layer-2 base fee only), per window, from the blocks.
-- Save the first result as results/bigquery/56_op_key_persistence.csv and the second (last SELECT) as
-- results/bigquery/56_op_min_tip.csv.
-- Expected scan: about twice that of sql/52 (two windows of OP Mainnet transactions and receipts).

DECLARE w1_start TIMESTAMP DEFAULT TIMESTAMP('2025-11-01');
DECLARE w2_start TIMESTAMP DEFAULT TIMESTAMP('2026-05-01');
DECLARE w2_end   TIMESTAMP DEFAULT TIMESTAMP('2026-11-01');

CREATE TEMP TABLE l1_hour AS
SELECT b.h, b.base_fee, IFNULL(x.blob_fee, 1) AS blob_fee
FROM (SELECT TIMESTAMP_TRUNC(timestamp, HOUR) AS h, AVG(CAST(base_fee_per_gas AS FLOAT64)) AS base_fee
      FROM `bigquery-public-data.crypto_ethereum.blocks`
      WHERE timestamp >= w1_start AND timestamp < w2_end
      GROUP BY h) AS b
LEFT JOIN (SELECT TIMESTAMP_TRUNC(block_timestamp, HOUR) AS h, AVG(CAST(receipt_blob_gas_price AS FLOAT64)) AS blob_fee
           FROM `bigquery-public-data.crypto_ethereum.transactions`
           WHERE block_timestamp >= w1_start AND block_timestamp < w2_end AND transaction_type = 3
           GROUP BY h) AS x
USING (h);

CREATE TEMP TABLE op_key AS
SELECT t.from_address AS addr,
       IF(t.block_timestamp < w2_start, 1, 2) AS win,
       COUNT(*) AS n,
       SUM(CAST(r.effective_gas_price AS FLOAT64)) AS sum_beta,
       SUM(0.8365 * (0.005227 * 16 * l.base_fee + 1.014213 * l.blob_fee)
           + 16 * CAST(r.effective_gas_price AS FLOAT64)) AS sum_alpha
FROM `bigquery-public-data.goog_blockchain_optimism_mainnet_us.transactions` AS t
JOIN `bigquery-public-data.goog_blockchain_optimism_mainnet_us.receipts` AS r
  USING (transaction_hash)
JOIN l1_hour AS l
  ON l.h = TIMESTAMP_TRUNC(t.block_timestamp, HOUR)
WHERE t.block_timestamp >= w1_start AND t.block_timestamp < w2_end
  AND r.block_timestamp >= w1_start AND r.block_timestamp < w2_end
  AND t.transaction_type IN (0, 1, 2, 3, 4)
GROUP BY addr, win;

CREATE TEMP TABLE both AS
SELECT a.addr, b.n AS n2,
       LOG10(GREATEST(a.sum_beta / a.sum_alpha, 1e-9)) AS x1,
       LOG10(GREATEST(b.sum_beta / b.sum_alpha, 1e-9)) AS x2
FROM op_key AS a JOIN op_key AS b ON a.addr = b.addr AND a.win = 1 AND b.win = 2
WHERE a.sum_alpha > 0 AND b.sum_alpha > 0;

SELECT CASE WHEN n2 < 10 THEN 'a) 1-9' WHEN n2 < 100 THEN 'b) 10-99' WHEN n2 < 1000 THEN 'c) 100-999'
            WHEN n2 < 10000 THEN 'd) 1000-9999' ELSE 'e) >=10000' END AS activity,
       ROUND(FLOOR(x1 / 0.05) * 0.05, 2) AS log10_rho1_lo,
       ROUND(FLOOR(x2 / 0.05) * 0.05, 2) AS log10_rho2_lo,
       COUNT(*) AS keys, SUM(n2) AS txs2
FROM both
GROUP BY activity, log10_rho1_lo, log10_rho2_lo
ORDER BY activity, log10_rho1_lo, log10_rho2_lo;

-- minimum-tip wallet: beta = the block's base fee, alpha = c + 16 beta, per window (transaction-weighted over blocks)
SELECT IF(b.block_timestamp < w2_start, 1, 2) AS win,
       APPROX_QUANTILES(CAST(b.base_fee_per_gas AS FLOAT64)
         / (0.8365 * (0.005227 * 16 * l.base_fee + 1.014213 * l.blob_fee) + 16 * CAST(b.base_fee_per_gas AS FLOAT64)), 100)
         AS rho_min_tip_percentiles,
       SUM(CAST(b.base_fee_per_gas AS FLOAT64)) / SUM(0.8365 * (0.005227 * 16 * l.base_fee + 1.014213 * l.blob_fee)
         + 16 * CAST(b.base_fee_per_gas AS FLOAT64)) AS rho_min_tip_pooled
FROM `bigquery-public-data.goog_blockchain_optimism_mainnet_us.blocks` AS b
JOIN l1_hour AS l ON l.h = TIMESTAMP_TRUNC(b.block_timestamp, HOUR)
WHERE b.block_timestamp >= w1_start AND b.block_timestamp < w2_end
GROUP BY win
ORDER BY win;
