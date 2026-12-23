import pandas as pd
import pytest

from indicia.data import (
    DataValidationError, audit_frame, merge_explicit, normalize_municipality_codes,
    validate_schema,
)


def test_schema_rejects_missing_columns():
    with pytest.raises(DataValidationError, match="Missing required"):
        validate_schema(pd.DataFrame({"x": [1]}), required_columns={"x", "y"})


def test_schema_rejects_wrong_numeric_type():
    with pytest.raises(DataValidationError, match="must be numeric"):
        validate_schema(pd.DataFrame({"value": ["1"]}), required_columns={"value"},
                        numeric_columns={"value"})


def test_municipality_code_is_strict_and_does_not_pad():
    good, _ = normalize_municipality_codes(
        pd.DataFrame({"municipality_code": ["3550308"]}), "municipality_code"
    )
    assert good.loc[0, "municipality_code"] == "3550308"
    with pytest.raises(DataValidationError, match="exactly 7 digits"):
        normalize_municipality_codes(
            pd.DataFrame({"municipality_code": ["350000"]}), "municipality_code"
        )


def test_audit_reports_duplicates_and_missing_values():
    result = audit_frame(pd.DataFrame({"id": [1, 1, 2], "x": [1, None, 3]}), key_columns=["id"])
    assert result["duplicate_key_rows"] == 2
    assert result["missing_by_column"]["x"] == 1


def test_join_requires_explicit_keys_and_reports_unmatched():
    left = pd.DataFrame({"municipality_code": ["3550308"], "a": [1]})
    right = pd.DataFrame({"municipality_code": ["3509502"], "b": [2]})
    with pytest.raises(DataValidationError, match="unmatched"):
        merge_explicit(left, right, on=["municipality_code"])
    merged, audit = merge_explicit(left, right, on=["municipality_code"],
                                   require_all_matches=False, how="outer")
    assert len(merged) == 2
    assert audit.details["distinct_key_match_counts"]["left_only"] == 1


def test_join_rejects_duplicate_keys():
    left = pd.DataFrame({"id": [1, 1], "x": [1, 2]})
    right = pd.DataFrame({"id": [1], "y": [3]})
    with pytest.raises(DataValidationError, match="duplicate"):
        merge_explicit(left, right, on=["id"])


def test_read_dataset_supports_csv_and_parquet(tmp_path):
    from indicia.data import read_dataset

    frame = pd.DataFrame({"municipality_code": ["3550308"], "value": [10.5]})
    csv_path = tmp_path / "sample.csv"
    parquet_path = tmp_path / "sample.parquet"
    frame.to_csv(csv_path, index=False)
    frame.to_parquet(parquet_path, index=False)
    assert read_dataset(csv_path).loc[0, "municipality_code"] == "3550308"
    assert read_dataset(parquet_path).loc[0, "value"] == 10.5
