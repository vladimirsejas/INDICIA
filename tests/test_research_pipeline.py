import json

import pandas as pd
import pytest

from indicia.research import run_ols_scenarios, build_research_report, save_report


def sample_frame():
    rows = []
    for i in range(1, 81):
        population = i * 1000
        per_capita = 12000 + (i * 175) + ((i % 7) * 80)
        rows.append({"population": population, "gdp_per_capita_brl": per_capita})
    return pd.DataFrame(rows)


def test_ols_scenarios_are_reproducible_and_have_expected_fields():
    data = sample_frame()
    first = run_ols_scenarios(data)
    second = run_ols_scenarios(data)
    assert first["scenarios"] == second["scenarios"]
    assert first["scenarios"]["all_municipalities"]["n"] == 80
    assert first["scenarios"]["excluding_top_1pct_population"]["n"] < 80
    assert "slope_difference_sensitivity_minus_full" in first["comparison"]


def test_ols_rejects_small_or_invalid_data():
    with pytest.raises(ValueError, match="30"):
        run_ols_scenarios(sample_frame().head(10))


def test_report_contains_fingerprints_and_calculated_results(tmp_path):
    data_path = tmp_path / "input.csv"
    sample_frame().to_csv(data_path, index=False)
    analysis = run_ols_scenarios(sample_frame())
    report = build_research_report(
        analysis=analysis, source_metadata=[{"dataset_id": "synthetic-test", "institution": "test",
                                             "source_url": "synthetic"}],
        transformations=[], input_paths=[data_path],
    )
    assert report["provenance"]["input_fingerprints"]["input.csv"]
    json_path, markdown_path = save_report(report, tmp_path / "out")
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["results"]["all_municipalities"]["n"] == 80
    assert "Limitações" in markdown_path.read_text(encoding="utf-8")


def test_package_version_matches_02_data_workflow():
    from indicia import __version__
    assert __version__ == "0.2.0"
