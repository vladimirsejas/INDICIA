"""Experimental: individual-listing scenarios have not yet been run with real public data.

Cenários de crescimento de preço por município, no formato da camada 0.1."""
from __future__ import annotations

import pandas as pd

from ..models import AnalysisScenario
from .indicators import market_indicators
from .models import municipal_trend
from .panel import build_panel


def _trend_cells(frame, value, min_obs, min_months):
    ind, _ = market_indicators(frame, value=value, min_obs=min_obs)
    panel, _ = build_panel(ind, min_months=min_months)
    return panel


def growth_scenarios(frame: pd.DataFrame, *, min_obs: int = 10, min_months: int = 12) -> list[AnalysisScenario]:
    base_units = set(_trend_cells(frame, "ppm2_real_brl", min_obs, min_months)["municipality_code"])
    lo, hi = frame["ppm2_real_brl"].quantile([.01, .99])
    trimmed = frame[(frame["ppm2_real_brl"] >= lo) & (frame["ppm2_real_brl"] <= hi)]

    def restrict(result):
        return {k: v for k, v in result.items() if k in base_units}

    def real():
        return restrict(municipal_trend(_trend_cells(frame, "ppm2_real_brl", min_obs, min_months)))

    def nominal():
        return restrict(municipal_trend(_trend_cells(frame, "ppm2_brl", min_obs, min_months)))

    def real_trimmed():
        return restrict(municipal_trend(_trend_cells(trimmed, "ppm2_real_brl", min_obs, min_months)))

    meta = {"data_source": "anúncios informados pelo usuário", "geography": "município"}
    return [AnalysisScenario("real_median", "Tendência log-linear da mediana real", real, {"min_obs": min_obs}, **meta),
            AnalysisScenario("nominal_median", "Tendência log-linear da mediana nominal", nominal, {"min_obs": min_obs}, **meta),
            AnalysisScenario("real_median_trimmed", "Mediana real sem 1% extremos", real_trimmed,
                             {"min_obs": min_obs, "trim": 0.01}, **meta)]
