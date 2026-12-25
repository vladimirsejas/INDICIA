"""Explicit data ingestion, schema checks, key checks, and auditable joins."""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, asdict
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile, BadZipFile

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


_SUPPORTED = {".csv", ".tsv", ".parquet", ".pq", ".json", ".xlsx", ".zip"}
_DELIMITERS = {",": "vírgula", ";": "ponto e vírgula", "\t": "tabulação", "|": "barra vertical"}


def _csv_rows(text: str, delimiter: str, source: str) -> list[list[str]]:
    try:
        rows = [row for row in csv.reader(StringIO(text, newline=""), delimiter=delimiter, quotechar='"', strict=True)
                if row and any(cell.strip() for cell in row)]
    except csv.Error as exc:
        raise DataValidationError(f"CSV malformado em {source}: {exc}") from exc
    if not rows:
        raise DataValidationError(f"CSV vazio: {source}")
    width = len(rows[0])
    for line_number, row in enumerate(rows[1:], start=2):
        if len(row) != width:
            raise DataValidationError(
                f"Linha malformada em {source}, linha {line_number}: "
                f"esperados {width} campos conforme o cabeçalho, encontrados {len(row)}. "
                "Nenhum campo foi descartado."
            )
    return rows


def _detect_delimiter(text: str, source: str, requested: str | None) -> tuple[str, list[list[str]]]:
    if requested is not None:
        if requested not in _DELIMITERS:
            raise DataValidationError("Separador inválido. Use vírgula, ponto e vírgula, tabulação ou barra vertical.")
        return requested, _csv_rows(text, requested, source)
    header_candidates = []
    first_line = next((line for line in text.splitlines() if line.strip()), "")
    for delimiter in _DELIMITERS:
        try:
            header = next(csv.reader([first_line], delimiter=delimiter, quotechar='"', strict=True))
            if len(header) > 1:
                header_candidates.append(delimiter)
        except csv.Error:
            continue
    candidates: list[tuple[str, list[list[str]]]] = []
    malformed: list[tuple[str, DataValidationError]] = []
    for delimiter in header_candidates:
        try:
            candidates.append((delimiter, _csv_rows(text, delimiter, source)))
        except DataValidationError as exc:
            malformed.append((delimiter, exc))
    if len(candidates) == 1 and not malformed:
        return candidates[0]
    if not candidates and len(malformed) == 1:
        raise malformed[0][1]
    if len(candidates) == 1 and malformed:
        return candidates[0]
    if not candidates and not header_candidates:
        return ",", _csv_rows(text, ",", source)
    if not candidates:
        raise DataValidationError(
            f"Não foi possível detectar um separador consistente em {source}. "
            "Informe --separador explicitamente."
        )
    names = ", ".join(_DELIMITERS[item[0]] for item in candidates)
    raise DataValidationError(
        f"Separador ambíguo em {source} ({names}). Informe --separador explicitamente."
    )


def _numeric_column(values: pd.Series, decimal: str) -> pd.Series | None:
    present = values.dropna().astype(str).str.strip()
    if present.empty:
        return None
    # A leading zero in an integer-like token is a strong identifier signal.
    if present.str.fullmatch(r"[+-]?0[0-9]+").any():
        return None
    if decimal == ",":
        pattern = re.compile(r"^[+-]?(?:(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?|,\d+)$")
        normalized = present.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    else:
        pattern = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$")
        normalized = present
    if not present.map(lambda value: bool(pattern.fullmatch(value))).all():
        return None
    # Keep whole-number columns as nullable Int64 instead of converting
    # every numeric column to Float64. This also preserves thousands-normalized
    # values such as 201.418 -> 201418 when decimal=",".
    integer_tokens = normalized.str.fullmatch(r"[+-]?\d+")
    if bool(integer_tokens.all()):
        integer_values = [int(value) for value in normalized]
        limits = (-2**63, 2**63 - 1)
        if all(limits[0] <= value <= limits[1] for value in integer_values):
            result = pd.Series(pd.array([pd.NA] * len(values), dtype="Int64"), index=values.index)
            result.loc[present.index] = integer_values
            return result

    converted = pd.to_numeric(normalized, errors="coerce")
    if converted.isna().any():
        return None
    result = pd.Series(pd.NA, index=values.index, dtype="Float64")
    result.loc[present.index] = converted.to_numpy()
    return result


