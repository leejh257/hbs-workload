"""Measured verification gas of the SLH-DSA-construction sets (SHA-256 precompile).

The means come from gasbench/results/spx_evm_gas.csv (EthereumJS EVM, the same method as every other family;
see spx_fit.py). Every selection script prices a measured SLH-DSA-construction set with its measured mean and
every other one with the SLH-DSA fit, as for the other families.
"""
import pandas as pd

import spx_fit as SF

MEAN = dict(SF.MEASURED)


def apply(df, ex):
    """Replace ex (fitted gas) by the measured mean for measured SLH-DSA-construction rows of df."""
    if "family" not in df:
        return ex
    key = list(zip(df["h"], df["d"], df["a"], df["k"], df["w"]))
    meas = pd.Series([MEAN.get(tuple(int(x) for x in t)) for t in key], index=df.index, dtype=float)
    return ex.where(~((df["family"] == "SPX") & meas.notna()), meas)
