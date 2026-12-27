"""IDEB por município (planilhas de divulgação do INEP; nenhum microdado)."""
from __future__ import annotations

import hashlib
import io
import re
import zipfile
from typing import Callable

import pandas as pd

from ..data import DataValidationError
from ..sources import DataStore, _http_get
from .base import Capabilities, ConnectorResult

EDICAO = 2025
URL = "https://download.inep.gov.br/ideb/resultados/divulgacao_{etapa}_municipios_{edicao}.zip"
ETAPAS = ("anos_iniciais", "anos_finais", "ensino_medio")


def _conferir_zip(dados: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(dados)) as arquivo:
        if sum(n.lower().endswith(".xlsx") for n in arquivo.namelist()) != 1:
            raise DataValidationError("O pacote do IDEB deve ter uma planilha .xlsx.")


def ler_planilha(dados: bytes, municipios: set[str]) -> pd.DataFrame:
    from openpyxl import load_workbook

    with zipfile.ZipFile(io.BytesIO(dados)) as arquivo:
        nome = next(n for n in arquivo.namelist() if n.lower().endswith(".xlsx"))
        livro = load_workbook(io.BytesIO(arquivo.read(nome)), read_only=True, data_only=True)
    linhas = livro.active.iter_rows(values_only=True)
    for cabecalho in linhas:
        if "CO_MUNICIPIO" in cabecalho:
            break
    else:
        raise DataValidationError("A planilha do IDEB não tem a coluna CO_MUNICIPIO.")
    posicao = {str(n): i for i, n in enumerate(cabecalho) if n}
    anos = {int(m.group(1)): i for n, i in posicao.items()
            if (m := re.fullmatch(r"VL_OBSERVADO_(\d{4})", n))}
    if "REDE" not in posicao or not anos:
        raise DataValidationError("A planilha do IDEB mudou de formato.")
    registros = []
    for linha in linhas:
        codigo = str(linha[posicao["CO_MUNICIPIO"]] or "").strip().split(".")[0]
        rede = str(linha[posicao["REDE"]] or "").strip()
        if not re.fullmatch(r"\d{7}", codigo) or not rede:
            continue
        if municipios and codigo not in municipios:
            continue
        for ano, i in sorted(anos.items()):
            texto = "" if linha[i] is None else str(linha[i]).strip()
            try:
                valor = float(texto.replace(",", "."))
            except ValueError:
                valor = None
            registros.append({"municipality_code": codigo, "rede": rede, "reference_year": ano,
                              "ideb": valor, "ideb_fonte": texto})
    return pd.DataFrame(registros)


class IdebConnector:
    institution = "INEP — IDEB"
    capabilities = Capabilities("ideb", ("etapa",), ("municipios",),
                                "uma linha por município, rede e edição")

    def __init__(self, store: DataStore, http_get: Callable = _http_get):
        self.store, self.http_get = store, http_get

    def fetch(self, *, etapa: str = "anos_iniciais",
              municipios: list[str] | None = None) -> ConnectorResult:
        if etapa not in ETAPAS:
            raise DataValidationError("Etapa: anos_iniciais, anos_finais ou ensino_medio.")
        url = URL.format(etapa=etapa, edicao=EDICAO)
        cache = self.store.get(f"inep_ideb_{etapa}", url=url, params={"etapa": etapa},
                               fetcher=lambda: self.http_get(url, 600), validar=_conferir_zip,
                               suffix=".zip")
        cidades = sorted(set(municipios or []))
        frame = ler_planilha(cache.path.read_bytes(), set(cidades))
        if frame.empty:
            raise DataValidationError("O IDEB não tem esses municípios.")
        frame.insert(1, "etapa", etapa)
        parametros = {"etapa": etapa, "edicao": EDICAO, "municipios": cidades}
        dataset_id = "inep_ideb_" + hashlib.sha256(repr(parametros).encode()).hexdigest()[:8]
        provenance = {
            "dataset_id": dataset_id, "institution": self.institution, "source_url": url,
            "parameters": parametros, "value_column": "ideb", "file_sha256": cache.sha256,
            "file_size_bytes": cache.size_bytes, "acquisition_date_utc": cache.acquired_at_utc,
            "served_from_cache": cache.from_cache,
            "cuidado": "O IDEB sai a cada dois anos. Célula sem número fica vazia; o texto da "
                       "fonte fica em ideb_fonte.",
        }
        return ConnectorResult(dataset_id, self.institution, url, parametros, frame, provenance)
