"""Descoberta com robustez: quais unidades fogem do padrão em *todas* as especificações?

Liga a camada 0.2 (regressão) à 0.1 (cenários, estabilidade de decisão). Resíduo alto não é
efeito nem causa: é a distância entre o observado e o que a relação média prevê.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .decisions import TopKRule, evaluate_decision_stability
from .models import AnalysisScenario
from .scenarios import run_scenarios
from .comparison import compare_scenarios
from .validation import audit_results


def _prepare(frame: pd.DataFrame, id_column: str, x: str, y: str) -> pd.DataFrame:
    for column in (id_column, x, y):
        if column not in frame:
            raise ValueError(f"Column not found: {column}")
    data = frame[[id_column, x, y]].copy()
    data[id_column] = data[id_column].astype(str)
    data[[x, y]] = data[[x, y]].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
    data = data.dropna()
    data = data[(data[x] > 0) & (data[y] > 0)]
    if data[id_column].duplicated().any():
        raise ValueError(f"Duplicate values in {id_column}")
    if len(data) < 30:
        raise ValueError("At least 30 complete positive observations are required.")
    data["_lx"], data["_ly"] = np.log(data[x]), np.log(data[y])
    return data


def residual_scenarios(frame: pd.DataFrame, *, id_column: str, x: str = "population",
                       y: str = "gdp_per_capita_brl") -> list[AnalysisScenario]:
    """Três especificações pré-declaradas; todas dão resíduo para as mesmas unidades."""
    data = _prepare(frame, id_column, x, y)
    design_all = sm.add_constant(data["_lx"], has_constant="add")
    cutoff = float(data[x].quantile(0.99))
    core = data[data[x] <= cutoff]

    def ols_all():
        fit = sm.OLS(data["_ly"], design_all).fit()
        return dict(zip(data[id_column], (data["_ly"] - fit.predict(design_all)).astype(float)))

    def ols_without_top1():
        fit = sm.OLS(core["_ly"], sm.add_constant(core["_lx"], has_constant="add")).fit()
        return dict(zip(data[id_column], (data["_ly"] - fit.predict(design_all)).astype(float)))

    def huber():
        fit = sm.RLM(data["_ly"], design_all, M=sm.robust.norms.HuberT()).fit()
        return dict(zip(data[id_column], (data["_ly"] - fit.predict(design_all)).astype(float)))

    base = {"data_source": "quadro integrado informado", "geography": id_column}
    return [
        AnalysisScenario("ols_all", "OLS log-log, todas as unidades", ols_all,
                         {"x": x, "y": y}, description="Resíduo da reta ajustada em todas as unidades.", **base),
        AnalysisScenario("ols_excluding_top_1pct_population", "OLS log-log sem o 1% mais populoso",
                         ols_without_top1, {"x": x, "y": y, "population_cutoff": cutoff},
                         description="Reta ajustada sem o 1% mais populoso; resíduo para todas.", **base),
        AnalysisScenario("huber_rlm", "Regressão robusta (Huber)", huber, {"x": x, "y": y},
                         description="Reta robusta a pontos extremos; resíduo para todas.", **base),
    ]


def robust_outliers(frame: pd.DataFrame, *, id_column: str, x: str = "population",
                    y: str = "gdp_per_capita_brl", k: int = 20, direction: str = "highest") -> dict[str, Any]:
    """Unidades escolhidas pelo top-k de resíduo em todos os cenários (ou em quais delas)."""
    results = run_scenarios(residual_scenarios(frame, id_column=id_column, x=x, y=y))
    audit = audit_results(results)
    stability = evaluate_decision_stability({r.scenario_id: dict(r.estimates) for r in results},
                                            TopKRule(k, direction=direction))
    selections = {sid: set(units) for sid, units in stability["selections"].items()}
    in_all = sorted(set.intersection(*selections.values()))
    in_some = sorted(set.union(*selections.values()) - set(in_all))
    comparison = compare_scenarios(results)
    ranges = {row["unit_id"]: row["range"] for row in comparison["rows"]}
    return {
        "rule": stability["rule"], "scenario_ids": stability["scenario_ids"],
        "selected_in_all_scenarios": in_all,
        "selected_in_some_scenarios": in_some,
        "selection_frequencies": {u: stability["selection_frequencies"][u] for u in in_all + in_some},
        "residual_range_across_scenarios": {u: ranges[u] for u in in_all + in_some},
        "pairwise_jaccard": stability["pairwise"],
        "rank_correlations": stability["rank_correlations"],
        "audit": audit,
        "interpretation": (
            "Resíduo alto indica que a unidade está acima do que a relação média entre as duas "
            "variáveis prevê, nas especificações testadas. Não é efeito, causa nem prioridade "
            "verdadeira; a frequência de seleção descreve só estes cenários."),
    }
