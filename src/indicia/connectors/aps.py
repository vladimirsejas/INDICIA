"""Cobertura da Atenção Primária (relatórios públicos do e-Gestor).

São duas metodologias, em endereços diferentes: ``ab`` (cobertura da Atenção Básica) e
``aps`` (cobertura da Atenção Primária). Não são a mesma série e não são emendadas.
"""
from __future__ import annotations

import hashlib
import json
from typing import Callable

import pandas as pd

from ..data import DataValidationError
from ..sources import DataStore, _http_get
from .base import Capabilities, ConnectorResult

URL = ("https://relatorioaps-prd.saude.gov.br/cobertura/{serie}?unidadeGeografica=MUNICIPIO"
       "&nuCompInicio={competencia}&nuCompFim={competencia}")


def _linhas(dados: bytes) -> list:
    linhas = json.loads(dados.decode("utf-8"))
    if not isinstance(linhas, list) or not all("coMunicipioIbge" in x for x in linhas):
        raise ValueError("resposta inesperada do e-Gestor")
    return linhas


class ApsConnector:
    institution = "Ministério da Saúde — e-Gestor Atenção Primária"
    capabilities = Capabilities("aps", ("serie", "anos"), ("mes",),
                                "colunas do relatório, mais municipality_code e reference_year")

    def __init__(self, store: DataStore, http_get: Callable = _http_get,
                 avisar: Callable[[str], None] | None = None):
        self.store, self.http_get = store, http_get
        self.avisar = avisar or (lambda texto: None)

    def fetch(self, *, serie: str, anos: list[int], mes: int = 12) -> ConnectorResult:
        if serie not in {"ab", "aps"}:
            raise DataValidationError("A série é 'ab' (metodologia antiga) ou 'aps' (nova).")
        if not anos or not 1 <= mes <= 12:
            raise DataValidationError("Informe os anos e um mês de 1 a 12.")
        anos = sorted(set(anos))
        quadros, respostas, sem_registro = [], [], []
        for ano in anos:
            competencia = f"{ano}{mes:02d}"
            url = URL.format(serie=serie, competencia=competencia)
            self.avisar(f"Atenção primária ({serie}) {mes:02d}/{ano}...")
            cache = self.store.get(f"egestor_{serie}_{competencia}", url=url,
                                   params={"serie": serie, "competencia": competencia},
                                   fetcher=lambda: self.http_get(url, 300), validar=_linhas)
            respostas.append({"url": url, "sha256": cache.sha256, "size_bytes": cache.size_bytes,
                              "acquired_at_utc": cache.acquired_at_utc,
                              "served_from_cache": cache.from_cache})
            linhas = _linhas(cache.path.read_bytes())
            if not linhas:
                sem_registro.append(competencia)
                continue
            quadro = pd.DataFrame(linhas, dtype=object)
            quadro.insert(0, "municipality_code", quadro["coMunicipioIbge"].astype(str))
            quadro.insert(1, "reference_year", ano)
            quadro.insert(2, "metodologia", serie)
            quadros.append(quadro)
        if not quadros:
            raise DataValidationError(
                f"A série {serie!r} não tem dados nesses anos; a outra metodologia pode ter.")
        frame = pd.concat(quadros, ignore_index=True)
        parametros = {"serie": serie, "anos": anos, "mes": mes}
        dataset_id = f"egestor_{serie}_" + hashlib.sha256(
            repr(sorted(parametros.items())).encode()).hexdigest()[:8]
        digestos = [r["sha256"] for r in respostas]
        provenance = {
            "dataset_id": dataset_id, "institution": self.institution,
            "source_url": URL.format(serie=serie, competencia="AAAAMM"), "parameters": parametros,
            "file_sha256": (digestos[0] if len(digestos) == 1
                            else hashlib.sha256("\n".join(digestos).encode()).hexdigest()),
            "file_size_bytes": sum(r["size_bytes"] for r in respostas),
            "acquisition_date_utc": max(r["acquired_at_utc"] for r in respostas),
            "served_from_cache": all(r["served_from_cache"] for r in respostas),
            "respostas": respostas, "competencias_sem_registro": sem_registro,
            "cuidado": "As séries 'ab' e 'aps' usam metodologias diferentes: não as emende.",
        }
        return ConnectorResult(dataset_id, self.institution, provenance["source_url"],
                               parametros, frame, provenance)
