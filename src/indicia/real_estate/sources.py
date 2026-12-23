"""IPCA (número-índice) do SIDRA, para deflacionar preços. Imóveis: o usuário informa o arquivo."""
from __future__ import annotations

import json
from typing import Callable

import pandas as pd

from ..data import DataValidationError
from ..sources import DataStore, _http_get

IPCA_TABLE, IPCA_VARIABLE = "1737", "2266"
IPCA_URL = f"https://apisidra.ibge.gov.br/values/t/{IPCA_TABLE}/n1/all/v/{IPCA_VARIABLE}/p/all"


def parse_ipca(payload) -> pd.Series:
    if not isinstance(payload, list) or len(payload) < 13 or not isinstance(payload[0], dict):
        raise DataValidationError("IPCA payload is empty or malformed.")
    header = payload[0]
    month_col = next((k for k, v in header.items() if k.startswith("D") and k.endswith("C")
                      and str(v).lower().startswith("mês")), None)
    var_col = next((k for k, v in header.items() if k.startswith("D") and k.endswith("C")
                    and str(v).lower().startswith("vari")), None)
    if month_col is None:
        raise DataValidationError("IPCA header has no month column.")
    values = {}
    for item in payload[1:]:
        if var_col and str(item.get(var_col, "")).strip() != IPCA_VARIABLE:
            raise DataValidationError("IPCA payload has another variable.")
        code = str(item[month_col]).strip()
        if len(code) != 6 or not code.isdigit():
            raise DataValidationError(f"Unexpected month code: {code}")
        try:
            values[f"{code[:4]}-{code[4:]}"] = float(str(item["V"]).replace(",", "."))
        except ValueError:
            continue  # símbolo de ausência
    series = pd.Series(values, dtype="float64").sort_index()
    if series.empty or (series <= 0).any():
        raise DataValidationError("IPCA series is empty or non-positive.")
    return series


def fetch_ipca(store: DataStore, http_get: Callable[[str, int], bytes] = _http_get) -> tuple[pd.Series, dict]:
    cached = store.get("sidra_ipca_index", url=IPCA_URL, params={"table": IPCA_TABLE, "variable": IPCA_VARIABLE},
                       fetcher=lambda: http_get(IPCA_URL, 90))
    series = parse_ipca(json.loads(cached.path.read_text(encoding="utf-8")))
    return series, {"dataset_id": "ibge_sidra_ipca_index", "institution": "IBGE", "source_url": IPCA_URL,
                    "table": IPCA_TABLE, "variable": IPCA_VARIABLE, "file_sha256": cached.sha256,
                    "acquisition_date_utc": cached.acquired_at_utc, "served_from_cache": cached.from_cache,
                    "first_period": series.index[0], "last_period": series.index[-1]}
