import json

import numpy as np
import pandas as pd
import pytest

from indicia.data import DataValidationError
from indicia.real_estate import (build_panel, build_real_estate_report, deflate, growth_scenarios,
                                 growth_sensitivity, hedonic, market_indicators, parse_ipca, validate_listings)
from indicia.sources import DataStore
from indicia.real_estate.sources import fetch_ipca

MONTHS = [f"{y}-{m:02d}" for y in (2022, 2023, 2024) for m in range(1, 13)]
CODES = [f"35{i:05d}" for i in range(12)]


def listings(seed=0, per_cell=14):
    rng = np.random.default_rng(seed)
    rows = []
    for ci, code in enumerate(CODES):
        growth = 0.002 * ci                       # crescimento mensal cresce com o município
        for ti, period in enumerate(MONTHS):
            for _ in range(per_cell):
                area = float(rng.uniform(40, 150))
                ppm2 = 5000 * np.exp(growth * ti + rng.normal(0, 0.1)) * (1 + 0.03 * ci)
                rows.append({"municipality_code": code, "period": period, "price_brl": ppm2 * area,
                             "area_m2": area, "operation": "sale"})
    return pd.DataFrame(rows)


def ipca():
    return pd.Series({p: 100 * 1.004 ** i for i, p in enumerate(MONTHS)})


def prepared():
    frame, audit = validate_listings(listings())
    return deflate(frame, ipca(), base_period="2024-12"), audit


def test_validation_counts_every_exclusion():
    raw = listings().head(50)
    raw.loc[0, "price_brl"] = -1
    raw.loc[1, "area_m2"] = np.nan
    raw.loc[2, "period"] = "2022/01"
    raw.loc[3, "operation"] = "rent"
    frame, audit = validate_listings(raw)
    assert (audit["excluded_non_positive"], audit["excluded_missing_or_non_numeric"],
            audit["excluded_bad_period"], audit["excluded_other_operation"]) == (1, 1, 1, 1)
    assert audit["analysed_rows"] == len(frame) == 46
    with pytest.raises(DataValidationError, match="Missing required"):
        validate_listings(raw.drop(columns="area_m2"))
    bad = raw.copy(); bad.loc[0, "municipality_code"] = "123"
    with pytest.raises(DataValidationError):
        validate_listings(bad)


def test_deflation_formula_and_errors():
    frame, _ = validate_listings(listings().head(30))
    real = deflate(frame, ipca(), base_period="2024-12")
    p = frame.loc[0, "period"]
    assert real.loc[0, "price_real_brl"] == pytest.approx(frame.loc[0, "price_brl"] * ipca()["2024-12"] / ipca()[p])
    with pytest.raises(DataValidationError, match="Base period"):
        deflate(frame, ipca(), base_period="2030-01")
    with pytest.raises(DataValidationError, match="without price index"):
        deflate(frame, ipca().drop("2022-01"), base_period="2024-12")


def test_indicators_suppress_small_cells_and_panel_drops_short_series():
    frame, _ = prepared()
    ind, audit = market_indicators(frame, min_obs=10)
    assert audit["cells_suppressed_small_n"] == 0 and len(ind) == 12 * 36
    ind2, audit2 = market_indicators(frame, min_obs=15)
    assert len(ind2) == 0 and audit2["cells_suppressed_small_n"] == 12 * 36
    short = ind[~((ind.municipality_code == CODES[0]) & (ind.period > "2022-05"))]
    panel, cov = build_panel(short, min_months=12)
    assert cov["municipalities_dropped_few_months"] == 1 and cov["months_in_span"] == 36


def test_scenarios_recover_planted_ranking_and_nominal_exceeds_real():
    frame, _ = prepared()
    from indicia.scenarios import run_scenarios
    res = {r.scenario_id: r.estimates for r in run_scenarios(growth_scenarios(frame))}
    order = sorted(res["real_median"], key=res["real_median"].get, reverse=True)
    assert order[:3] == CODES[-1:-4:-1]
    assert all(res["nominal_median"][c] > res["real_median"][c] for c in CODES)


def test_sensitivity_top_k_stable_and_reports_grid():
    frame, _ = prepared()
    out = growth_sensitivity(frame, k=3, grid=((10, 12), (10, 24), (30, 12)))
    assert set(out["selected_in_all"]) == set(CODES[-3:])
    assert out["min_pairwise_jaccard"] == 1.0
    assert out["skipped_grid_points"] == [] or all("reason" in s for s in out["skipped_grid_points"])


def test_hedonic_and_report(tmp_path):
    frame, audit = prepared()
    h = hedonic(frame)
    assert h["clusters"] == 12 and len(h["ci_95"]) == 2
    ind, ind_audit = market_indicators(frame)
    _, cov = build_panel(ind)
    sens = growth_sensitivity(frame, k=3, grid=((10, 12),)) if False else growth_sensitivity(frame, k=3)
    report = build_real_estate_report(frame=frame, audit=audit, coverage=cov, indicator_audit=ind_audit,
                                      sensitivity=sens, sources=[{"dataset_id": "x"}],
                                      input_fingerprints={"a.csv": "0" * 64}, base_period="2024-12")
    assert "Preço de anúncio não é preço de transação" in " ".join(report["limitations"])
    json.dumps(report)   # serializável


def test_ipca_parser_and_cached_fetch(tmp_path):
    header = {"D1C": "Mês (Código)", "D2C": "Variável (Código)", "V": "Valor"}
    payload = [header] + [{"D1C": f"{2020 + i // 12}{i % 12 + 1:02d}", "D2C": "2266", "V": f"{100 + i}"} for i in range(24)]
    calls = []
    def get(url, timeout):
        calls.append(url); return json.dumps(payload).encode()
    store = DataStore(tmp_path)
    s1, m1 = fetch_ipca(store, get)
    s2, m2 = fetch_ipca(store, get)
    assert len(calls) == 1 and m2["served_from_cache"] and s1.equals(s2) and s1.index[0] == "2020-01"
    with pytest.raises(DataValidationError):
        parse_ipca([header])
