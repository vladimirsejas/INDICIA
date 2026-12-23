"""Relatório científico do piloto: separa resultados observados, interpretação e limitações; registra fontes e proveniência."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..provenance import create_manifest
from ..reporting import report_to_json

PILOT_LIMITATIONS = [
    "O índice FipeZAP mede preços anunciados, não transações efetivamente realizadas.",
    "Associação em diferenças mensais não demonstra que a Selic causou a variação dos preços.",
    "O IPCA é nacional; o custo de vida local pode diferir.",
    "O saldo de crédito é um estoque de fim de período, não um fluxo; revisões do Banco Central podem alterar valores passados.",
    "Os cenários por cidade dependem da cobertura de cada série; cidades com menos de 36 meses comuns foram puladas e registradas.",
    "O IFIX é retorno total de cotas de fundos e não equivale a preço de imóvel físico.",
    "Todas as defasagens e janelas pré-declaradas estão relatadas; nenhuma foi escolhida pelo resultado.",
]


def build_pilot_report(result: dict[str, Any], *, sources: list[dict[str, Any]], today: str,
                       h5: dict[str, Any] | None = None, h2: dict[str, Any] | None = None) -> dict[str, Any]:
    fingerprints = {s["dataset_id"]: s["file_sha256"] for s in sources if s.get("file_sha256")}
    observed = {"specifications": result["specifications"], "summary": result["summary"]}
    if h5 is not None:
        observed["h5_ifix"] = h5
    if h2 is not None:
        observed["h2_city_heterogeneity"] = h2
    config = {"base_period": result["base_period"], "today": today,
              "lags": sorted({r["lag"] for r in result["specifications"]}),
              "windows": sorted({str(r["window"]) for r in result["specifications"]}), "hac_maxlags": 6, "min_obs": 36}
    report = {"title": "INDICIA Real Estate & Finance — Juros, crédito e preços imobiliários no Brasil",
              "question": result["question"], "period": {"first": result["audit"]["common_first"], "last": result["audit"]["common_last"],
                                                            "months": result["audit"]["common_n"]},
              "sources": sources, "coverage": result["audit"]["coverage"],
              "transformations": ["Preço real = nominal × IPCA(base) / IPCA(t); base registrada.",
                                  "Variação mensal = 100 × diferença do log; Selic em diferença de pontos percentuais.",
                                  "Erros-padrão HAC (Newey-West, 6 defasagens)."],
              "observed_results": observed,
              "interpretation": result["interpretation"], "limitations": PILOT_LIMITATIONS,
              "provenance": create_manifest(scenario_metadata=[{"scenario": r["scenario"], "lag": r["lag"], "window": r["window"], "n": r["n"]}
                                                               for r in result["specifications"]],
                                            configuration=config, input_fingerprints=fingerprints)}
    return report


def render_pilot_markdown(report: dict[str, Any]) -> str:
    s = report["observed_results"]["summary"]
    lines = [f"# {report['title']}", "", f"**Pergunta.** {report['question']}", "",
             f"**Período efetivamente analisado:** {report['period']['first']} a {report['period']['last']} ({report['period']['months']} meses).", "",
             "## Fontes"]
    for src in report["sources"]:
        lines.append(f"- {src.get('institution')} — {src.get('name')} ({src.get('unit')}); extraído em {src.get('acquisition_date_utc', 'arquivo do usuário')}; SHA-256 {str(src.get('file_sha256'))[:12]}")
    lines += ["", "## Resultados observados",
              f"Especificações executadas: {s['specifications_run']}; puladas por amostra insuficiente: {s['specifications_skipped']}. "
              f"Coeficiente da Δ Selic entre {s['coef_min']:.3f} e {s['coef_max']:.3f}; "
              f"{100 * s['share_ci_excludes_zero']:.0f}% das especificações têm IC 95% que exclui zero; "
              f"sinal consistente em todas: {'sim' if s['sign_is_consistent'] else 'não'}.", "",
              "## Interpretação", report["interpretation"], "", "## Limitações"]
    lines += [f"- {x}" for x in report["limitations"]]
    lines += ["", "## Proveniência", f"Impressão digital do conteúdo: {report['provenance']['content_fingerprint']}"]
    return "\n".join(lines) + "\n"


def write_pilot_report(report: dict[str, Any], output_dir: str | Path) -> dict[str, Path]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    j, m = out / "real_estate_pilot_report.json", out / "real_estate_pilot_report.md"
    j.write_text(report_to_json(report) + "\n", encoding="utf-8")
    m.write_text(render_pilot_markdown(report), encoding="utf-8")
    return {"json": j, "markdown": m}
