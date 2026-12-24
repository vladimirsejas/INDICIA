"""Explicit data ingestion, schema checks, key checks, and auditable joins."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any
from io import BytesIO, StringIO
from zipfile import ZipFile, BadZipFile
import json

import numpy as np
import pandas as pd


IBGE_UF_CODES = {11, 12, 13, 14, 15, 16, 17, 21, 22, 23, 24, 25, 26, 27, 28, 29,
                 31, 32, 33, 35, 41, 42, 43, 50, 51, 52, 53}


class DataValidationError(ValueError):
    """Raised when a dataset cannot safely enter the analysis pipeline."""


@dataclass(frozen=True)
class Transformation:
    operation: str
    input_rows: int
    output_rows: int
    details: dict[str, Any]


_SUPPORTED = {".csv", ".parquet", ".pq", ".json", ".xlsx", ".zip"}


def _read_bytes(data: bytes, suffix: str, *, source: str) -> tuple[pd.DataFrame, str]:
    suffix = suffix.lower()
    if suffix == ".zip":
        try:
            with ZipFile(BytesIO(data)) as archive:
                members = [item for item in archive.infolist()
                           if not item.is_dir() and Path(item.filename).suffix.lower() in _SUPPORTED - {".zip"}]
                if len(members) != 1:
                    raise DataValidationError(
                        "ZIP deve conter exatamente um arquivo de dados suportado (CSV, Parquet, JSON ou XLSX).")
                member = members[0]
                if member.flag_bits & 0x1:
                    raise DataValidationError("ZIP criptografado não é suportado.")
                if member.file_size > 1_000_000_000:
                    raise DataValidationError("Arquivo dentro do ZIP excede o limite de 1 GB.")
                return _read_bytes(archive.read(member), Path(member.filename).suffix, source=member.filename)
        except BadZipFile as exc:
            raise DataValidationError("Arquivo ZIP inválido.") from exc
    if suffix == ".csv":
        encodings = []
        if data.startswith((b"\xef\xbb\xbf",)):
            encodings.append("utf-8-sig")
        elif data.startswith((b"\xff\xfe", b"\xfe\xff")):
            encodings.append("utf-16")
        encodings.extend(["utf-8-sig", "cp1252"])
        last_error = None
        for encoding in dict.fromkeys(encodings):
            try:
                text = data.decode(encoding)
                return pd.read_csv(StringIO(text), dtype={"municipality_code": "string"}), encoding
            except UnicodeDecodeError as exc:
                last_error = exc
        raise DataValidationError(f"Não foi possível identificar a codificação CSV: {source}") from last_error
    if suffix in {".parquet", ".pq"}:
        return pd.read_parquet(BytesIO(data)), "não aplicável (binário)"
    if suffix == ".json":
        try:
            return pd.read_json(BytesIO(data)), "UTF-8 (JSON)"
        except ValueError:
            try:
                value = json.loads(data.decode("utf-8-sig"))
                if isinstance(value, dict):
                    value = value.get("data", value.get("value", value))
                if not isinstance(value, list):
                    raise ValueError("JSON não contém uma lista de registros.")
                return pd.DataFrame(value), "UTF-8 (JSON)"
            except (UnicodeDecodeError, ValueError, TypeError) as exc:
                raise DataValidationError(f"JSON inválido ou sem registros: {source}") from exc
    if suffix == ".xlsx":
        return pd.read_excel(BytesIO(data), engine="openpyxl"), "não aplicável (planilha)"
    raise DataValidationError(f"Formato não suportado: {suffix}. Use CSV, Parquet, JSON, XLSX ou ZIP.")


def read_dataset_with_metadata(path: str | Path) -> tuple[pd.DataFrame, dict[str, str]]:
    source = Path(path)
    if not source.is_file():
        raise DataValidationError(f"Arquivo não encontrado: {source}")
    suffix = source.suffix.lower()
    if suffix not in _SUPPORTED:
        raise DataValidationError(f"Formato não suportado: {suffix}. Use CSV, Parquet, JSON, XLSX ou ZIP.")
    frame, encoding = _read_bytes(source.read_bytes(), suffix, source=str(source))
    return frame, {"encoding": encoding, "format": suffix.lstrip(".")}


def read_dataset(path: str | Path) -> pd.DataFrame:
    """Read CSV, Parquet, JSON, XLSX or a ZIP containing one supported data file."""
    return read_dataset_with_metadata(path)[0]


def validate_schema(frame: pd.DataFrame, *, required_columns: set[str],
                    numeric_columns: set[str] | None = None) -> dict[str, Any]:
    missing = sorted(required_columns - set(frame.columns))
    if missing:
        raise DataValidationError(f"Missing required columns: {missing}")
    numeric_columns = numeric_columns or set()
    invalid = [column for column in numeric_columns
               if column in frame and (pd.api.types.is_bool_dtype(frame[column])
                                       or not pd.api.types.is_numeric_dtype(frame[column]))]
    if invalid:
        raise DataValidationError(f"Columns must be numeric: {sorted(invalid)}")
    infinite = [column for column in numeric_columns
                if column in frame and bool(np.isinf(frame[column].astype("float64")).any())]
    if infinite:
        raise DataValidationError(f"Columns contain infinite values: {sorted(infinite)}")
    return {"rows": int(len(frame)), "columns": list(frame.columns), "validated": True}


def normalize_municipality_codes(frame: pd.DataFrame, column: str) -> tuple[pd.DataFrame, Transformation]:
    if column not in frame:
        raise DataValidationError(f"Municipality key not found: {column}")
    result = frame.copy()
    values = result[column].astype("string").str.strip()
    valid = values.str.fullmatch(r"[0-9]{7}", na=False)
    if not bool(valid.all()):
        missing = int(values.isna().sum())
        examples = values[~valid].dropna().head(5).tolist()
        raise DataValidationError(
            f"Municipality codes must contain exactly 7 digits (ASCII 0-9); "
            f"invalid examples: {examples}; missing values: {missing}"
        )
    if not bool(values.str[:2].astype(int).isin(IBGE_UF_CODES).all()):
        bad = values[~values.str[:2].astype(int).isin(IBGE_UF_CODES)].head(5).tolist()
        raise DataValidationError(f"Municipality codes with unknown UF prefix: {bad}")
    result[column] = values
    return result, Transformation(
        "validate_municipality_code", len(frame), len(result),
        {"column": column, "format": "7-digit IBGE municipality code", "coercion": "none"},
    )


def audit_frame(frame: pd.DataFrame, *, key_columns: list[str]) -> dict[str, Any]:
    absent = [key for key in key_columns if key not in frame]
    if absent:
        raise DataValidationError(f"Key columns not found: {absent}")
    duplicate_mask = frame.duplicated(subset=key_columns, keep=False)
    return {
        "rows": int(len(frame)),
        "duplicate_key_rows": int(duplicate_mask.sum()),
        "duplicate_key_examples": frame.loc[duplicate_mask, key_columns].head(5).to_dict("records"),
        "missing_by_column": {str(k): int(v) for k, v in frame.isna().sum().items()},
        "key_columns": key_columns,
    }


def merge_explicit(left: pd.DataFrame, right: pd.DataFrame, *, on: list[str],
                   how: str = "inner", validate: str = "one_to_one",
                   require_all_matches: bool = True) -> tuple[pd.DataFrame, Transformation]:
    if not on:
        raise DataValidationError("Join keys must be explicitly supplied.")
    if how not in {"inner", "left", "right", "outer"}:
        raise DataValidationError("Unsupported join type.")
    for frame, side in ((left, "left"), (right, "right")):
        absent = [key for key in on if key not in frame]
        if absent:
            raise DataValidationError(f"{side} dataset is missing join keys: {absent}")
        if frame[on].isna().any(axis=None):
            raise DataValidationError(f"{side} dataset contains missing join-key values: {on}")
        must_be_unique = {
            "one_to_one": {"left", "right"}, "1:1": {"left", "right"},
            "one_to_many": {"left"}, "1:m": {"left"},
            "many_to_one": {"right"}, "m:1": {"right"},
        }.get(validate, set())
        if side in must_be_unique and frame.duplicated(on).any():
            raise DataValidationError(f"{side} dataset has duplicate join keys: {on}")
    key_audit = left[on].drop_duplicates().merge(
        right[on].drop_duplicates(), on=on, how="outer", indicator=True
    )
    key_counts = key_audit["_merge"].value_counts().to_dict()
    unmatched = int(key_counts.get("left_only", 0) + key_counts.get("right_only", 0))
    if require_all_matches and unmatched:
        raise DataValidationError(
            f"Join has {unmatched} unmatched distinct keys "
            f"(left_only={key_counts.get('left_only', 0)}, "
            f"right_only={key_counts.get('right_only', 0)}); "
            "inspect keys or explicitly relax matching."
        )
    try:
        merged = left.merge(right, on=on, how=how, validate=validate,
                            indicator=True, suffixes=("_left", "_right"))
    except (pd.errors.MergeError, ValueError) as exc:
        raise DataValidationError(f"Join integrity check failed: {exc}") from exc
    row_counts = merged["_merge"].value_counts().to_dict()
    merged = merged.drop(columns="_merge")
    return merged, Transformation(
        "explicit_merge", len(left) + len(right), len(merged),
        {"keys": on, "how": how, "validate": validate,
         "distinct_key_match_counts": {str(k): int(v) for k, v in key_counts.items()},
         "joined_row_match_counts": {str(k): int(v) for k, v in row_counts.items()},
         "require_all_matches": require_all_matches},
    )


def transformations_to_dict(items: list[Transformation]) -> list[dict[str, Any]]:
    return [asdict(item) for item in items]
