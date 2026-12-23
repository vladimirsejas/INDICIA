"""Scenario execution and output validation."""
import math
from collections.abc import Mapping, Sequence
from .models import AnalysisScenario, ScenarioResult

class ScenarioExecutionError(RuntimeError):
    """Raised when scenario execution or validation fails."""

def run_scenario(scenario: AnalysisScenario) -> ScenarioResult:
    if not isinstance(scenario.scenario_id, str) or not scenario.scenario_id.strip():
        raise ScenarioExecutionError("scenario_id must be a non-empty string")
    if not isinstance(scenario.method, str) or not scenario.method.strip():
        raise ScenarioExecutionError("method must be a non-empty string")
    try:
        raw = scenario.run()
    except Exception as exc:
        raise ScenarioExecutionError(f"Scenario {scenario.scenario_id!r} failed: {exc}") from exc
    if not isinstance(raw, Mapping):
        raise ScenarioExecutionError("run() must return a mapping of unit IDs to estimates")
    estimates = {}
    for unit, value in raw.items():
        if not isinstance(unit, str) or not unit.strip():
            raise ScenarioExecutionError("unit_id values must be non-empty strings")
        if unit in estimates:
            raise ScenarioExecutionError(f"Duplicate unit_id after normalization: {unit!r}")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ScenarioExecutionError(f"Estimate for {unit!r} must be finite and numeric")
        estimates[unit] = float(value)
    if not estimates:
        raise ScenarioExecutionError("Scenario returned no estimates")
    return ScenarioResult(scenario.scenario_id, scenario.method, estimates,
                          dict(scenario.parameters), scenario.data_source,
                          scenario.geography, scenario.description)

def run_scenarios(scenarios: Sequence[AnalysisScenario]) -> list[ScenarioResult]:
    if not scenarios:
        raise ValueError("At least one scenario is required")
    ids = [s.scenario_id for s in scenarios]
    if len(ids) != len(set(ids)):
        raise ValueError("scenario_id values must be unique")
    return [run_scenario(s) for s in scenarios]
