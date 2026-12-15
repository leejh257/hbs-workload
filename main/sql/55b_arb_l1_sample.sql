-- STEP 2: a random sample of about 20,000 user transactions from one week (2026-10-01 to 10-08), with what is needed to compute
-- the compressed size in Python (analysis/arb_l1_check.py compresses each input with brotli). Replace
-- r.gas_used_for_l1 below by the column name that step 1 shows. Save as results/bigquery/55_arb_l1_check.csv.
DECLARE t_start TIMESTAMP DEFAULT TIMESTAMP('2026-10-01');
DECLARE t_end   TIMESTAMP DEFAULT TIMESTAMP('2026-10-08');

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
  AND RAND() < 0.002                                            -- about 20,000 of one week's transactions
LIMIT 25000;
