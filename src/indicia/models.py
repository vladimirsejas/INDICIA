"""Core structures for scenario-based analyses."""
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping
@dataclass(frozen=True)
class AnalysisScenario:
    """Pre-specified scenario whose run() returns {unit_id: numeric estimate}."""
    scenario_id: str
    method: str
    run: Callable[[], Mapping[str,float]]
    parameters: Mapping[str,Any] = field(default_factory=dict)
    data_source: str | None = None
    geography: str | None = None
    description: str = ""
@dataclass(frozen=True)
class ScenarioResult:
    """Validated result from one scenario."""
    scenario_id: str
    method: str
    estimates: Mapping[str,float]
    parameters: Mapping[str,Any] = field(default_factory=dict)
    data_source: str | None = None
    geography: str | None = None
    description: str = ""
