import json

import numpy as np
import pandas as pd
import pytest

from indicia.data import DataValidationError
from indicia.real_estate import merge_monthly, parse_sgs_monthly, read_monthly_csv, run_pilot
from indicia.real_estate.bcb import fetch_sgs
from indicia.sources import DataStore

MONTHS = [f"{y}-{m:02d}" for y in range(2013, 2025) for m in range(1, 13)]


def synth(seed=0, beta=-0.5, noise_seed=None):
    rng = np.random.default_rng(seed)
    n = len(MONTHS)
    selic = pd.Series(10 + np.cumsum(rng.normal(0, 0.3, n)), index=MONTHS)
    ipca = pd.Series(100 * 1.004 ** np.arange(n), index=MONTHS)
    credit = pd.Series(1000 * np.exp(np.cumsum(rng.normal(0.01, 0.01, n))), index=MONTHS)
    dsel = selic.diff().shift(1).fillna(0)
    noise = (np.random.default_rng(noise_seed) if noise_seed is not None else rng).normal(0, 0.3, n)
    growth = 0.5 + beta * dsel + noise                           # % ao mês, real
    real = 100 * np.exp(np.cumsum(growth / 100))
    price_nominal = pd.Series(real * ipca.to_numpy() / ipca.iloc[-1], index=MONTHS)
    return price_nominal, ipca, selic, credit


def test_pilot_recovers_planted_lag_and_reports_all_specs():
    out = run_pilot(*synth())
    a = [r for r in out["specifications"] if r["scenario"] == "A_basic_real" and not r["skipped"]
         and r["window"] == [None, None]]
    by_lag = {r["lag"]: r["coef_d_selic"] for r in a}
    assert by_lag[1 if 1 in by_lag else 0] == pytest.approx(-0.5, abs=0.2)
    assert abs(by_lag[0]) < 0.25 and abs(by_lag[3]) < 0.25         # defasagens erradas ~ 0
    s = out["summary"]
    assert s["specifications_run"] + s["specifications_skipped"] == len(out["specifications"])
    assert out["audit"]["common_n"] == len(MONTHS)


def test_pilot_is_reproducible_and_nominal_differs_from_real():
    a, b = run_pilot(*synth()), run_pilot(*synth())
    assert a["specifications"] == b["specifications"]
    pick = lambda out, sc: next(r for r in out["specifications"] if r["scenario"] == sc and r["lag"] == 1 and r["window"] == [None, None])  # noqa: E731
    assert pick(a, "C_nominal")["coef_d_selic"] != pick(a, "A_basic_real")["coef_d_selic"]


def test_short_windows_are_skipped_and_recorded_not_hidden():
    out = run_pilot(*synth(), windows=((None, None), ("2024-01", None)))
    skipped = [r for r in out["specifications"] if r["skipped"]]
    assert skipped and all("reason" in r and r["n"] < 36 for r in skipped)
    assert all(r["first"] >= "2013-02" for r in out["specifications"] if not r["skipped"])


def test_city_scenarios_and_gap_rejection():
    nom, ipca, selic, credit = synth()
    out = run_pilot(nom, ipca, selic, credit, city_prices={"sp": nom * 1.1}, lags=(1,), windows=((None, None),))
    assert any(r["scenario"] == "D_city_sp" for r in out["specifications"])
    with pytest.raises(DataValidationError, match="internal gaps"):
        merge_monthly({"a": nom.drop("2018-05"), "b": ipca})


def test_sgs_parser_rejects_non_monthly_and_counts_dropped(tmp_path):
    ok = [{"data": "01/01/2020", "valor": "1,5"}, {"data": "01/02/2020", "valor": ""}, {"data": "01/03/2020", "valor": "2"}]
    series, summary = parse_sgs_monthly(ok)
    assert list(series.index) == ["2020-01", "2020-03"] and summary["dropped_non_numeric"] == 1
    with pytest.raises(DataValidationError, match="not monthly"):
        parse_sgs_monthly([{"data": "01/01/2020", "valor": "1"}, {"data": "02/01/2020", "valor": "2"}])
    calls = []
    def get(url, timeout):
        calls.append(url); return json.dumps(ok).encode()
    store = DataStore(tmp_path)
    fetch_sgs("housing_credit_balance", store, http_get=get)
    _, meta = fetch_sgs("housing_credit_balance", store, http_get=get)
    assert len(calls) == 1 and meta["served_from_cache"] and meta["dataset_id"] == "bcb_sgs_20612"


def test_read_monthly_csv_validations(tmp_path):
    good = tmp_path / "p.csv"
    pd.DataFrame({"period": ["2020-01", "2020-02"], "value": [100, 101]}).to_csv(good, index=False)
    assert list(read_monthly_csv(good)) == [100, 101]
    for name, frame in {"dup": {"period": ["2020-01", "2020-01"], "value": [1, 2]},
                        "badperiod": {"period": ["2020/01", "2020-02"], "value": [1, 2]},
                        "missing": {"period": ["2020-01", "2020-02"], "value": [1, None]}}.items():
        path = tmp_path / f"{name}.csv"
        pd.DataFrame(frame).to_csv(path, index=False)
        with pytest.raises(DataValidationError):
            read_monthly_csv(path)
