import pytest
from indicia.models import AnalysisScenario
from indicia.scenarios import ScenarioExecutionError, run_scenario, run_scenarios

def test_valid_scenario_normalizes_numeric_estimates():
    result = run_scenario(AnalysisScenario("s1", "baseline", lambda: {"x": 1, "y": 2.5}))
    assert result.estimates == {"x": 1.0, "y": 2.5}

@pytest.mark.parametrize("value", [float("nan"), float("inf"), True, "3"])
def test_invalid_estimates_are_rejected(value):
    with pytest.raises(ScenarioExecutionError):
        run_scenario(AnalysisScenario("bad", "m", lambda: {"x": value}))

def test_empty_result_is_rejected():
    with pytest.raises(ScenarioExecutionError):
        run_scenario(AnalysisScenario("empty", "m", lambda: {}))

def test_duplicate_scenario_ids_are_rejected():
    scenario = AnalysisScenario("same", "m", lambda: {"x": 1})
    with pytest.raises(ValueError, match="unique"):
        run_scenarios([scenario, scenario])

def test_non_string_unit_id_is_rejected_instead_of_coerced():
    with pytest.raises(ScenarioExecutionError, match="unit_id"):
        run_scenario(AnalysisScenario("bad-id", "m", lambda: {1: 10}))

def test_whitespace_unit_id_is_rejected():
    with pytest.raises(ScenarioExecutionError, match="unit_id"):
        run_scenario(AnalysisScenario("bad-id", "m", lambda: {" ": 10}))
