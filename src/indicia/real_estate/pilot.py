"""Estudo piloto: juros, crédito e preços residenciais. Grade de especificações PRÉ-DECLARADA.

Variação mensal do log do preço (real ou nominal) contra variações defasadas da Selic e, no cenário B,
do crédito real. Erros HAC (Newey-West). Todas as especificações são relatadas, nenhuma é escolhida.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .series import merge_monthly

MIN_N = 36


def _spec(name, y, X, window, maxlags=6):
    data = pd.concat([y.rename("y"), X], axis=1).dropna()
    if window[0]:
        data = data[data.index >= window[0]]
    if window[1]:
        data = data[data.index <= window[1]]
    if len(data) < MIN_N:
        return {"scenario": name, "skipped": True, "n": int(len(data)), "reason": f"fewer than {MIN_N} observations"}
    fit = sm.OLS(data["y"], sm.add_constant(data.drop(columns="y"))).fit(cov_type="HAC", cov_kwds={"maxlags": maxlags})
    ci = fit.conf_int().loc["d_selic"].tolist()
    return {"scenario": name, "skipped": False, "n": int(fit.nobs), "first": data.index[0], "last": data.index[-1],
            "coef_d_selic": float(fit.params["d_selic"]), "ci_95": [float(v) for v in ci],
            "p_value": float(fit.pvalues["d_selic"]), "r_squared": float(fit.rsquared)}


def run_pilot(price_nominal: pd.Series, ipca_index: pd.Series, selic: pd.Series, credit_balance: pd.Series, *,
              city_prices: dict[str, pd.Series] | None = None, lags=(0, 1, 3, 6),
              windows=((None, None), (None, "2019-12"), ("2020-01", None))) -> dict[str, Any]:
    merged, audit = merge_monthly({"price_nominal": price_nominal, "ipca": ipca_index, "selic": selic,
                                   "credit": credit_balance})
    base = merged["ipca"].iloc[-1]
    real_price = merged["price_nominal"] * base / merged["ipca"]
    real_credit = merged["credit"] * base / merged["ipca"]
    d = lambda s: 100 * np.log(s).diff()   # noqa: E731
    dy_real, dy_nom, dcredit = d(real_price), d(merged["price_nominal"]), d(real_credit)
    d_selic = merged["selic"].diff()
    results = []

    def lagged(prefix_credit):
        cols = {f"d_selic": d_selic}
        X = pd.DataFrame(cols)
        return X

    for lag in lags:
        for window in windows:
            tag = {"lag": lag, "window": [window[0], window[1]]}
            X = pd.DataFrame({"d_selic": d_selic.shift(lag)})
            results.append({**_spec("A_basic_real", dy_real, X, window), **tag})
            XB = X.assign(d_credit=dcredit.shift(lag))
            results.append({**_spec("B_with_credit", dy_real, XB, window), **tag})
            results.append({**_spec("C_nominal", dy_nom, X, window), **tag})
            for city, series in (city_prices or {}).items():
                try:
                    m, _ = merge_monthly({"p": series, "ipca": ipca_index, "selic": selic})
                except Exception as exc:
                    results.append({"scenario": f"D_city_{city}", "skipped": True, "n": 0, "reason": str(exc)[:100], **tag})
                    continue
                y = d(m["p"] * m["ipca"].iloc[-1] / m["ipca"])
                results.append({**_spec(f"D_city_{city}", y, pd.DataFrame({"d_selic": m["selic"].diff().shift(lag)}), window), **tag})
    used = [r for r in results if not r["skipped"]]
    if not used:
        raise ValueError("No specification had enough observations.")
    coefs = np.array([r["coef_d_selic"] for r in used])
    summary = {"specifications_run": len(used), "specifications_skipped": len(results) - len(used),
               "coef_min": float(coefs.min()), "coef_max": float(coefs.max()),
               "share_negative": float((coefs < 0).mean()),
               "share_ci_excludes_zero": float(np.mean([r["ci_95"][0] > 0 or r["ci_95"][1] < 0 for r in used])),
               "sign_is_consistent": bool((coefs < 0).all() or (coefs > 0).all())}
    return {"question": "As relações entre juros, crédito e preços residenciais permanecem estáveis quando mudam a especificação, o indicador de preço e o período?",
            "base_period": merged.index[-1], "audit": audit, "specifications": results, "summary": summary,
            "interpretation": ("Todas as especificações pré-declaradas estão relatadas; nenhuma foi escolhida pelo resultado. "
                               "Associação em diferenças mensais não demonstra que a Selic causou a variação dos preços; "
                               "defasagens são testadas todas, sem selecionar a mais conveniente.")}


def run_h5_ifix(ifix_total_return: pd.Series, price_nominal: pd.Series, ipca_index: pd.Series, *,
                lags=(0, 1, 3, 6), windows=((None, None), (None, "2019-12"), ("2020-01", None))) -> dict[str, Any]:
    """H5: variação mensal do IFIX (retorno total) versus variação do preço real físico, todas as defasagens."""
    merged, audit = merge_monthly({"ifix": ifix_total_return, "price": price_nominal, "ipca": ipca_index})
    real_price = merged["price"] * merged["ipca"].iloc[-1] / merged["ipca"]
    d = lambda s: 100 * np.log(s).diff()   # noqa: E731
    results = []
    for lag in lags:
        for window in windows:
            X = pd.DataFrame({"d_selic": d(merged["ifix"]).shift(lag)})     # nome interno reutilizado: coef do IFIX
            r = _spec("H5_ifix_vs_real_price", d(real_price), X, window)
            r["lag"], r["window"] = lag, [window[0], window[1]]
            if not r["skipped"]:
                r["coef_d_ifix"] = r.pop("coef_d_selic")
            results.append(r)
    used = [r for r in results if not r["skipped"]]
    return {"audit": audit, "specifications": results, "specifications_run": len(used),
            "share_ci_excludes_zero": float(np.mean([r["ci_95"][0] > 0 or r["ci_95"][1] < 0 for r in used])) if used else None,
            "interpretation": "Relata todas as defasagens e janelas. Cotação de fundos não é preço de imóvel físico; associação não é causa."}


def run_h2_city_heterogeneity(city_prices: dict[str, pd.Series], ipca_index: pd.Series, selic: pd.Series, *, lag: int = 1) -> dict[str, Any]:
    """H2: a relação preço real × Δ Selic difere entre cidades? Wald de igualdade das inclinações."""
    import statsmodels.formula.api as smf
    if len(city_prices) < 2:
        raise ValueError("At least two cities are required.")
    frames = []
    for city, series in city_prices.items():
        m, _ = merge_monthly({"p": series, "ipca": ipca_index, "selic": selic})
        real = m["p"] * m["ipca"].iloc[-1] / m["ipca"]
        frames.append(pd.DataFrame({"y": 100 * np.log(real).diff(), "x": m["selic"].diff().shift(lag),
                                    "city": city, "month": m.index}))
    data = pd.concat(frames).dropna()
    fit = smf.ols("y ~ C(city) + x:C(city) - 1", data=data).fit(cov_type="cluster",
                                                                 cov_kwds={"groups": pd.factorize(data["month"])[0]})
    slopes = [n for n in fit.params.index if ":" in n]
    constraints = [f"{slopes[0]} = {s}" for s in slopes[1:]]
    wald = fit.wald_test(", ".join(constraints), scalar=True)
    return {"lag": lag, "n": int(fit.nobs), "cities": sorted(city_prices),
            "slopes": {n.split("[")[1].rstrip("]").replace("T.", ""): float(fit.params[n]) for n in slopes},
            "wald_equal_slopes_p_value": float(wald.pvalue),
            "interpretation": "Teste de igualdade das inclinações entre cidades; erros agrupados por mês. Não é teste causal."}
