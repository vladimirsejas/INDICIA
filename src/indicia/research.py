"""Exploratory OLS scenarios and evidence report assembly."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .provenance import create_manifest
from .reporting import report_to_json


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_ols_scenarios(frame: pd.DataFrame) -> dict[str, Any]:
    required = {"population", "gdp_per_capita_brl"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Analysis requires columns: {sorted(required)}")
    raw = frame[sorted(required)].apply(pd.to_numeric, errors="coerce")
    input_rows = int(len(raw))
    raw = raw.replace([np.inf, -np.inf], np.nan)
    complete = raw.dropna()
    data = complete[(complete["population"] > 0) & (complete["gdp_per_capita_brl"] > 0)].copy()
    exclusions = {
        "input_rows": input_rows,
        "excluded_missing_or_non_finite": input_rows - int(len(complete)),
        "excluded_non_positive": int(len(complete) - len(data)),
        "analysed_rows": int(len(data)),
    }
    if len(data) < 30:
        raise ValueError("At least 30 complete positive observations are required.")
    data["log_population"] = np.log(data["population"])
    data["log_gdp_per_capita"] = np.log(data["gdp_per_capita_brl"])
    cutoff = float(data["population"].quantile(0.99))
    scenarios = {
        "all_municipalities": data,
        "excluding_top_1pct_population": data[data["population"] <= cutoff],
    }
    results = {}
    for scenario_id, subset in scenarios.items():
        if len(subset) < 30:
            raise ValueError(f"Scenario {scenario_id} has fewer than 30 observations.")
        design = sm.add_constant(subset["log_population"], has_constant="add")
        fitted = sm.OLS(subset["log_gdp_per_capita"], design).fit(cov_type="HC3")
        ci = [float(v) for v in fitted.conf_int().loc["log_population"].tolist()]
        slope = float(fitted.params["log_population"])
        results[scenario_id] = {
            "method": "OLS with HC3 heteroskedasticity-robust covariance",
            "n": int(fitted.nobs),
            "intercept": float(fitted.params["const"]),
            "slope_log_population": slope,
            "slope_ci_95": ci,
            # log(PIB total) = log(PIB per capita) + log(população): mesmos resíduos e
            # mesmo erro-padrão, coeficiente + 1. Separa a associação real do efeito mecânico.
            "elasticity_gdp_total_on_population": slope + 1.0,
            "elasticity_gdp_total_ci_95": [ci[0] + 1.0, ci[1] + 1.0],
            "inference_distribution": "normal (HC3, use_t=False)",
            "p_value_slope": float(fitted.pvalues["log_population"]),
            "r_squared": float(fitted.rsquared),
            "population_cutoff": cutoff if scenario_id != "all_municipalities" else None,
        }
    baseline = results["all_municipalities"]["slope_log_population"]
    sensitivity = results["excluding_top_1pct_population"]["slope_log_population"]
    return {
        "question": "Entre os municípios brasileiros, como o logaritmo da população se associa ao logaritmo do PIB per capita em 2022?",
        "estimand": "Associação linear exploratória entre log(população municipal) e log(PIB per capita municipal), entre observações válidas disponíveis.",
        "scenarios": results,
        "exclusions": exclusions,
        "comparison": {
            "slope_difference_sensitivity_minus_full": sensitivity - baseline,
            "slope_direction_changed": bool(np.sign(sensitivity) != np.sign(baseline)),
            "interpretation": "A diferença descreve sensibilidade à exclusão dos municípios acima do percentil 99 de população; não é teste causal.",
        },
        "method": "Regressão linear OLS em escala log-log; erros-padrão HC3. Dois cenários pré-especificados.",
        "limitations": [
            "Estudo ecológico transversal; associação municipal não implica associação individual.",
            "Não há identificação causal nem controle abrangente de confundidores.",
            "PIB a preços correntes não é renda domiciliar nem medida direta de bem-estar.",
            "População e PIB referem-se ao ano de 2022, mas têm conceitos e processos de produção distintos.",
            "Municípios com valores ausentes ou não positivos foram excluídos; o relatório registra o N efetivo.",
            "Erros-padrão robustos HC3 não corrigem viés de variável omitida, erro de mensuração ou dependência espacial.",
            "A população aparece no denominador do PIB per capita e como variável explicativa: parte da inclinação é mecânica. A elasticidade do PIB total (inclinação + 1) separa esse efeito.",
            "P-valores e intervalos usam a distribuição normal (HC3 sem correção t); em amostras pequenas tendem a ser otimistas.",
        ],
        "inclusion_criteria": {
            "positive_population": True, "positive_gdp_per_capita": True,
            "complete_cases": True, "minimum_observations_per_scenario": 30,
        },
    }


def build_research_report(*, analysis: dict[str, Any], source_metadata: list[dict[str, Any]],
                          transformations: list[dict[str, Any]],
                          input_paths: list[str | Path]) -> dict[str, Any]:
    fingerprints = {}
    for path in input_paths:
        key = Path(path).name
        if key in fingerprints:
            key = Path(path).resolve().as_posix()
        if key in fingerprints:
            raise ValueError(f"Duplicate input path: {path}")
        fingerprints[key] = file_sha256(path)
    manifest = create_manifest(
        scenario_metadata=[
            {"scenario_id": key, "method": value["method"], "n": value["n"]}
            for key, value in analysis["scenarios"].items()
        ],
        configuration={"analysis": analysis["question"], "method": analysis["method"],
                       "inclusion_criteria": analysis["inclusion_criteria"],
                       "exclusions": analysis.get("exclusions", {})},
        input_fingerprints=fingerprints,
    )
    return {
        "title": "INDICIA — Relatório de investigação exploratória",
        "question": analysis["question"], "estimand": analysis["estimand"],
        "sources": source_metadata, "inclusion_criteria": analysis["inclusion_criteria"],
        "transformations": transformations, "method": analysis["method"],
        "exclusions": analysis.get("exclusions", {}),
        "results": analysis["scenarios"], "scenario_comparison": analysis["comparison"],
        "limitations": analysis["limitations"], "provenance": manifest,
        "interpretation_warning": "Resultados exploratórios e ecológicos. Associação não demonstra causalidade.",
    }


def save_report(report: dict[str, Any], output_dir: str | Path) -> tuple[Path, Path]:
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    json_path = destination / "indicia_report.json"
    markdown_path = destination / "indicia_report.md"
    json_path.write_text(report_to_json(report) + "\n", encoding="utf-8")
    markdown_path.write_text(render_research_markdown(report), encoding="utf-8")
    return json_path, markdown_path


def render_research_markdown(report: dict[str, Any]) -> str:
    lines = [f"# {report['title']}", "", "## Pergunta científica", "",
             report["question"], "", "**Estimando:** " + report["estimand"], "",
             "## Fontes", ""]
    for source in report["sources"]:
        lines.extend([
            f"- **{source['dataset_id']}** — {source['institution']}; "
            f"tabela {source.get('table')} variável {source.get('variable')}; "
            f"ano {source.get('reference_year')}.",
            f"  - Fonte: {source['source_url']}",
        ])
    lines.extend(["", "## Critérios de inclusão", "", "    " +
                  json.dumps(report["inclusion_criteria"], ensure_ascii=False, indent=2),
                  "", "## Transformações", ""])
    for item in report["transformations"]:
        lines.append(f"- {item['operation']}: {item['input_rows']} entradas → "
                     f"{item['output_rows']} saídas; {item['details']}.")
    exclusions = report.get("exclusions", {})
    if exclusions:
        lines.extend(["", "## Amostra", "",
                      f"- Linhas de entrada: {exclusions['input_rows']}",
                      f"- Excluídas por valor ausente ou não finito: {exclusions['excluded_missing_or_non_finite']}",
                      f"- Excluídas por valor não positivo: {exclusions['excluded_non_positive']}",
                      f"- Analisadas: {exclusions['analysed_rows']}"])
    lines.extend(["", "## Método", "", report["method"], "", "## Resultados calculados", "",
                  "| Cenário | N | Inclinação log-log | IC 95% | Elasticidade do PIB total | R² |",
                  "|---|---:|---:|---:|---:|---:|"])
    for name, result in report["results"].items():
        ci = result["slope_ci_95"]
        lines.append(f"| {name} | {result['n']} | {result['slope_log_population']:.6f} | "
                     f"[{ci[0]:.6f}, {ci[1]:.6f}] | "
                     f"{result['elasticity_gdp_total_on_population']:.6f} | {result['r_squared']:.4f} |")
    comparison = report["scenario_comparison"]
    lines.extend(["", "## Comparação de robustez", "",
                  f"Diferença entre inclinações (sensibilidade − completa): "
                  f"{comparison['slope_difference_sensitivity_minus_full']:.6f}.",
                  comparison["interpretation"], "", "## Limitações", ""])
    lines.extend([f"- {item}" for item in report["limitations"]])
    lines.extend(["", "## Proveniência", "",
                  f"- Fingerprint do manifesto: {report['provenance']['content_fingerprint']}"])
    lines.extend([f"- Arquivo {name} — SHA-256 {digest}"
                  for name, digest in report["provenance"]["input_fingerprints"].items()])
    environment = report["provenance"].get("environment", {})
    if environment:
        libraries = ", ".join(f"{name} {number}"
                              for name, number in environment.get("libraries", {}).items())
        lines.append(f"- Ambiente: Python {environment['python_version']}"
                     + (f"; {libraries}" if libraries else ""))
    lines.extend(["", report["interpretation_warning"], ""])
    return "\n".join(lines)
