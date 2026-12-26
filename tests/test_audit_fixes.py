import numpy as np
import pandas as pd
import pytest

from indicia.catalog import write_catalog
from indicia.data import DataValidationError, merge_explicit, normalize_municipality_codes, validate_schema
from indicia.research import build_research_report, run_ols_scenarios


def test_one_to_many_join_accepts_duplicates_only_on_the_many_side():
    left = pd.DataFrame({"k": ["a"], "x": [1]})
    right = pd.DataFrame({"k": ["a", "a"], "y": [1, 2]})
    merged, _ = merge_explicit(left, right, on=["k"], validate="one_to_many")
    assert len(merged) == 2
    with pytest.raises(DataValidationError, match="left dataset has duplicate"):
        merge_explicit(right.rename(columns={"y": "x"}), right, on=["k"], validate="one_to_many")


def test_many_to_one_join_accepts_duplicates_on_left():
    left = pd.DataFrame({"k": ["a", "a"], "x": [1, 2]})
    right = pd.DataFrame({"k": ["a"], "y": [3]})
    assert len(merge_explicit(left, right, on=["k"], validate="many_to_one")[0]) == 2


def test_schema_rejects_infinite_and_boolean_numeric_columns():
    with pytest.raises(DataValidationError, match="infinite"):
        validate_schema(pd.DataFrame({"v": [1.0, np.inf]}), required_columns={"v"}, numeric_columns={"v"})
    with pytest.raises(DataValidationError, match="numeric"):
        validate_schema(pd.DataFrame({"v": [True, False]}), required_columns={"v"}, numeric_columns={"v"})


@pytest.mark.parametrize("code", ["0000000", "٣٥٥٠٣٠٨", "9900000", "3550308.0"])
def test_municipality_code_rejects_fake_or_non_ascii_codes(code):
    with pytest.raises(DataValidationError):
        normalize_municipality_codes(pd.DataFrame({"municipality_code": [code]}), "municipality_code")


def test_municipality_code_message_counts_missing_values():
    with pytest.raises(DataValidationError, match="missing values: 1"):
        normalize_municipality_codes(pd.DataFrame({"municipality_code": ["3550308", None]}), "municipality_code")


def test_empty_catalog_is_not_replaced_by_default(tmp_path):
    import json
    path = write_catalog(tmp_path / "c.json", [])
    assert json.loads(path.read_text(encoding="utf-8")) == []


def _frame(n=200, seed=0):
    rng = np.random.default_rng(seed)
    pop = np.exp(rng.normal(9, 1.3, n))
    gdp = np.exp(rng.normal(12, 1.0, n))           # PIB total independente da população
    return pd.DataFrame({"population": pop, "gdp_per_capita_brl": gdp * 1000 / pop})


def test_mechanical_slope_is_separated_from_total_gdp_elasticity():
    result = run_ols_scenarios(_frame(2000))["scenarios"]["all_municipalities"]
    assert result["slope_log_population"] == pytest.approx(-1.0, abs=0.1)
    assert result["elasticity_gdp_total_on_population"] == pytest.approx(0.0, abs=0.1)
    assert result["elasticity_gdp_total_on_population"] == pytest.approx(result["slope_log_population"] + 1)


def test_ols_handles_zero_population_and_counts_exclusions():
    frame = _frame(100)
    frame.loc[0, "population"] = 0.0
    frame.loc[0, "gdp_per_capita_brl"] = np.inf
    frame.loc[1, "gdp_per_capita_brl"] = np.nan
    frame.loc[2, "gdp_per_capita_brl"] = -5.0
    analysis = run_ols_scenarios(frame)
    assert analysis["exclusions"] == {"input_rows": 100, "excluded_missing_or_non_finite": 2,
                                      "excluded_non_positive": 1, "analysed_rows": 97}


def test_same_file_name_in_two_folders_keeps_both_hashes(tmp_path):
    for folder, text in (("a", "1"), ("b", "2")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "f.csv").write_text(text)
    report = build_research_report(
        analysis=run_ols_scenarios(_frame()), source_metadata=[], transformations=[],
        input_paths=[tmp_path / "a" / "f.csv", tmp_path / "b" / "f.csv"])
    assert len(report["provenance"]["input_fingerprints"]) == 2


def test_fingerprint_does_not_depend_on_python_version(monkeypatch):
    import platform
    from indicia.provenance import create_manifest
    first = create_manifest(scenario_metadata=[{"id": "a"}])
    monkeypatch.setattr(platform, "python_version", lambda: "3.10.0")
    second = create_manifest(scenario_metadata=[{"id": "a"}])
    assert first["content_fingerprint"] == second["content_fingerprint"]
    assert second["environment"]["python_version"] == "3.10.0"


def test_manifest_records_library_versions_outside_fingerprint(monkeypatch):
    from indicia import provenance

    first = provenance.create_manifest(scenario_metadata=[])
    assert {"numpy", "pandas", "statsmodels"} <= set(first["environment"]["libraries"])
    monkeypatch.setattr(provenance, "_library_versions", lambda: {"numpy": "0.0"})
    second = provenance.create_manifest(scenario_metadata=[])
    assert second["content_fingerprint"] == first["content_fingerprint"]
