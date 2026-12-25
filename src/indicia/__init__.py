"""INDICIA: independent scientific data, investigation, and evidence platform."""

__version__ = "0.2.0"

from .catalog import DatasetRecord, default_catalog, write_catalog
from .comparison import compare_scenarios
from .data import (
    DataValidationError, audit_frame, merge_explicit, normalize_municipality_codes,
    read_dataset, validate_schema,
)
from .decisions import ThresholdRule, TopKRule, evaluate_decision_stability
from .models import AnalysisScenario, ScenarioResult
from .reporting import report_to_json, report_to_markdown
from .research import build_research_report, run_ols_scenarios, save_report
from .scenarios import run_scenario, run_scenarios
from .validation import audit_results
from .sources import DataStore, SidraQuery, fetch_sidra, read_local_source
from .discovery import residual_scenarios, robust_outliers
from .scan import association_scan
from .package import build_reproducibility_package
from .study import run_study
from .manuscript import render_manuscript_support, readiness_checks
from .connectors import BcbSgsConnector, Connector, ConnectorResult, IpeadataConnector, SidraConnector
from .acquisition import (
    AcquisitionError, DownloadIntegrityError, DownloadManager,
    DownloadReceipt, DownloadRequest,
)

__all__ = [
    "AnalysisScenario", "ScenarioResult", "TopKRule", "ThresholdRule",
    "run_scenario", "run_scenarios", "compare_scenarios",
    "evaluate_decision_stability", "audit_results", "report_to_json",
    "report_to_markdown", "DatasetRecord", "default_catalog", "write_catalog",
    "DataValidationError", "read_dataset", "validate_schema", "audit_frame",
    "normalize_municipality_codes", "merge_explicit", "run_ols_scenarios",
    "build_research_report", "save_report", "DataStore", "SidraQuery", "fetch_sidra",
    "read_local_source", "residual_scenarios", "robust_outliers",
    "AcquisitionError", "DownloadIntegrityError", "DownloadManager",
    "DownloadReceipt", "DownloadRequest", "Connector", "ConnectorResult", "SidraConnector", "BcbSgsConnector", "IpeadataConnector",
    "render_manuscript_support", "readiness_checks", "build_reproducibility_package", "run_study", "association_scan",
]