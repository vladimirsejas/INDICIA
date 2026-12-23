"""Séries mensais: leitura de índice informado pelo usuário e junção explícita, sem preencher lacunas."""
from __future__ import annotations

import re

import pandas as pd

from ..data import DataValidationError, read_dataset


def read_monthly_csv(path, *, value_column: str = "value") -> pd.Series:
    """CSV com colunas period (AAAA-MM) e a coluna de valor. Duplicidades e meses inválidos são recusados."""
    frame = read_dataset(path)
    if not {"period", value_column} <= set(frame.columns):
        raise DataValidationError(f"CSV must have columns period and {value_column}.")
    period = frame["period"].astype("string").str.strip()
    if not period.str.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", na=False).all():
        raise DataValidationError("period must be YYYY-MM for every row.")
    if period.duplicated().any():
        raise DataValidationError("Duplicate periods are not accepted.")
    values = pd.to_numeric(frame[value_column], errors="coerce")
    if values.isna().any() or (values <= 0).any():
        raise DataValidationError("Values must be numeric and positive; missing values are not filled.")
    return pd.Series(values.to_numpy(float), index=period.to_numpy(str)).sort_index()


def month_gaps(series: pd.Series) -> list[str]:
    idx = [int(p[:4]) * 12 + int(p[5:]) - 1 for p in series.index]
    full = range(idx[0], idx[-1] + 1)
    present = set(idx)
    return [f"{m // 12}-{m % 12 + 1:02d}" for m in full if m not in present]


def merge_monthly(series: dict[str, pd.Series]) -> tuple[pd.DataFrame, dict]:
    """Interseção real dos períodos; relata a cobertura de cada série e as lacunas internas."""
    if len(series) < 2:
        raise DataValidationError("At least two series are required.")
    for name, s in series.items():
        if not all(re.fullmatch(r"[0-9]{4}-[0-9]{2}", str(p)) for p in s.index):
            raise DataValidationError(f"Series {name} is not monthly (YYYY-MM).")
    merged = pd.concat(series, axis=1, join="inner")
    if merged.empty:
        raise DataValidationError("Series have no common period.")
    gaps = {name: month_gaps(merged[name].dropna()) for name in merged.columns}
    coverage = {name: {"first": s.index[0], "last": s.index[-1], "n": int(len(s))} for name, s in series.items()}
    audit = {"common_first": merged.index[0], "common_last": merged.index[-1], "common_n": int(len(merged)),
             "coverage": coverage, "internal_gaps": gaps}
    if any(gaps.values()):
        raise DataValidationError(f"Common period has internal gaps (not filled silently): "
                                  f"{ {k: v[:3] for k, v in gaps.items() if v} }")
    return merged, audit
