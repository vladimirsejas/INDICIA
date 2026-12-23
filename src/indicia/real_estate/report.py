"""Experimental: the individual-listing path has not yet been run with real public data.

Relatório do estudo imobiliário, com limitações próprias de dados de anúncios."""
from __future__ import annotations

from typing import Any

from ..provenance import create_manifest
from .models import hedonic

LIMITATIONS = [
    "Preço de anúncio não é preço de transação; descontos de negociação variam por mercado e período.",
    "A amostra de anúncios não é amostra aleatória do estoque nem das vendas.",
    "Mudança na composição dos imóveis anunciados pode parecer variação de preço.",
    "Valores reais usam o IPCA nacional, não um índice local de custo de vida.",
    "Células com poucos anúncios foram suprimidas; municípios com poucos meses foram excluídos.",
    "Associação não é causa; análise ecológica e exploratória.",
]


def build_real_estate_report(*, frame, audit: dict, coverage: dict, indicator_audit: dict, sensitivity: dict,
                             sources: list[dict], input_fingerprints: dict[str, str], base_period: str) -> dict[str, Any]:
    return {"title": "INDICIA — Mercado imobiliário (exploratório)",
            "question": "Quais municípios mostram maior crescimento real do preço por m², de forma estável entre especificações?",
            "base_period": base_period, "sources": sources, "validation_audit": audit, "coverage": coverage,
            "indicator_audit": indicator_audit, "hedonic": hedonic(frame), "sensitivity": sensitivity,
            "limitations": LIMITATIONS,
            "provenance": create_manifest(scenario_metadata=[{"scenario_id": s} for s in sensitivity["specifications"]],
                                          configuration={"base_period": base_period, "k": sensitivity["k"]},
                                          input_fingerprints=input_fingerprints),
            "interpretation_warning": "Resultados exploratórios; associação não demonstra causalidade."}
