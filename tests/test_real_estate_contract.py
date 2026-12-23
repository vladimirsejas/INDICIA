import json

import numpy as np
import pandas as pd
import pytest

from indicia.real_estate import (comparable_window, real_estate_series_catalog, run_h2_city_heterogeneity,
                                 run_h5_ifix, write_series_catalog)
from tests.test_real_estate_pilot import synth, MONTHS


def test_every_catalog_series_documents_source_unit_periodicity_license_and_limits():
    for spec in real_estate_series_catalog():
        r = spec.record
        assert r.institution and r.source_url and spec.unit and spec.periodicity and spec.license_note
        assert r.known_limitations and spec.acquisition in {"api", "user_file"}
    keys = {s.series_key for s in real_estate_series_catalog()}
    assert {"fipezap_sale", "selic_monthly", "housing_credit_balance", "ifix_total_return", "ivar"} <= keys
    fz = next(s for s in real_estate_series_catalog() if s.series_key == "fipezap_sale")
    assert any("anunciado" in l for l in fz.record.known_limitations)


def test_catalog_json_roundtrip(tmp_path):
    path = write_series_catalog(tmp_path / "c.json")
    assert len(json.loads(path.read_text(encoding="utf-8"))) == len(real_estate_series_catalog())


def test_comparable_window_starts_later_when_coverage_requires_and_cuts_at_breaks():
    cov = {"a": ("2013-05", "2024-12"), "b": ("2015-03", "2024-06")}
    w = comparable_window(cov)
    assert (w["start"], w["end"]) == ("2015-03", "2024-06") and w["started_later_than_requested"] is True
    w2 = comparable_window({"a": ("2014-01", "2024-12")}, {"a": ("2016-07",)})
    assert w2["segments"] == [("2014-01", "2016-06"), ("2016-07", "2024-12")]
    assert (w2["start"], w2["end"]) == ("2016-07", "2024-12") and w2["break_months"] == ["2016-07"]
    assert comparable_window({"a": ("2020-01", "2020-12"), "b": ("2021-06", "2022-01")})["start"] is None


def test_h5_reports_all_lags_and_requires_common_months():
    nom, ipca, selic, credit = synth()
    rng = np.random.default_rng(4)
    ifix = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.005, 0.03, len(MONTHS)))), index=MONTHS)
    out = run_h5_ifix(ifix, nom, ipca)
    assert {r["lag"] for r in out["specifications"]} == {0, 1, 3, 6}
    assert out["specifications_run"] >= 6 and "não é preço de imóvel físico" in out["interpretation"]


def test_h2_detects_planted_city_heterogeneity():
    nom, ipca, selic, credit = synth(beta=-0.5)
    # mesmas séries de juros e IPCA; a cidade B reage com sinal oposto e tem ruído próprio.
    # (ruído idêntico entre as cidades deixaria a variância da diferença das inclinações igual a zero)
    nom2, _, _, _ = synth(seed=0, beta=+0.5, noise_seed=11)
    out = run_h2_city_heterogeneity({"A": nom, "B": nom2}, ipca, selic, lag=1)
    assert out["wald_equal_slopes_p_value"] < 0.01
    nom3, _, _, _ = synth(seed=0, beta=-0.5, noise_seed=12)
    same = run_h2_city_heterogeneity({"A": nom, "B": nom3}, ipca, selic, lag=1)
    assert same["wald_equal_slopes_p_value"] > 0.05
    with pytest.raises(ValueError):
        run_h2_city_heterogeneity({"A": nom}, ipca, selic)
