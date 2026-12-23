"""Deflação por número-índice: valor real na data-base = valor × índice[base] / índice[período]."""
from __future__ import annotations

import pandas as pd

from ..data import DataValidationError


def deflate(frame: pd.DataFrame, index: pd.Series, *, base_period: str, columns=("price_brl", "ppm2_brl")) -> pd.DataFrame:
    if base_period not in index.index:
        raise DataValidationError(f"Base period {base_period} not in index.")
    absent = sorted(set(frame["period"]) - set(index.index))
    if absent:
        raise DataValidationError(f"Periods without price index: {absent[:5]}")
    factor = index[base_period] / frame["period"].map(index)
    out = frame.copy()
    for column in columns:
        out[column.replace("_brl", "_real_brl")] = out[column] * factor
    out.attrs["deflation"] = {"base_period": base_period, "method": "number-index ratio"}
    return out
