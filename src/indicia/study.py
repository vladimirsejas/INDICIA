"""Um estudo de ponta a ponta: dados já integrados entram; análise, robustez, texto e pacote saem."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

from .data import DataValidationError, read_dataset
from .discovery import robust_outliers
from .history import history_path, load_history, record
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
    history = {Path(p).name: load_history(p) for p in input_paths if load_history(p)}
    if history:
        report["history"] = history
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
    # origem e histórico vão no pacote mesmo quando a tabela é grande demais
    for input_path in input_paths:
        path = Path(input_path)
        for registro in (path.with_name(f"{path.stem}.origem.json"), history_path(path)):
            if registro.is_file():
                included_files.append(registro)
    package = build_reproducibility_package(
        report, out / "package", outliers=outliers, scan_result=scan_result,
        include_files=included_files, omitted_files=omitted_files,
        data_doi=data_doi, code_url=code_url,
    )
    record("estudo", inputs=input_paths, outputs=[package], parameters={"id_column": id_column, "k": k, "scan": scan})
    return {"report": report, "outliers": outliers, "scan": scan_result, "json_report": json_path,
            "markdown_report": markdown_path, "package": package}


_COLUNAS_DO_ESTUDO = {"municipality_code", "populacao", "pib_por_pessoa_reais"}


def study_from_file(path: str | Path, output_dir: str | Path) -> dict[str, Any]:
    """Estudo a partir da tabela preparada (população e PIB), com a origem registrada ao lado."""
    arquivo = Path(path).expanduser()
    if not arquivo.is_file():
        raise DataValidationError(f"Arquivo não encontrado: {arquivo}")
    frame = read_dataset(arquivo)
    if not _COLUNAS_DO_ESTUDO <= set(frame.columns):
        raise DataValidationError(
            "Por enquanto só sei investigar a tabela \"População e PIB de cada cidade\" "
            f"(faltam: {', '.join(sorted(_COLUNAS_DO_ESTUDO - set(frame.columns)))}).")
    try:
        origem = json.loads(arquivo.with_name(f"{arquivo.stem}.origem.json")
                            .read_text(encoding="utf-8"))
        fontes = [{**fonte, "reference_year": origem.get("reference_year")}
                  for fonte in origem["sources"]]
        if not all(f.get("source_url") and f.get("institution") for f in fontes):
            raise KeyError("source_url")
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
        raise DataValidationError(
            "Falta o registro de origem (.origem.json) ao lado da tabela. Sem saber de onde os "
            "dados vieram, não faço o estudo.") from exc
    juncao = origem.get("merge_transformation")
    preparada = frame.rename(columns={"pib_por_pessoa_reais": "gdp_per_capita_brl",
                                      "populacao": "population"})
    try:
        return run_study(preparada, id_column="municipality_code", source_metadata=fontes,
                         transformations=[juncao] if juncao else [], input_paths=[arquivo],
                         output_dir=output_dir)
    except ValueError as exc:
        raise DataValidationError(f"Não consegui fazer o estudo: {exc}") from exc


def study_screen(result: dict[str, Any]) -> list[str]:
    completo = result["report"]["results"]["all_municipalities"]
    baixo, alto = completo["slope_ci_95"]
    return [
        f"Cidades analisadas: {completo['n']}.",
        f"Associação entre população e PIB por pessoa (log-log): {completo['slope_log_population']:.3f} "
        f"(intervalo de 95%: {baixo:.3f} a {alto:.3f}).",
        "Isto descreve cidades e não mostra que uma coisa causa a outra.",
        f"Relatório: {result['markdown_report']}",
        f"Pacote para repetir o estudo: {result['package']}",
    ]
