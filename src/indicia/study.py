"""Um estudo de ponta a ponta: dados já integrados entram; análise, robustez, texto e pacote saem."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pandas as pd

from .discovery import robust_outliers
from .history import record
from .package import build_reproducibility_package
from .scan import association_scan
from .research import build_research_report, run_ols_scenarios, save_report


def run_study(frame: pd.DataFrame, *, id_column: str, source_metadata: list[dict[str, Any]],
              transformations: list[dict[str, Any]], input_paths: list[str | Path],
              output_dir: str | Path, k: int = 20, data_doi: str | None = None,
              code_url: str | None = None, scan: bool = False) -> dict[str, Any]:
    """Roda regressão, descoberta robusta, relatório, texto de apoio e pacote zip."""
    out = Path(output_dir)
    analysis = run_ols_scenarios(frame)
    outliers = robust_outliers(frame, id_column=id_column, k=k)
    report = build_research_report(analysis=analysis, source_metadata=source_metadata,
                                   transformations=transformations, input_paths=input_paths)
    report["robust_outliers_summary"] = {
        "k": k, "selected_in_all_scenarios": outliers["selected_in_all_scenarios"],
        "scenario_ids": outliers["scenario_ids"], "interpretation": outliers["interpretation"]}
    scan_result = association_scan(frame, id_column=id_column) if scan else None
    if scan_result is not None:
        report["association_scan_summary"] = {k: scan_result[k] for k in
                                              ("n_tests", "n_fdr_significant", "n_robust", "fdr_level", "warnings")}
    json_path, markdown_path = save_report(report, out / "reports")
    included_files = []
    omitted_files = []
    for input_path in input_paths:
        path = Path(input_path)
        size = path.stat().st_size
        if size < 50_000_000:
            included_files.append(path)
            continue
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        omitted_files.append({
            "path": str(path),
            "size_bytes": size,
            "sha256": digest.hexdigest(),
        })
    package = build_reproducibility_package(
        report, out / "package", outliers=outliers, scan_result=scan_result,
        include_files=included_files, omitted_files=omitted_files,
        data_doi=data_doi, code_url=code_url,
    )
    record("estudo", inputs=input_paths, outputs=[package], parameters={"id_column": id_column, "k": k, "scan": scan})
    return {"report": report, "outliers": outliers, "scan": scan_result, "json_report": json_path,
            "markdown_report": markdown_path, "package": package}
