import pytest
from indicia.comparison import compare_scenarios
from indicia.models import ScenarioResult
from indicia.validation import audit_results

def result(sid, values, source="v1", geography="municipal"):
    return ScenarioResult(sid, "method", values, data_source=source, geography=geography)

def test_comparison_reports_range_without_pooled_summary():
    output = compare_scenarios([result("a", {"x": 2, "y": 3}), result("b", {"x": 5, "y": 1})])
    assert output["unit_universe_comparable"]
    assert output["rows"][0]["range"] == 3
    assert "mean" not in output["rows"][0]
    assert "population_sd" not in output["rows"][0]

def test_comparison_flags_different_universes():
    output = compare_scenarios([result("a", {"x": 1, "y": 2}), result("b", {"x": 1, "z": 2})])
    assert not output["unit_universe_comparable"]
    assert output["units_missing_from_some_scenarios"] == ["y", "z"]

def test_baseline_changes_are_explicit():
    output = compare_scenarios(
        [result("baseline", {"x": 2}), result("alternative", {"x": 5})],
        baseline_scenario_id="baseline",
    )
    assert output["baseline_scenario_id"] == "baseline"
    assert output["rows"][0]["absolute_change_from_baseline"] == {"baseline": 0.0, "alternative": 3.0}

def test_unknown_baseline_is_rejected():
    with pytest.raises(ValueError, match="baseline_scenario_id"):
        compare_scenarios([result("a", {"x": 1})], baseline_scenario_id="missing")

@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), True, "7"])
def test_comparison_rejects_invalid_estimates(bad_value):
    with pytest.raises(ValueError, match="finite and numeric"):
        compare_scenarios([result("bad", {"x": bad_value})])

def test_audit_warns_when_metadata_missing():
    output = audit_results([result("a", {"x": 1}, None, None)])
    assert output["status"] == "warning"
    assert len(output["warnings"]) == 2
