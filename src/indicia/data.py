"""Explicit data ingestion, schema checks, key checks, and auditable joins."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import pandas as pd


class DataValidationError(ValueError):
    """Raised when a dataset cannot safely enter the analysis pipeline."""


@dataclass(frozen=True)
class Transformation:
    operation: str
    input_rows: int
    output_rows: int
    details: dict[str, Any]


def read_dataset(path: str | Path) -> pd.DataFrame:
    source = Path(path)
    suffix = source.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(source, dtype={"municipality_code": "string"})
    if suffix in {".parquet", ".pq"}:
        return pd.read_parquet(source)
    raise DataValidationError(f"Unsupported format: {suffix}. Use CSV or Parquet.")


def validate_schema(frame: pd.DataFrame, *, required_columns: set[str],
                    numeric_columns: set[str] | None = None) -> dict[str, Any]:
    missing = sorted(required_columns - set(frame.columns))
    if missing:
        raise DataValidationError(f"Missing required columns: {missing}")
    numeric_columns = numeric_columns or set()
    invalid = [column for column in numeric_columns
               if column in frame and not pd.api.types.is_numeric_dtype(frame[column])]
    if invalid:
        raise DataValidationError(f"Columns must be numeric: {sorted(invalid)}")
    return {"rows": int(len(frame)), "columns": list(frame.columns), "validated": True}


def normalize_municipality_codes(frame: pd.DataFrame, column: str) -> tuple[pd.DataFrame, Transformation]:
    if column not in frame:
        raise DataValidationError(f"Municipality key not found: {column}")
    result = frame.copy()
    values = result[column].astype("string").str.strip()
    valid = values.str.fullmatch(r"\d{7}", na=False)
    if not bool(valid.all()):
        examples = values[~valid].dropna().head(5).tolist()
        raise DataValidationError(
            f"Municipality codes must contain exactly 7 digits; invalid examples: {examples}"
        )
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
        if frame.duplicated(on).any() and validate in {"one_to_one", "one_to_many", "many_to_one"}:
            raise DataValidationError(f"{side} dataset has duplicate join keys: {on}")

    # Audit distinct keys independently of the requested join type. An inner
    # join otherwise discards unmatched keys before they can be counted.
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
