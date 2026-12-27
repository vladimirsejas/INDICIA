"""Habilitações do CNES (páginas de indicadores) e município de cada estabelecimento.

As competências inicial e final são da habilitação; não são data de inauguração.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from typing import Callable

import pandas as pd

from ..data import DataValidationError
from ..sources import DataStore, _http_get
from .base import Capabilities, ConnectorResult

PAGINA = ("http://cnes2.datasus.gov.br/Mod_Ind_Habilitacoes_Listar.asp?"
          "VTipo={codigo}&VListar=1&VEstado=00&VTitulo=I")
API = "https://apidadosabertos.saude.gov.br/cnes/estabelecimentos/{cnes}"
_UF_IBGE = {11: "RO", 12: "AC", 13: "AM", 14: "RR", 15: "PA", 16: "AP", 17: "TO", 21: "MA",
            22: "PI", 23: "CE", 24: "RN", 25: "PB", 26: "PE", 27: "AL", 28: "SE", 29: "BA",
            31: "MG", 32: "ES", 33: "RJ", 35: "SP", 41: "PR", 42: "SC", 43: "RS", 50: "MS",
            51: "MT", 52: "GO", 53: "DF"}


def ler_pagina(dados: bytes, codigo: str) -> tuple[str, list[dict]]:
    """Título da habilitação (conferido contra o código) e uma linha por estabelecimento."""
    texto = re.sub(r"<!--.*?-->", "", dados.decode("latin-1"), flags=re.DOTALL)
    titulo = re.search(rf"Incentivos\s*-\s*{re.escape(codigo)}\s*-([^<]*)<", texto)
    if not titulo:
        raise DataValidationError(f"A página não traz o título da habilitação {codigo}.")
    linhas = []
    for bloco in re.split(r"<tr[^>]*>", texto, flags=re.IGNORECASE):
        unidade = re.search(r"VCo_Unidade=(\d{6})(\d{7})", bloco)
        if not unidade:
            continue
        celulas = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip()
                   for c in re.split(r"<td[^>]*>", bloco, flags=re.IGNORECASE)[1:]]
        if len(celulas) < 8 or celulas[1] != unidade.group(2):
            raise DataValidationError("A tabela de habilitações mudou de formato.")
        uf, cnes, nome, inicial, final, leitos, proprio, mantenedora = celulas[:8]
        linhas.append({
            "habilitacao_codigo": codigo, "habilitacao_titulo": titulo.group(1).strip(),
            "uf": uf, "cnes": cnes, "estabelecimento": nome,
            "competencia_inicial": inicial, "competencia_final": final, "leitos_sus": leitos,
            "cnpj_proprio": proprio, "cnpj_mantenedora": mantenedora,
            "municipality_code_ficha": unidade.group(1)})
    return titulo.group(1).strip(), linhas


class CnesHabilitacaoConnector:
    institution = "Ministério da Saúde — CNES"
    capabilities = Capabilities(
        "habilitacoes", ("codigos",), ("sem_municipio",),
        "uma linha por habilitação e estabelecimento, com o município da API de dados abertos")

    def __init__(self, store: DataStore, http_get: Callable = _http_get,
                 avisar: Callable[[str], None] | None = None):
        self.store, self.http_get = store, http_get
        self.avisar = avisar or (lambda texto: None)

    def _municipio(self, cnes: str, respostas: list) -> str:
        url = API.format(cnes=int(cnes))

        def conferir(dados: bytes) -> None:
            if "codigo_municipio" not in json.loads(dados.decode("utf-8")):
                raise ValueError("resposta sem município")

        try:
            cache = self.store.get(f"cnes_estabelecimento_{cnes}", url=url, params={"cnes": cnes},
                                   fetcher=lambda: self.http_get(url, 90), validar=conferir)
        except ValueError:
            return ""
        respostas.append({"url": url, "sha256": cache.sha256, "size_bytes": cache.size_bytes,
                          "acquired_at_utc": cache.acquired_at_utc,
                          "served_from_cache": cache.from_cache})
        codigo = json.loads(cache.path.read_text(encoding="utf-8"))["codigo_municipio"]
        return "" if codigo is None else str(codigo)

    def fetch(self, *, codigos: list[str], sem_municipio: bool = False) -> ConnectorResult:
        codigos = [str(c).strip() for c in codigos]
        if not codigos or not all(re.fullmatch(r"\d{4}", c) for c in codigos):
            raise DataValidationError("Informe os códigos de habilitação, com 4 dígitos.")
        codigos = sorted(set(codigos))
        linhas, titulos, respostas = [], {}, []
        for codigo in codigos:
            url = PAGINA.format(codigo=codigo)
            self.avisar(f"Habilitação {codigo}...")
            cache = self.store.get(
                f"cnes_habilitacao_{codigo}", url=url, params={"codigo": codigo},
                fetcher=lambda: self.http_get(url, 180),
                validar=lambda dados: ler_pagina(dados, codigo), suffix=".html")
            titulos[codigo], achadas = ler_pagina(cache.path.read_bytes(), codigo)
            linhas += achadas
            respostas.append({"url": url, "sha256": cache.sha256, "size_bytes": cache.size_bytes,
                              "acquired_at_utc": cache.acquired_at_utc,
                              "served_from_cache": cache.from_cache})
        if not linhas:
            raise DataValidationError("Nenhum estabelecimento com essas habilitações.")
        frame = pd.DataFrame(linhas)
        sem_resposta, divergentes, divergentes_uf = [], [], []
        if not sem_municipio:
            unicos = sorted(frame.cnes.unique())
            municipios = {}
            for posicao, cnes in enumerate(unicos, start=1):
                if posicao % 50 == 1:
                    self.avisar(f"Município dos estabelecimentos: {posicao} de {len(unicos)}...")
                municipios[cnes] = self._municipio(cnes, respostas)
            frame.insert(5, "municipality_code", frame.cnes.map(municipios))
            sem_resposta = [c for c, m in municipios.items() if not m]
            divergentes = sorted(set(frame.cnes[(frame.municipality_code != "") & (
                frame.municipality_code != frame.municipality_code_ficha)]))
            uf_do_codigo = frame.municipality_code.str[:2].map(
                lambda p: _UF_IBGE.get(int(p)) if p else None)
            divergentes_uf = sorted(set(frame.cnes[uf_do_codigo.notna() & (uf_do_codigo != frame.uf)]))
        digestos = [r["sha256"] for r in respostas]
        dataset_id = "cnes_habilitacoes_" + hashlib.sha256(
            f"{codigos}{sem_municipio}".encode()).hexdigest()[:8]
        parametros = {"codigos": codigos, "sem_municipio": sem_municipio}
        provenance = {
            "dataset_id": dataset_id, "institution": self.institution,
            "source_url": PAGINA.format(codigo="{codigo}"), "parameters": parametros,
            "file_sha256": hashlib.sha256("\n".join(digestos).encode()).hexdigest(),
            "file_size_bytes": sum(r["size_bytes"] for r in respostas),
            "acquisition_date_utc": max(r["acquired_at_utc"] for r in respostas),
            "served_from_cache": all(r["served_from_cache"] for r in respostas),
            "respostas": respostas, "titulos": titulos,
            "estabelecimentos_por_codigo": {
                c: int(frame[frame.habilitacao_codigo == c].cnes.nunique()) for c in codigos},
            "estabelecimentos_distintos": int(frame.cnes.nunique()),
            "cnes_sem_municipio_na_api": sem_resposta,
            "cnes_com_municipio_diferente_da_ficha": divergentes,
            "cnes_com_uf_diferente_do_municipio": divergentes_uf,
            "cuidado": "Competência inicial e final são da habilitação, não data de inauguração. "
                       "A lista é a situação na data da consulta, não um histórico.",
        }
        return ConnectorResult(dataset_id, self.institution, provenance["source_url"],
                               parametros, frame, provenance)
