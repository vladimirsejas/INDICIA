"""Experimental: the individual-listing models have not yet been run with real public data.

Modelos exploratórios: tendência por município e preço hedônico simples."""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf


def municipal_trend(panel: pd.DataFrame, *, value: str = "median") -> dict[str, float]:
    """Crescimento anualizado (log-linear) da mediana mensal, por município."""
    out = {}
    for code, g in panel.groupby("municipality_code"):
        slope = np.polyfit(g["t"].to_numpy(float), np.log(g[value].to_numpy(float)), 1)[0]
        out[str(code)] = float(np.expm1(12 * slope))
    return out


def hedonic(frame: pd.DataFrame, *, value: str = "ppm2_real_brl") -> dict:
    """log(preço/m²) ~ log(área) + efeitos fixos de mês e município; erros agrupados por município."""
    data = frame.copy()
    data["log_value"] = np.log(data[value])
    data["log_area"] = np.log(data["area_m2"])
    terms = "log_area + C(period) + C(municipality_code)"
    for extra in ("bedrooms", "property_type"):
        if extra in data and data[extra].notna().all():
            terms += " + " + ("C(property_type)" if extra == "property_type" else "bedrooms")
    if data["municipality_code"].nunique() < 2:
        raise ValueError("At least two municipalities are required for clustered errors.")
    fit = smf.ols(f"log_value ~ {terms}", data=data).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(data["municipality_code"])[0]})
    ci = fit.conf_int().loc["log_area"].tolist()
    return {"n": int(fit.nobs), "clusters": int(data["municipality_code"].nunique()),
            "coef_log_area": float(fit.params["log_area"]), "ci_95": [float(v) for v in ci],
            "r_squared": float(fit.rsquared),
            "interpretation": "Associação exploratória entre área e preço por m² dentro do mesmo município e mês; não é efeito causal."}
