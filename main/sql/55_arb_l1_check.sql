-- Check of the Arbitrum One layer-1 data price used by the model (reviewer request; the OP Mainnet model is
-- checked in sql/53). The model prices one calldata byte on Arbitrum at the hour's Ethereum blob base fee per
-- byte (analysis/selection.py, rho for "arbitrum"). ArbOS charges gasUsedForL1 units of L2 gas at the block's
-- base fee for 16 * (brotli-compressed size) units of layer-1 cost.
--
-- STEP 1 (cheap, run first): which columns the receipts table has. If no column for the L1 gas exists (the
-- RPC field gasUsedForL1, perhaps named gas_used_for_l1), send this result and skip step 2.
SELECT table_name, column_name, data_type
FROM `bigquery-public-data.goog_blockchain_arbitrum_one_us.INFORMATION_SCHEMA.COLUMNS`
WHERE table_name IN ('receipts', 'transactions', 'blocks')
ORDER BY table_name, ordinal_position;

-- STEP 2: a random sample of about 20,000 user transactions from the window, with what is needed to compute
-- the compressed size in Python (analysis/arb_l1_check.py compresses each input with brotli). Replace
-- r.gas_used_for_l1 below by the column name that step 1 shows. Save as results/bigquery/55_arb_l1_check.csv.
DECLARE t_start TIMESTAMP DEFAULT TIMESTAMP('2026-05-01');
DECLARE t_end   TIMESTAMP DEFAULT TIMESTAMP('2026-11-01');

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

SELECT t.block_timestamp, t.transaction_hash, t.transaction_type,
       t.input,                                                -- hex calldata
       CAST(r.gas_used AS INT64) AS gas_used,
       CAST(r.gas_used_for_l1 AS INT64) AS gas_used_for_l1,    -- <- adjust to the name from step 1
       CAST(b.base_fee_per_gas AS FLOAT64) AS l2_base_fee,
       CAST(r.effective_gas_price AS FLOAT64) AS l2_gas_price,
       l.base_fee AS l1_base_fee, l.blob_fee AS l1_blob_fee
FROM `bigquery-public-data.goog_blockchain_arbitrum_one_us.transactions` AS t
JOIN `bigquery-public-data.goog_blockchain_arbitrum_one_us.receipts` AS r USING (transaction_hash)
JOIN `bigquery-public-data.goog_blockchain_arbitrum_one_us.blocks` AS b ON b.block_hash = t.block_hash
JOIN l1_hour AS l ON l.h = TIMESTAMP_TRUNC(t.block_timestamp, HOUR)
WHERE t.block_timestamp >= t_start AND t.block_timestamp < t_end
  AND r.block_timestamp >= t_start AND r.block_timestamp < t_end
  AND b.block_timestamp >= t_start AND b.block_timestamp < t_end
  AND t.transaction_type IN (0, 1, 2, 4)
  AND RAND() < 20000 / 400000000                               -- about 20,000 of some 400 million transactions
LIMIT 25000;
