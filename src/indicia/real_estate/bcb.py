"""Séries do SGS do Banco Central (JSON), com cache, hash e checagem de periodicidade mensal."""
from __future__ import annotations

import json
from typing import Callable

import pandas as pd

from ..data import DataValidationError
from ..sources import DataStore, _http_get

SGS_SERIES = {
    "selic_monthly": {"code": 4390, "unit": "% ao mês (acumulada no mês)"},
    "ipca_monthly_change": {"code": 433, "unit": "% ao mês"},
    "housing_credit_balance": {"code": 20612, "unit": "milhões de R$ (saldo, PF, financiamento imobiliário total)"},
    "housing_credit_concessions": {"code": 20704, "unit": "milhões de R$ (concessões, PF, financiamento imobiliário total)"},
}


def sgs_url(code: int, start: str, end: str) -> str:
    return f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados?formato=json&dataInicial={start}&dataFinal={end}"


def parse_sgs_monthly(payload) -> tuple[pd.Series, dict]:
    if not isinstance(payload, list) or not payload:
        raise DataValidationError("SGS payload is empty.")
    values, dropped = {}, 0
    for item in payload:
        day, month, year = str(item["data"]).split("/")
        period = f"{year}-{month}"
        try:
            value = float(str(item["valor"]).replace(",", "."))
        except (ValueError, TypeError):
            dropped += 1
            continue
        if period in values:
            raise DataValidationError(f"Series is not monthly: more than one value in {period}.")
        values[period] = value
    if not values:
        raise DataValidationError("SGS series has no numeric values.")
    series = pd.Series(values, dtype="float64").sort_index()
    return series, {"records": len(payload), "dropped_non_numeric": dropped,
                    "first_period": series.index[0], "last_period": series.index[-1]}


def fetch_sgs(name: str, store: DataStore, *, start: str = "01/01/2013", end: str = "31/12/2026",
              http_get: Callable[[str, int], bytes] = _http_get) -> tuple[pd.Series, dict]:
    spec = SGS_SERIES[name]
    url = sgs_url(spec["code"], start, end)
    cached = store.get(f"bcb_sgs_{spec['code']}", url=url, params={"code": spec["code"], "start": start, "end": end},
                       fetcher=lambda: http_get(url, 90))
    series, summary = parse_sgs_monthly(json.loads(cached.path.read_text(encoding="utf-8")))
    meta = {"dataset_id": f"bcb_sgs_{spec['code']}", "institution": "Banco Central do Brasil", "name": name,
            "unit": spec["unit"], "source_url": url, "file_sha256": cached.sha256,
            "acquisition_date_utc": cached.acquired_at_utc, "served_from_cache": cached.from_cache, **summary}
    return series, meta
