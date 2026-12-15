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
