"""INDICIA: Scientific Robustness Engine."""
from .comparison import compare_scenarios
from .decisions import ThresholdRule, TopKRule, evaluate_decision_stability
from .models import AnalysisScenario, ScenarioResult
from .reporting import report_to_json, report_to_markdown
from .scenarios import run_scenario, run_scenarios
from .validation import audit_results
__all__ = ["AnalysisScenario","ScenarioResult","TopKRule","ThresholdRule","run_scenario","run_scenarios","compare_scenarios","evaluate_decision_stability","audit_results","report_to_json","report_to_markdown"]
__version__ = "0.1.0"
