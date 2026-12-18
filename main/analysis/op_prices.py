"""OP Mainnet percentile prices used by every analysis (selection.py, sensitivity.py, rollup_optimum.py).

The 10th, 50th and 90th percentiles of OP Mainnet's price ratio are those of the transaction-weighted distribution
of each key's effective ratio (analysis/op_key_rho.py, May to October 2026, all keys), not the ratio of the separate
percentiles of the base fee, blob base fee and L2 gas price, which describes neither a key nor a transaction. The L1
inputs stay at their percentiles; the L2 gas price of each percentile is set so that the ratio equals the
transaction-weighted quantile. The mean (ratio of the mean prices, the population ratio) is unchanged.
OP_JOINT_PERCENTILES=1 restores the separate percentiles."""
import os, pathlib
import pandas as pd

R = pathlib.Path(__file__).resolve().parents[1]
OPB, OPBLOB, OPC = 5227e-6, 1_014_213e-6, 0.8365


def tx_quantiles():
    q = pd.read_csv(R / "results" / "selection" / "op_key_rho_quantiles.csv")
    q = q[(q.window == "2026-05 to 2026-10") & (q.activity == "all keys")].iloc[0]
    return {p: float(q[f"txs_{p}"]) for p in ("p10", "p50", "p90")}


def apply(p1, p2):
    """Overwrite OP's L2 gas price at p10/p50/p90 in p2 (in place)."""
    if os.environ.get("OP_JOINT_PERCENTILES"):
        return p2
    for q, r in tx_quantiles().items():
        g = lambda item: float(p1[(p1.chain == "ethereum") & (p1["item"] == item)][q].iloc[0])
        A = OPC * (OPB * 16 * g("base_fee") + OPBLOB * g("blob_base_fee"))
        p2.loc[(p2.chain == "optimism") & (p2["item"] == "gas_price"), q] = r * A / (1 - 16 * r)
    return p2
