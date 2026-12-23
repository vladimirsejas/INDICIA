"""Experimental: listing-based sensitivity analysis has not yet been run with real public data.

Quais municípios têm maior crescimento real em todas as especificações e limiares?"""
from __future__ import annotations

from typing import Any

import pandas as pd

from ..comparison import compare_scenarios
from ..decisions import TopKRule, evaluate_decision_stability
from ..scenarios import run_scenarios
from ..validation import audit_results
from .scenarios import growth_scenarios


def growth_sensitivity(frame: pd.DataFrame, *, k: int = 10, grid=((10, 12), (30, 12), (10, 24))) -> dict[str, Any]:
    """Roda especificações × limiares (min_obs, min_months) e testa a estabilidade do top-k."""
    all_results, skipped = [], []
    for min_obs, min_months in grid:
        try:
            scenarios = growth_scenarios(frame, min_obs=min_obs, min_months=min_months)
            for res in run_scenarios(scenarios):
                all_results.append((f"{res.scenario_id}|obs{min_obs}|m{min_months}", res))
        except Exception as exc:   # grade pequena demais para o recorte
            skipped.append({"min_obs": min_obs, "min_months": min_months, "reason": str(exc)[:120]})
    if len(all_results) < 2:
        raise ValueError("Too few valid specifications for a sensitivity analysis.")
    common = set.intersection(*[set(r.estimates) for _, r in all_results])
    if len(common) < k:
        raise ValueError("Fewer common municipalities than k across specifications.")
    estimates = {sid: {u: r.estimates[u] for u in common} for sid, r in all_results}
    stability = evaluate_decision_stability(estimates, TopKRule(k))
    selections = [set(v) for v in stability["selections"].values()]
    return {"k": k, "specifications": list(estimates), "common_municipalities": len(common),
            "selected_in_all": sorted(set.intersection(*selections)),
            "selection_frequencies": {u: f for u, f in stability["selection_frequencies"].items() if f > 0},
            "min_pairwise_jaccard": (min(finite) if (finite := [p["jaccard"] for p in stability["pairwise"] if p["jaccard"] == p["jaccard"]]) else None),
            "audit": audit_results([r for _, r in all_results]),
            "skipped_grid_points": skipped,
            "interpretation": "Frequência descreve só estas especificações; não é probabilidade de ser o melhor mercado."}
