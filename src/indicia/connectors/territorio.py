"""Tabelas oficiais de território: municípios (IBGE) e Regiões de Saúde (Ministério da Saúde)."""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from xml.etree import ElementTree
from typing import Callable

import pandas as pd

from ..data import DataValidationError
from ..sources import DataStore, _http_get
from .base import Capabilities, ConnectorResult

MUNICIPIOS = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios"
REGIOES = "https://apidadosabertos.saude.gov.br/macrorregiao-e-regiao-de-saude/municipio"
_CHAVE_REGIOES = "macrorregiao_regiao_saude_municipios"
_GEO = "https://geoftp.ibge.gov.br/organizacao_do_territorio/estrutura_territorial/"
AREAS = _GEO + "areas_territoriais/2025/AR_BR_RG_UF_RGINT_RGI_MUN_2025.ods"
VIZINHOS = _GEO + "municipios_limitrofes/2024/BR_Municipios_2024_LIMITROFES.ods"
CENTRO = "https://servicodados.ibge.gov.br/api/v3/malhas/municipios/{codigo}/metadados"
_NS = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"


def ler_ods(dados: bytes, coluna: str) -> list[dict]:
    """Primeira planilha do ODS cujo cabeçalho tem ``coluna``; só com a biblioteca padrão."""
    with zipfile.ZipFile(io.BytesIO(dados)) as arquivo, arquivo.open("content.xml") as xml:
        cabecalho, linhas = None, []
        for _evento, no in ElementTree.iterparse(xml):
            if no.tag == _NS + "table-row":
                valores: list[str] = []
                for celula in no:
                    vezes = int(celula.get(_NS + "number-columns-repeated", "1"))
                    numero = celula.get("{urn:oasis:names:tc:opendocument:xmlns:office:1.0}value")
                    texto = numero if numero is not None else "".join(celula.itertext()).strip()
                    valores += [texto] * min(vezes, 64)
                if cabecalho is None:
                    if coluna in valores:
                        cabecalho = valores
                elif any(valores):
                    linhas.append(dict(zip(cabecalho, valores)))
                no.clear()
            elif no.tag == _NS + "table" and cabecalho is not None:
                break
    if not linhas:
        raise DataValidationError(f"A planilha do IBGE não tem a coluna {coluna}.")
    return linhas


def _codigo(texto: str) -> str:
    codigo = str(texto).split(".")[0]
    return codigo if re.fullmatch(r"\d{7}", codigo) else ""


def _areas(dados: bytes) -> list[dict]:
    linhas = ler_ods(dados, "CD_MUN")
    medida = next((c for c in linhas[0] if c.startswith("AR_MUN")), None)
    if medida is None:
        raise DataValidationError("A planilha de áreas não tem a coluna AR_MUN.")
    return [{"municipality_code": _codigo(x["CD_MUN"]), "area_km2": x.get(medida, "")}
            for x in linhas if _codigo(x.get("CD_MUN", ""))]


def _vizinhos(dados: bytes) -> list[dict]:
    return [{"municipality_code": _codigo(x["CD_MUN"]),
             "vizinho_codigo": _codigo(x.get("CD_LIM", "")),
             "vizinho_nome": x.get("NM_LIM", ""),
             "fronteira_km": x.get("COMP_KM", "")}
            for x in ler_ods(dados, "CD_LIM")
            if _codigo(x.get("CD_MUN", "")) and _codigo(x.get("CD_LIM", ""))]


def _centro(dados: bytes) -> dict:
    item = json.loads(dados.decode("utf-8"))[0]
    return {"municipality_code": str(item["id"]), "latitude": item["centroide"]["latitude"],
            "longitude": item["centroide"]["longitude"],
            "area_km2": item["area"]["dimensao"]}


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

    def fetch(self, *, tabela: str, codigos: list[str] | None = None) -> ConnectorResult:
        respostas: list[dict] = []
        unica = tabela != "vizinhos"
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
        elif tabela == "area":
            instituicao, fonte = "IBGE — áreas territoriais 2025", AREAS
            frame = pd.DataFrame(self._ler("ibge_areas", AREAS, {}, _areas, respostas))
        elif tabela == "vizinhos":
            instituicao, fonte = "IBGE — municípios limítrofes 2024", VIZINHOS
            frame = pd.DataFrame(self._ler("ibge_vizinhos", VIZINHOS, {}, _vizinhos, respostas))
        elif tabela == "localizacao":
            instituicao, fonte = "IBGE — API de malhas", CENTRO
            if not codigos or not all(re.fullmatch(r"\d{7}", c) for c in codigos):
                raise DataValidationError("Informe os municípios (7 dígitos) da localização.")
            frame = pd.DataFrame([
                self._ler(f"ibge_centro_{c}", CENTRO.format(codigo=c), {"codigo": c}, _centro,
                          respostas) for c in sorted(set(codigos))])
        else:
            raise DataValidationError(
                "Tabela de território: municipios, regioes, area, vizinhos ou localizacao.")
        if frame.empty or (unica and frame.municipality_code.duplicated().any()):
            raise DataValidationError("A tabela de território veio vazia ou com município repetido.")
        frame = frame.sort_values("municipality_code").reset_index(drop=True)
        dataset_id = {"municipios": "ibge_municipios", "regioes": "regioes_saude",
                      "area": "ibge_areas", "vizinhos": "ibge_vizinhos",
                      "localizacao": "ibge_localizacao"}[tabela]
        parametros = {"tabela": tabela, **({"codigos": sorted(set(codigos))} if codigos else {})}
        digestos = [r["sha256"] for r in respostas]
        provenance = {
            "dataset_id": dataset_id, "institution": instituicao, "source_url": fonte,
            "parameters": parametros,
            "file_sha256": hashlib.sha256("\n".join(digestos).encode()).hexdigest(),
            "file_size_bytes": sum(r["size_bytes"] for r in respostas),
            "acquisition_date_utc": max(r["acquired_at_utc"] for r in respostas),
            "served_from_cache": all(r["served_from_cache"] for r in respostas),
            "respostas": respostas, "linhas": int(len(frame)),
            "cuidado": "Situação na data da consulta.",
        }
        return ConnectorResult(dataset_id, instituicao, fonte, parametros, frame, provenance)
