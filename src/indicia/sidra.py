"""Small, explicit client for selected public IBGE SIDRA tables."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from urllib.request import Request, urlopen

import pandas as pd

from .data import DataValidationError


SIDRA_TABLES = {
    "population_2022": {
        "table": "4709", "variable": "93", "year": "2022",
        "value_column": "population", "unit": "persons",
    },
    "gdp_2022": {
        "table": "5938", "variable": "37", "year": "2022",
        "value_column": "gdp_thousand_brl", "unit": "thousand BRL, current prices",
    },
}


def download_sidra(dataset: str, *, timeout: int = 90) -> tuple[pd.DataFrame, dict]:
    """Download one documented table-variable-period combination; no silent fallback."""
    if dataset not in SIDRA_TABLES:
        raise DataValidationError(f"Unknown curated SIDRA dataset: {dataset}")
    spec = SIDRA_TABLES[dataset]
    url = (f"https://apisidra.ibge.gov.br/values/t/{spec['table']}/n6/all/"
           f"v/{spec['variable']}/p/{spec['year']}")
    request = Request(url, headers={"User-Agent": "INDICIA/0.2 (research reproducibility)"})
    with urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, list) or len(payload) < 2:
        raise DataValidationError(f"SIDRA returned no observations for {dataset}")
    rows = []
    for item in payload[1:]:
        code = str(item.get("D1C", "")).strip()
        raw_value = str(item.get("V", "")).strip()
        if raw_value in {"", "-", "...", "..", "X"}:
            continue
        try:
            value = float(raw_value.replace(",", "."))
        except ValueError as exc:
            raise DataValidationError(f"Unexpected SIDRA value {raw_value!r} for code {code}") from exc
        rows.append({"municipality_code": code, "municipality_name": item.get("D1N", ""),
                     spec["value_column"]: value, "reference_year": int(spec["year"])})
    frame = pd.DataFrame(rows)
    if frame.empty:
        raise DataValidationError(f"SIDRA returned no usable numeric observations for {dataset}")
    metadata = {
        "dataset_id": f"ibge_sidra_{dataset}", "institution": "IBGE",
        "name": "População residente municipal" if dataset == "population_2022" else "PIB municipal a preços correntes",
        "source_url": url, "table": spec["table"], "variable": spec["variable"],
        "reference_year": int(spec["year"]), "temporal_coverage": spec["year"],
        "territorial_coverage": "Brasil; municípios", "observation_unit": "município",
        "acquisition_date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "version": f"SIDRA tabela {spec['table']} variável {spec['variable']} período {spec['year']}",
        "file_identifier": f"SIDRA:{spec['table']}:{spec['variable']}:{spec['year']}",
        "value_column": spec["value_column"], "unit": spec["unit"],
        "known_limitations": ["Valores não numéricos do SIDRA são excluídos da extração."],
        "access_conditions": "Consulta pública; citar IBGE e a tabela SIDRA utilizada.",
        "records_received": int(len(frame)),
    }
    return frame, metadata
