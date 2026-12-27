"""Emprego formal e empresas por município (CEMPRE/IBGE), pelas consultas SIDRA que já existem."""
from __future__ import annotations

import hashlib
import json
from typing import Callable

import pandas as pd

from ..data import DataValidationError
from ..sources import DataStore, SidraQuery, _http_get, fetch_sidra
from .base import Capabilities, ConnectorResult

# o IBGE encerrou a tabela 1685 em 2021 e segue na 9509
TABELAS = (("1685", range(2006, 2022)), ("9509", range(2022, 2100)))
VARIAVEIS = {"706": "unidades_locais", "367": "empresas_e_organizacoes",
             "707": "pessoal_ocupado", "708": "pessoal_assalariado",
             "10143": "salario_medio_mensal_reais"}
QUEBRA = ("A tabela 1685 vai até 2021 e a 9509 começa em 2022; o IBGE não recomenda supor que "
          "os números são comparáveis sem ler a nota da pesquisa.")


class CempreConnector:
    institution = "IBGE — Cadastro Central de Empresas (CEMPRE)"
    capabilities = Capabilities("cempre", ("anos",), ("municipios",),
                                "uma linha por município e ano")

    def __init__(self, store: DataStore, http_get: Callable = _http_get):
        self.store, self.http_get = store, http_get

    def fetch(self, *, anos: list[int], municipios: list[str] | None = None) -> ConnectorResult:
        cidades = sorted(set(municipios or []))
        territorio = ",".join(cidades) if cidades else "all"
        tabela, consultas, sem_dado = None, [], []
        for variavel, nome in VARIAVEIS.items():
            partes = []
            for numero, faixa in TABELAS:
                pedidos = [a for a in sorted(set(anos)) if a in faixa]
                if not pedidos:
                    continue
                consulta = SidraQuery(table=numero, variable=variavel, territory=territorio,
                                      period="all")
                try:
                    frame, meta = fetch_sidra(consulta, self.store, value_column=nome,
                                              http_get=self.http_get)
                except DataValidationError as exc:
                    sem_dado.append(f"{numero}/{variavel} {pedidos[0]}-{pedidos[-1]}: {exc}")
                    continue
                frame = frame[frame.reference_year.isin(pedidos)]
                partes.append(frame[["municipality_code", "reference_year", nome]])
                consultas.append(meta)
            if not partes:
                continue
            coluna = pd.concat(partes, ignore_index=True)
            tabela = coluna if tabela is None else tabela.merge(
                coluna, on=["municipality_code", "reference_year"], how="outer",
                validate="one_to_one")
        if tabela is None:
            raise DataValidationError("O IBGE não tem CEMPRE para esses anos ou municípios.")
        tabela = tabela.sort_values(["municipality_code", "reference_year"]).reset_index(drop=True)
        parametros = {"anos": sorted(set(anos)), "municipios": cidades}
        dataset_id = "ibge_cempre_" + hashlib.sha256(
            json.dumps(parametros).encode()).hexdigest()[:8]
        provenance = {
            "dataset_id": dataset_id, "institution": self.institution,
            "source_url": "https://apisidra.ibge.gov.br/", "parameters": parametros,
            "file_sha256": hashlib.sha256("\n".join(
                m["file_sha256"] for m in consultas).encode()).hexdigest(),
            "file_size_bytes": sum(m["file_size_bytes"] for m in consultas),
            "acquisition_date_utc": max(m["acquisition_date_utc"] for m in consultas),
            "served_from_cache": all(m["served_from_cache"] for m in consultas),
            "consultas": consultas, "consultas_sem_dado": sem_dado,
            "quebras_de_serie": [QUEBRA] if min(anos) <= 2021 < max(anos) else [],
        }
        return ConnectorResult(dataset_id, self.institution, provenance["source_url"],
                               parametros, tabela, provenance)
