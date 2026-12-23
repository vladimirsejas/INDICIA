"""Catálogo das séries do estudo: fonte, unidade, periodicidade, cobertura, licença, limitações e quebras.

Reaproveita ``indicia.catalog.DatasetRecord``. Itens marcados "conferir" são afirmações do contrato
que o INDICIA não verificou sozinho; devem ser confirmadas na documentação da fonte antes de publicar.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path

from ..catalog import DatasetRecord


@dataclass(frozen=True)
class SeriesSpec:
    record: DatasetRecord
    series_key: str
    unit: str
    periodicity: str
    aggregation: str
    license_note: str
    acquisition: str                 # "api" | "user_file"
    methodological_breaks: tuple[str, ...] = ()   # meses AAAA-MM em que há quebra/encadeamento conhecidos


def _rec(dataset_id, institution, name, desc, url, coverage, limits, access):
    return DatasetRecord(dataset_id, institution, name, desc, url, coverage, "Brasil (conferir cidades por série)",
                         "mês", "sob demanda", "a registrar na extração", dataset_id, tuple(limits), access)


def real_estate_series_catalog() -> list[SeriesSpec]:
    return [
        SeriesSpec(_rec("fipezap_sale", "Fipe / ZAP", "Índice FipeZAP de venda residencial",
                        "Preços anunciados de venda; referência de preços do estudo.", "https://www.fipe.org.br/",
                        "a verificar por série",
                        ["Preço anunciado, não transacionado.", "Cobertura de cidades e metodologia mudaram ao longo do tempo (conferir a documentação)."],
                        "Arquivo fornecido pelo usuário; conferir licença de uso."),
                   "fipezap_sale", "índice (nível)", "mensal", "índice mensal", "conferir", "user_file"),
        SeriesSpec(_rec("fipezap_rent", "Fipe / ZAP", "Índice FipeZAP de locação residencial",
                        "Aluguéis anunciados.", "https://www.fipe.org.br/", "a verificar por série",
                        ["Valor anunciado, não contratado."], "Arquivo do usuário; conferir licença."),
                   "fipezap_rent", "índice (nível)", "mensal", "índice mensal", "conferir", "user_file"),
        SeriesSpec(_rec("bcb_sgs_4390", "Banco Central do Brasil", "Selic acumulada no mês", "Taxa Selic acumulada no mês.",
                        "https://api.bcb.gov.br/dados/serie/bcdata.sgs.4390/dados?formato=json", "mensal",
                        ["Taxa acumulada no mês; não somar com médias diárias ou saldos."], "Dados abertos do BCB."),
                   "selic_monthly", "% ao mês", "mensal", "acumulada no mês", "dados abertos", "api"),
        SeriesSpec(_rec("bcb_sgs_20612", "Banco Central do Brasil", "Saldo de crédito imobiliário PF (recursos direcionados)",
                        "Saldo em fim de período, financiamento imobiliário total, pessoas físicas.",
                        "https://dadosabertos.bcb.gov.br/dataset/20612-saldo-da-carteira-de-credito-com-recursos-direcionados---pessoas-fisicas---financiamento-imob",
                        "desde 2007-03", ["Saldo de fim de período (estoque), não fluxo.", "Sujeito a revisões."], "Dados abertos do BCB."),
                   "housing_credit_balance", "milhões de R$", "mensal", "saldo de fim de período", "dados abertos", "api"),
        SeriesSpec(_rec("bcb_sgs_20704", "Banco Central do Brasil", "Concessões de crédito imobiliário PF",
                        "Fluxo mensal de concessões, financiamento imobiliário total, PF.",
                        "https://dadosabertos.bcb.gov.br/dataset/20704-concessoes-de-credito-com-recursos-direcionados---pessoas-fisicas---financiamento-imobiliario",
                        "mensal", ["Fluxo mensal; não comparar diretamente com saldo."], "Dados abertos do BCB."),
                   "housing_credit_concessions", "milhões de R$", "mensal", "soma do mês", "dados abertos", "api"),
        SeriesSpec(_rec("ibge_sidra_ipca_index", "IBGE", "IPCA número-índice", "Índice para deflação.",
                        "https://apisidra.ibge.gov.br/values/t/1737/n1/all/v/2266/p/all", "mensal",
                        ["IPCA nacional, não custo de vida local."], "Consulta pública; citar IBGE."),
                   "ipca_index", "número-índice", "mensal", "índice", "pública", "api"),
        SeriesSpec(_rec("b3_ifix", "B3", "IFIX (retorno total)", "Índice de retorno total da carteira teórica de fundos imobiliários.",
                        "https://www.b3.com.br/", "a verificar",
                        ["Cotação de fundos não é preço de imóvel físico."], "Busca online com cache; conferir licença de redistribuição."),
                   "ifix_total_return", "pontos (retorno total)", "mensal (fim do mês)", "último pregão do mês", "conferir a licença de redistribuição; busca online do serviço da página da B3 (sem documentação pública)", "api"),
        SeriesSpec(_rec("fgv_ivar", "FGV IBRE", "IVAR (variação de aluguéis)", "Indicador complementar de aluguéis.",
                        "https://portalibre.fgv.br/", "a verificar", ["Indicador complementar."], "Arquivo do usuário; conferir licença."),
                   "ivar", "índice", "mensal", "índice mensal", "conferir", "user_file"),
    ]


def write_series_catalog(path: str | Path, specs: list[SeriesSpec] | None = None) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(s) for s in (real_estate_series_catalog() if specs is None else specs)]
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def comparable_window(coverage: dict[str, tuple[str, str]], breaks: dict[str, tuple[str, ...]] | None = None,
                      *, requested_start: str = "2014-01") -> dict:
    """Maior janela contínua em que todas as séries existem e não há quebra declarada no meio.

    ``coverage`` mapeia série -> (primeiro mês, último mês). Quebras (AAAA-MM) dentro da janela
    a dividem: o relatório devolve o segmento mais longo e lista o que foi deixado de fora.
    """
    first = max([requested_start] + [lo for lo, _ in coverage.values()])
    last = min(hi for _, hi in coverage.values())
    if first > last:
        return {"start": None, "end": None, "reason": "no common coverage", "excluded_breaks": []}
    cuts = sorted({b for bs in (breaks or {}).values() for b in bs if first < b <= last})
    edges = [first] + cuts + [None]
    segments = []
    for i, lo in enumerate(edges[:-1]):
        hi = last if edges[i + 1] is None else _prev(edges[i + 1])
        if lo <= hi:
            segments.append((lo, hi))
    best = max(segments, key=lambda s: _months(*s))
    return {"start": best[0], "end": best[1], "requested_start": requested_start,
            "started_later_than_requested": best[0] > requested_start, "break_months": cuts,
            "segments": segments, "excluded_breaks": [c for c in cuts]}


def _months(lo: str, hi: str) -> int:
    return (int(hi[:4]) * 12 + int(hi[5:])) - (int(lo[:4]) * 12 + int(lo[5:])) + 1


def _prev(period: str) -> str:
    n = int(period[:4]) * 12 + int(period[5:]) - 2
    return f"{n // 12}-{n % 12 + 1:02d}"
