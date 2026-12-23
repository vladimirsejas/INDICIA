"""Painel município × mês e relatório de cobertura."""
from __future__ import annotations

import pandas as pd


def month_index(period: str) -> int:
    return int(period[:4]) * 12 + int(period[5:]) - 1


def build_panel(indicators: pd.DataFrame, *, min_months: int = 12) -> tuple[pd.DataFrame, dict]:
    if min_months < 3:
        raise ValueError("min_months must be at least 3")
    counts = indicators.groupby("municipality_code")["period"].nunique()
    keep = counts[counts >= min_months].index
    panel = indicators[indicators["municipality_code"].isin(keep)].copy()
    panel["t"] = panel["period"].map(month_index)
    span = panel["t"].max() - panel["t"].min() + 1 if len(panel) else 0
    coverage = {"municipalities_total": int(counts.size), "municipalities_kept": int(len(keep)),
                "municipalities_dropped_few_months": int(counts.size - len(keep)), "min_months": min_months,
                "months_in_span": int(span),
                "mean_share_of_months_observed": float((counts[keep] / span).mean()) if span and len(keep) else 0.0}
    return panel.reset_index(drop=True), coverage
