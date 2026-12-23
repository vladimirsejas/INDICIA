"""Indicadores por município-mês, com supressão de células pequenas."""
from __future__ import annotations

import pandas as pd


def market_indicators(frame: pd.DataFrame, *, value: str = "ppm2_real_brl", min_obs: int = 10
                      ) -> tuple[pd.DataFrame, dict]:
    if value not in frame:
        raise ValueError(f"Column not found: {value}")
    if min_obs < 3:
        raise ValueError("min_obs must be at least 3")
    grouped = frame.groupby(["municipality_code", "period"])[value]
    table = grouped.agg(n="size", median="median", q25=lambda s: s.quantile(.25), q75=lambda s: s.quantile(.75)).reset_index()
    suppressed = int((table["n"] < min_obs).sum())
    table = table[table["n"] >= min_obs].copy()
    table["iqr"] = table["q75"] - table["q25"]
    table = table.sort_values(["municipality_code", "period"]).reset_index(drop=True)
    table["yoy_change"] = table.groupby("municipality_code")["median"].transform(
        lambda s: s / s.shift(12) - 1)
    return table, {"cells_total": suppressed + len(table), "cells_suppressed_small_n": suppressed,
                   "min_obs": min_obs, "value": value}
