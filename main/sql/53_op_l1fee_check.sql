-- Check of the modelled OP Mainnet layer-1 data price c (Sect. 6.4 and 8 of the JCE manuscript).
-- The public dataset's receipts hold no layer-1 fee fields, so the check uses the layer-1 attributes that the
-- sequencer writes into every OP block: the first transaction of each block is a deposit (type 126) to the
-- L1Block contract whose calldata (setL1BlockValuesEcotone / Isthmus / Jovian) carries
--   bytes 4..8 baseFeeScalar, 8..12 blobBaseFeeScalar, 12..20 sequence number, 20..28 L1 timestamp,
--   28..36 L1 block number, 36..68 L1 base fee, 68..100 L1 blob base fee, ...
-- From these the price per byte that the chain actually charged is c_chain = 0.8365 * (16 * baseFeeScalar * basefee
-- + blobBaseFeeScalar * blobBaseFee) / 1e6 (Fjord), compared with the model of sql/52_op_key_rho.sql, which uses
-- constant scalars (5227, 1014213) and hourly averages of Ethereum's base and blob fees.
-- It also reports the share of the layer-2 gas price paid by user transactions that is base fee (the rest is
-- priority fee), from a 0.1% sample.
-- Output: one row per month; save as results/bigquery/53_op_l1fee_check.csv.

DECLARE t_start TIMESTAMP DEFAULT TIMESTAMP('2025-11-01');
DECLARE t_end   TIMESTAMP DEFAULT TIMESTAMP('2026-11-01');

-- hourly Ethereum prices, as in 52_op_key_rho.sql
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

-- layer-1 attributes of every OP block (hex offsets after '0x'; 32-byte fields read from their last 15 hex digits)
CREATE TEMP TABLE attr AS
SELECT block_timestamp AS ts,
       CAST(CONCAT('0x', SUBSTR(input, 11, 8)) AS INT64) AS base_scalar,
       CAST(CONCAT('0x', SUBSTR(input, 19, 8)) AS INT64) AS blob_scalar,
       CAST(CAST(CONCAT('0x', SUBSTR(input, 124, 15)) AS INT64) AS FLOAT64) AS l1_base_fee,
       CAST(CAST(CONCAT('0x', SUBSTR(input, 188, 15)) AS INT64) AS FLOAT64) AS l1_blob_fee
FROM `bigquery-public-data.goog_blockchain_optimism_mainnet_us.transactions`
WHERE block_timestamp >= t_start AND block_timestamp < t_end
  AND transaction_type = 126 AND transaction_index = 0
  AND LOWER(to_address) = '0x4200000000000000000000000000000000000015';

CREATE TEMP TABLE chk AS
SELECT TIMESTAMP_TRUNC(a.ts, MONTH) AS month, a.base_scalar, a.blob_scalar,
       0.8365 * (16 * a.base_scalar * a.l1_base_fee + a.blob_scalar * a.l1_blob_fee) / 1e6 AS c_chain,
       0.8365 * (0.005227 * 16 * l.base_fee + 1.014213 * l.blob_fee) AS c_model
FROM attr AS a
JOIN l1_hour AS l ON l.h = TIMESTAMP_TRUNC(a.ts, HOUR);

CREATE TEMP TABLE share AS
SELECT TIMESTAMP_TRUNC(r.block_timestamp, MONTH) AS month,
       SUM(CAST(b.base_fee_per_gas AS FLOAT64)) / SUM(CAST(r.effective_gas_price AS FLOAT64)) AS base_share_of_sums,
       APPROX_QUANTILES(SAFE_DIVIDE(CAST(b.base_fee_per_gas AS FLOAT64), CAST(r.effective_gas_price AS FLOAT64)), 100)[OFFSET(50)] AS base_share_p50,
       APPROX_QUANTILES(CAST(r.effective_gas_price AS FLOAT64) - CAST(b.base_fee_per_gas AS FLOAT64), 100)[OFFSET(50)] AS tip_wei_p50
FROM `bigquery-public-data.goog_blockchain_optimism_mainnet_us.receipts` AS r
JOIN `bigquery-public-data.goog_blockchain_optimism_mainnet_us.blocks` AS b
  ON b.block_hash = r.block_hash
WHERE r.block_timestamp >= t_start AND r.block_timestamp < t_end
  AND b.block_timestamp >= t_start AND b.block_timestamp < t_end
  AND r.effective_gas_price > 0
  AND RAND() < 0.001
GROUP BY month;

SELECT c.month, COUNT(*) AS op_blocks,
       MIN(c.base_scalar) AS base_scalar_min, MAX(c.base_scalar) AS base_scalar_max,
       MIN(c.blob_scalar) AS blob_scalar_min, MAX(c.blob_scalar) AS blob_scalar_max,
       SUM(c.c_model) / SUM(c.c_chain) AS ratio_of_sums,
       APPROX_QUANTILES(SAFE_DIVIDE(c.c_model, c.c_chain), 100)[OFFSET(10)] AS ratio_p10,
       APPROX_QUANTILES(SAFE_DIVIDE(c.c_model, c.c_chain), 100)[OFFSET(50)] AS ratio_p50,
       APPROX_QUANTILES(SAFE_DIVIDE(c.c_model, c.c_chain), 100)[OFFSET(90)] AS ratio_p90,
       ANY_VALUE(s.base_share_of_sums) AS base_share_of_sums,
       ANY_VALUE(s.base_share_p50) AS base_share_p50,
       ANY_VALUE(s.tip_wei_p50) AS tip_wei_p50
FROM chk AS c
LEFT JOIN share AS s USING (month)
GROUP BY c.month
ORDER BY c.month;
