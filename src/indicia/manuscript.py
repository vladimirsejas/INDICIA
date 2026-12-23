"""Texto de apoio ao artigo, gerado só do que o relatório registrou.

Frases sobrias ("observou-se", "sugere"), nada de causalidade. O texto é rascunho técnico:
o autor revisa e decide o que entra.
"""
from __future__ import annotations

from typing import Any


def _fmt(value: float) -> str:
    return f"{value:.3f}".replace(".", ",")


def methods_paragraph(report: dict[str, Any]) -> str:
    sources = "; ".join(
        f"{s.get('institution', 'fonte')} (tabela {s.get('table')}, variável {s.get('variable')}, "
        f"ano {s.get('reference_year')})" if s.get("table") else
        f"{s.get('institution', 'fonte')} ({s.get('dataset_id', '')})"
        for s in report["sources"])
    ex = report.get("exclusions") or {}
    sample = (f" Das {ex['input_rows']} linhas de entrada, {ex['excluded_missing_or_non_finite']} foram "
              f"excluídas por valor ausente e {ex['excluded_non_positive']} por valor não positivo, "
              f"restando {ex['analysed_rows']} unidades." if ex else "")
    return (f"Estudo ecológico transversal e exploratório. Fontes: {sources}.{sample} "
            f"{report['method']} As estimativas foram comparadas entre cenários pré-especificados, "
            f"sem tratar os cenários como amostra aleatória.")


def results_paragraph(report: dict[str, Any]) -> str:
    parts = []
    for name, r in report["results"].items():
        lo, hi = r["slope_ci_95"]
        parts.append(
            f"No cenário '{name}' (n = {r['n']}), a inclinação log-log foi {_fmt(r['slope_log_population'])} "
            f"(IC 95% {_fmt(lo)} a {_fmt(hi)}); a elasticidade do PIB total em relação à população, "
            f"que não contém a parte mecânica do denominador, foi {_fmt(r['elasticity_gdp_total_on_population'])}.")
    return " ".join(parts) + " " + report["scenario_comparison"]["interpretation"]


def data_availability_statement(report: dict[str, Any], *, data_doi: str | None = None,
                                code_url: str | None = None) -> str:
    sources = ", ".join(s.get("source_url", "") for s in report["sources"] if s.get("source_url"))
    where = f" Os dados e o código estão depositados em https://doi.org/{data_doi}." if data_doi else \
        " [PREENCHER: DOI do depósito de dados e código.]"
    code = f" Código: {code_url}." if code_url else ""
    return (f"Os dados são públicos e foram obtidos de {sources}.{where}{code} "
            f"O manifesto do relatório registra o SHA-256 de cada arquivo de entrada.")


def limitations_paragraph(report: dict[str, Any]) -> str:
    return " ".join(report["limitations"]) + " " + report["interpretation_warning"]


def readiness_checks(report: dict[str, Any]) -> list[dict[str, Any]]:
    """Lista de conferência objetiva; 'ok' só quando o relatório mostra a evidência."""
    prov = report.get("provenance", {})
    sources = report.get("sources", [])
    results = report.get("results", {})
    checks = [
        ("Pergunta e estimando declarados", bool(report.get("question") and report.get("estimand"))),
        ("Cada fonte tem endereço e data de aquisição",
         bool(sources) and all(s.get("source_url") and (s.get("acquisition_date_utc") or s.get("file_sha256"))
                               for s in sources)),
        ("SHA-256 dos arquivos de entrada", bool(prov.get("input_fingerprints"))),
        ("Exclusões contadas (entrada, ausentes, não positivos)", bool(report.get("exclusions"))),
        ("Intervalo de confiança em todos os cenários",
         bool(results) and all(len(r.get("slope_ci_95", [])) == 2 for r in results.values())),
        ("Efeito mecânico do PIB per capita tratado",
         bool(results) and all("elasticity_gdp_total_on_population" in r for r in results.values())),
        ("Limitações e aviso de não causalidade presentes",
         bool(report.get("limitations")) and "causalidade" in report.get("interpretation_warning", "")),
    ]
    return [{"item": name, "status": "ok" if ok else "pendente"} for name, ok in checks]


def render_manuscript_support(report: dict[str, Any], *, data_doi: str | None = None,
                              code_url: str | None = None) -> str:
    lines = ["# Texto de apoio ao manuscrito (rascunho técnico)", "", "## Métodos", "",
             methods_paragraph(report), "", "## Resultados", "", results_paragraph(report), "",
             "## Limitações", "", limitations_paragraph(report), "", "## Disponibilidade de dados", "",
             data_availability_statement(report, data_doi=data_doi, code_url=code_url), "",
             "## Conferência", ""]
    lines += [f"- [{'x' if c['status'] == 'ok' else ' '}] {c['item']}" for c in readiness_checks(report)]
    return "\n".join(lines) + "\n"
