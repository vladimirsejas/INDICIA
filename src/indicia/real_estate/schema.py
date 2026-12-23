"""Esquema e auditoria de anúncios/transações imobiliárias fornecidos pelo usuário."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..data import DataValidationError, normalize_municipality_codes

REQUIRED = {"municipality_code", "period", "price_brl", "area_m2"}
OPTIONAL = {"bedrooms", "property_type", "operation"}
OPERATIONS = {"sale", "rent"}
PERIOD_PATTERN = r"[0-9]{4}-(0[1-9]|1[0-2])"


def validate_listings(frame: pd.DataFrame, *, operation: str = "sale") -> tuple[pd.DataFrame, dict[str, Any]]:
    """Valida colunas, código IBGE, período AAAA-MM; exclui e CONTA registros inválidos."""
    missing = sorted(REQUIRED - set(frame.columns))
    if missing:
        raise DataValidationError(f"Missing required columns: {missing}")
    if operation not in OPERATIONS:
        raise DataValidationError("operation must be 'sale' or 'rent'")
    data = frame.copy()
    data, _ = normalize_municipality_codes(data, "municipality_code")
    data["period"] = data["period"].astype("string").str.strip()
    if "operation" in data:
        before = len(data)
        data = data[data["operation"].astype("string").str.lower() == operation]
        wrong_operation = before - len(data)
    else:
        wrong_operation = 0
    audit: dict[str, Any] = {"input_rows": int(len(frame)), "operation": operation,
                             "excluded_other_operation": int(wrong_operation)}
    bad_period = ~data["period"].str.fullmatch(PERIOD_PATTERN, na=False)
    price = pd.to_numeric(data["price_brl"], errors="coerce").replace([np.inf, -np.inf], np.nan)
    area = pd.to_numeric(data["area_m2"], errors="coerce").replace([np.inf, -np.inf], np.nan)
    bad_value = price.isna() | area.isna()
    non_positive = ~bad_value & ((price <= 0) | (area <= 0))
    audit.update(excluded_bad_period=int(bad_period.sum()),
                 excluded_missing_or_non_numeric=int((bad_value & ~bad_period).sum()),
                 excluded_non_positive=int((non_positive & ~bad_period).sum()))
    ok = ~bad_period & ~bad_value & ~non_positive
    data = data[ok].copy()
    data["price_brl"], data["area_m2"] = price[ok], area[ok]
    data["ppm2_brl"] = data["price_brl"] / data["area_m2"]
    audit["analysed_rows"] = int(len(data))
    if data.empty:
        raise DataValidationError("No valid listings after validation.")
    return data.reset_index(drop=True), audit
