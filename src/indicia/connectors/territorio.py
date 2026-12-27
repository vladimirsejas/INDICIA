"""Tabelas oficiais de território: municípios (IBGE) e Regiões de Saúde (Ministério da Saúde)."""
from __future__ import annotations

import hashlib
import json
from typing import Callable

import pandas as pd

from ..data import DataValidationError
from ..sources import DataStore, _http_get
from .base import Capabilities, ConnectorResult

MUNICIPIOS = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios"
REGIOES = "https://apidadosabertos.saude.gov.br/macrorregiao-e-regiao-de-saude/municipio"
_CHAVE_REGIOES = "macrorregiao_regiao_saude_municipios"


def _ler_municipios(dados: bytes) -> list[dict]:
    itens = json.loads(dados.decode("utf-8"))
    if not isinstance(itens, list) or not itens or "id" not in itens[0]:
        raise DataValidationError("A resposta do IBGE não é a lista de municípios.")
    linhas = []
    for item in itens:
        imediata = item.get("regiao-imediata") or {}
        intermediaria = imediata.get("regiao-intermediaria") or {}
        micro = item.get("microrregiao") or {}
        uf = intermediaria.get("UF") or (micro.get("mesorregiao") or {}).get("UF")
        codigo = str(item["id"])
        if len(codigo) != 7 or not uf:
            raise DataValidationError(f"Município sem código de 7 dígitos ou sem UF: {codigo}.")
        linhas.append({
            "municipality_code": codigo, "municipality_code_6": codigo[:6],
            "municipality_name": item["nome"], "uf": uf["sigla"],
            "regiao_imediata_codigo": str(imediata.get("id", "")),
            "regiao_imediata": imediata.get("nome", ""),
            "regiao_intermediaria_codigo": str(intermediaria.get("id", "")),
            "regiao_intermediaria": intermediaria.get("nome", "")})
    return linhas


def _pagina_de_regioes(dados: bytes) -> list[dict]:
    itens = json.loads(dados.decode("utf-8"))[_CHAVE_REGIOES]
    if not isinstance(itens, list):
        raise DataValidationError("A resposta não traz a lista de Regiões de Saúde.")
    return itens


class TerritorioConnector:
    capabilities = Capabilities("territorio", ("tabela",), (), "uma linha por município")

    def __init__(self, store: DataStore, http_get: Callable = _http_get):
        self.store, self.http_get = store, http_get

    def _ler(self, fonte: str, url: str, params: dict, ler: Callable, respostas: list) -> list[dict]:
        cache = self.store.get(fonte, url=url, params=params,
                               fetcher=lambda: self.http_get(url, 180), validar=ler)
        respostas.append({"url": url, "sha256": cache.sha256, "size_bytes": cache.size_bytes,
                          "acquired_at_utc": cache.acquired_at_utc,
                          "served_from_cache": cache.from_cache})
        return ler(cache.path.read_bytes())

    def fetch(self, *, tabela: str) -> ConnectorResult:
        respostas: list[dict] = []
        if tabela == "municipios":
            instituicao, fonte = "IBGE — API de localidades", MUNICIPIOS
            frame = pd.DataFrame(self._ler("ibge_municipios", MUNICIPIOS, {}, _ler_municipios,
                                           respostas))
        elif tabela == "regioes":
            instituicao, fonte = "Ministério da Saúde — API de dados abertos", REGIOES
            linhas: list[dict] = []
            while True:
                url = f"{REGIOES}?limit=1000&offset={len(linhas)}"
                pagina = self._ler("regioes_saude", url, {"offset": len(linhas)},
                                   _pagina_de_regioes, respostas)
                if not pagina:
                    break
                linhas += pagina
            frame = pd.DataFrame(linhas).rename(columns={
                "codigo_municipio": "municipality_code", "municipio": "municipality_name"})
        else:
            raise DataValidationError("Tabela de território: municipios ou regioes.")
        if frame.empty or frame.municipality_code.duplicated().any():
            raise DataValidationError("A tabela de território veio vazia ou com município repetido.")
        frame = frame.sort_values("municipality_code").reset_index(drop=True)
        dataset_id = "ibge_municipios" if tabela == "municipios" else "regioes_saude"
        parametros = {"tabela": tabela}
        digestos = [r["sha256"] for r in respostas]
        provenance = {
            "dataset_id": dataset_id, "institution": instituicao, "source_url": fonte,
            "parameters": parametros,
            "file_sha256": hashlib.sha256("\n".join(digestos).encode()).hexdigest(),
            "file_size_bytes": sum(r["size_bytes"] for r in respostas),
            "acquisition_date_utc": max(r["acquired_at_utc"] for r in respostas),
            "served_from_cache": all(r["served_from_cache"] for r in respostas),
            "respostas": respostas, "municipios": int(len(frame)),
            "cuidado": "Situação na data da consulta.",
        }
        return ConnectorResult(dataset_id, instituicao, fonte, parametros, frame, provenance)
