-- Per-account price ratio of ERC-4337 senders on OP Mainnet (reviewer request: a hash-based key on OP Mainnet
-- signs ERC-4337 user operations, so its price ratio is that of an ERC-4337 account, not of an EOA).
-- For each sender S (smart account) and its user operations u in the window (UserOperationEvent of EntryPoint
-- v0.6, v0.7 and v0.8):
--   beta_u = actualGasCost / actualGasUsed   (the gas price the operation paid, wei/gas)
--   c_u    = layer-1 data price per byte in the hour of u (Fjord formula, same as sql/52):
--            0.8365 * (0.005227 * 16 * L1 base fee + 1.014213 * L1 blob base fee)
-- and per sender X(S) = sum_u c_u / sum_u beta_u. A bundler that charges the layer-1 data of a signature byte
-- at markup k gives rho_eff(S) = 1 / (k * X(S) + 16); analysis/op_erc4337_rho.py evaluates k = 1 to 2.
-- Output: histogram of log10 X in bins of 0.02 by activity class (operations of the sender in the window).
-- Save the result as results/bigquery/54_op_erc4337_rho.csv.
-- Expected scan: the OP Mainnet logs of the window (filtered on three addresses and one topic) plus the
-- Ethereum blocks and blob transactions of the window.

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

-- UserOperationEvent(bytes32 indexed userOpHash, address indexed sender, address indexed paymaster,
--                    uint256 nonce, bool success, uint256 actualGasCost, uint256 actualGasUsed)
CREATE TEMP TABLE ops AS
SELECT CONCAT('0x', SUBSTR(l.topics[OFFSET(2)], 27)) AS sender,
       l.block_timestamp AS ts,
       CAST(CONCAT('0x', SUBSTR(l.data, 3 + 64 * 2 + 48, 16)) AS INT64) AS gas_cost,        -- actualGasCost (wei; fits INT64)
       CAST(CONCAT('0x', SUBSTR(l.data, 3 + 64 * 3 + 48, 16)) AS INT64) AS gas_used,        -- actualGasUsed
       CONCAT('0x', SUBSTR(l.topics[OFFSET(3)], 27)) <> '0x0000000000000000000000000000000000000000' AS sponsored
FROM `bigquery-public-data.goog_blockchain_optimism_mainnet_us.logs` AS l
WHERE l.block_timestamp >= t_start AND l.block_timestamp < t_end
  AND LOWER(l.address) IN ('0x5ff137d4b0fdcd49dca30c7cf57e578a026d2789',    -- EntryPoint v0.6
                           '0x0000000071727de22e5e9d8baf0edac6f37da032',    -- EntryPoint v0.7
                           '0x4337084d9e255ff0702461cf8895ce9e3b5ff108')    -- EntryPoint v0.8
  AND l.topics[OFFSET(0)] = '0x49628fd1471006c1482da88028e9ce4dbb080b815c9b0344d39e5a8e6ec1419f';

CREATE TEMP TABLE acct AS
SELECT o.sender, COUNT(*) AS n, COUNTIF(o.sponsored) AS n_sponsored,
       SUM(CAST(o.gas_cost AS FLOAT64) / NULLIF(CAST(o.gas_used AS FLOAT64), 0)) AS sum_beta,
       SUM(0.8365 * (0.005227 * 16 * l.base_fee + 1.014213 * l.blob_fee)) AS sum_c
FROM ops AS o
JOIN l1_hour AS l ON l.h = TIMESTAMP_TRUNC(o.ts, HOUR)
WHERE o.gas_used > 0
GROUP BY o.sender;

SELECT CASE WHEN n < 10 THEN 'a) 1-9' WHEN n < 100 THEN 'b) 10-99' WHEN n < 1000 THEN 'c) 100-999'
            WHEN n < 10000 THEN 'd) 1000-9999' ELSE 'e) >=10000' END AS activity,
       ROUND(FLOOR(LOG10(GREATEST(sum_c / sum_beta, 1e-9)) / 0.02) * 0.02, 2) AS log10_x_lo,
       COUNT(*) AS accounts, SUM(n) AS ops, SUM(n_sponsored) AS ops_sponsored,
       SUM(sum_beta) AS sum_beta, SUM(sum_c) AS sum_c
FROM acct
WHERE sum_beta > 0
GROUP BY activity, log10_x_lo
ORDER BY activity, log10_x_lo;