def _parse_csv(data: bytes, source: str, separator: str | None,
               decimal: str | None) -> tuple[pd.DataFrame, str, str, str]:
    if decimal not in (None, ",", "."):
        raise DataValidationError("Decimal inválido. Use vírgula ou ponto.")
    encodings = ["utf-8-sig", "cp1252"]
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16", *encodings]
    last_error = None
    for encoding in dict.fromkeys(encodings):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError as exc:
            last_error = exc
    else:
        raise DataValidationError(f"Não foi possível identificar a codificação CSV: {source}") from last_error
    delimiter, rows = _detect_delimiter(text, source, separator)
    frame = pd.read_csv(StringIO(text), sep=delimiter, index_col=False, dtype="string",
                        keep_default_na=False, on_bad_lines="error")
    used_decimal = decimal or ("," if delimiter == ";" else ".")
    # Decimal/thousands normalization is applied only to columns whose every
    # non-empty value follows the selected numeric convention.
    frame = frame.replace("", pd.NA)
    for column in frame.columns:
        # Identifier-like names stay textual even when their current values look numeric.
        if re.search(r"(^id$|(^|[_\s])(id|codigo|code|cod)([_\s]|$)|(_id|_code|_codigo)$)", str(column).lower()):
            continue
        converted = _numeric_column(frame[column], used_decimal)
        if converted is not None:
            frame[column] = converted
    return frame, encoding, delimiter, used_decimal


def _read_bytes(data: bytes, suffix: str, *, source: str,
                separator: str | None = None, decimal: str | None = None
                ) -> tuple[pd.DataFrame, str, str | None, str | None]:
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
                return _read_bytes(archive.read(member), Path(member.filename).suffix, source=member.filename,
                                   separator=separator, decimal=decimal)
        except BadZipFile as exc:
            raise DataValidationError("Arquivo ZIP inválido.") from exc
    if suffix in {".csv", ".tsv"}:
        requested_separator = separator or ("\t" if suffix == ".tsv" else None)
        frame, encoding, delimiter, used_decimal = _parse_csv(data, source, requested_separator, decimal)
        return frame, encoding, delimiter, used_decimal
    if suffix in {".parquet", ".pq"}:
        return pd.read_parquet(BytesIO(data)), "não aplicável (binário)", None, None
    if suffix == ".json":
        try:
            return pd.read_json(BytesIO(data)), "UTF-8 (JSON)", None, None
        except ValueError:
            try:
                value = json.loads(data.decode("utf-8-sig"))
                if isinstance(value, dict):
                    value = value.get("data", value.get("value", value))
                if not isinstance(value, list):
                    raise ValueError("JSON não contém uma lista de registros.")
                return pd.DataFrame(value), "UTF-8 (JSON)", None, None
            except (UnicodeDecodeError, ValueError, TypeError) as exc:
                raise DataValidationError(f"JSON inválido ou sem registros: {source}") from exc
    if suffix == ".xlsx":
        return pd.read_excel(BytesIO(data), engine="openpyxl"), "não aplicável (planilha)", None, None
    raise DataValidationError(f"Formato não suportado: {suffix}. Use CSV, Parquet, JSON, XLSX ou ZIP.")


def read_dataset_with_metadata(path: str | Path, *, separator: str | None = None,
                               decimal: str | None = None) -> tuple[pd.DataFrame, dict[str, Any]]:
    source = Path(path)
    if not source.is_file():
        raise DataValidationError(f"Arquivo não encontrado: {source}")
    suffix = source.suffix.lower()
    if suffix not in _SUPPORTED:
        raise DataValidationError(f"Formato não suportado: {suffix}. Use CSV, Parquet, JSON, XLSX ou ZIP.")
    frame, encoding, delimiter, used_decimal = _read_bytes(
        source.read_bytes(), suffix, source=str(source), separator=separator, decimal=decimal)
    sidecar = source.with_suffix(source.suffix + ".origem.json")
    if suffix in {".parquet", ".pq"} and sidecar.is_file():
        try:
            provenance = json.loads(sidecar.read_text(encoding="utf-8"))
            delimiter = separator or provenance.get("separador")
            used_decimal = decimal or provenance.get("decimal")
        except (OSError, json.JSONDecodeError):
            pass
    return frame, {"encoding": encoding, "format": suffix.lstrip("."),
                   "separator": delimiter, "decimal": used_decimal}


def read_dataset(path: str | Path, *, separator: str | None = None,
                 decimal: str | None = None) -> pd.DataFrame:
    """Read CSV, Parquet, JSON, XLSX or a ZIP containing one supported data file."""
    return read_dataset_with_metadata(path, separator=separator, decimal=decimal)[0]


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
        raise DataValidationError(f"Colunas-chave não encontradas: {absent}")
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
