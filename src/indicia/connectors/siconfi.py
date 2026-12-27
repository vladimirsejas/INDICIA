"""Gasto municipal por função orçamentária (SICONFI, Tesouro Nacional, DCA Anexo I-E).

A API responde um município e um ano por pedido. O que já veio fica no cache: se parar no
meio, rodar de novo continua de onde estava.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Callable

import pandas as pd

from ..data import IBGE_UF_CODES, DataValidationError
from ..sources import DataStore, _http_get
from .base import Capabilities, ConnectorResult
from .tabnet import SemRegistro
from .territorio import TerritorioConnector

API = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/dca"
_UF = dict(zip((11, 12, 13, 14, 15, 16, 17, 21, 22, 23, 24, 25, 26, 27, 28, 29, 31, 32, 33, 35,
                41, 42, 43, 50, 51, 52, 53),
               "RO AC AM RR PA AP TO MA PI CE RN PB PE AL SE BA MG ES RJ SP PR SC RS MS MT GO DF"
               .split()))


ANEXOS = {"I-E": "siconfi_despesa_funcao", "I-C": "siconfi_receita"}


def _url(codigo: str, ano: int, quadro: str = "I-E") -> str:
    anexo = f"Anexo%20{quadro}" if ano == 2013 else f"DCA-Anexo%20{quadro}"
    return f"{API}?an_exercicio={ano}&no_anexo={anexo}&id_ente={codigo}"


def ler_resposta(dados: bytes) -> list[dict]:
    pagina = json.loads(dados.decode("utf-8"))
    if not isinstance(pagina, dict) or not isinstance(pagina.get("items"), list):
        raise DataValidationError("A resposta do SICONFI não traz a lista de contas.")
    if pagina.get("hasMore"):
        raise DataValidationError("A resposta do SICONFI veio em mais de uma página.")
    if not pagina["items"]:
        raise SemRegistro("Sem declaração.")
    return pagina["items"]


class SiconfiConnector:
    institution = "Tesouro Nacional — SICONFI"
    capabilities = Capabilities("siconfi", ("anos",), ("ufs", "codigos", "funcoes"),
                                "uma linha por município, ano, coluna e conta")

    def __init__(self, store: DataStore, http_get: Callable = _http_get,
                 avisar: Callable[[str], None] | None = None):
        self.store, self.http_get = store, http_get
        self.avisar = avisar or (lambda texto: None)

    def fetch(self, *, anos: list[int], ufs: list[str] | None = None,
              codigos: list[str] | None = None, funcoes: list[str] | None = None,
              anexo: str = "I-E") -> ConnectorResult:
        if anexo not in ANEXOS:
            raise DataValidationError("Anexo da DCA: I-E (despesas) ou I-C (receitas).")
        anos = sorted(set(anos))
        codigos = sorted({str(c).strip() for c in codigos or []})
        funcoes = [str(f).strip().zfill(2) for f in funcoes or []]
        if not anos:
            raise DataValidationError("Informe pelo menos um ano.")
        if not all(re.fullmatch(r"\d{7}", c) and int(c[:2]) in IBGE_UF_CODES for c in codigos):
            raise DataValidationError("Informe os municípios com o código de 7 dígitos do IBGE.")
        pedidos = codigos
        if not pedidos:
            todos = TerritorioConnector(self.store, self.http_get).fetch(tabela="municipios").frame
            manter = ~todos.municipality_code.str.startswith("53")
            if ufs:
                manter &= todos.uf.isin(ufs)
            pedidos = list(todos.municipality_code[manter])
        linhas, respostas, sem_declaracao = [], [], []
        total = len(pedidos) * len(anos)
        feito = 0
        for ano in anos:
            for codigo in pedidos:
                if feito % 100 == 0:
                    self.avisar(f"SICONFI: {feito} de {total}...")
                feito += 1
                url = _url(codigo, ano, anexo)
                try:
                    cache = self.store.get(
                        "siconfi_dca", url=url, params={"ente": codigo, "ano": ano, "anexo": anexo},
                        fetcher=lambda: self.http_get(url, 120), validar=ler_resposta)
                except DataValidationError as exc:
                    if isinstance(exc.__cause__, SemRegistro):
                        sem_declaracao.append(f"{codigo} {ano}")
                        continue
                    raise
                respostas.append({"sha256": cache.sha256, "size_bytes": cache.size_bytes,
                                  "acquired_at_utc": cache.acquired_at_utc,
                                  "served_from_cache": cache.from_cache})
                for item in ler_resposta(cache.path.read_bytes()):
                    conta = str(item["conta"]).strip()
                    funcao = re.match(r"(\d\d) - ", conta)
                    funcao = funcao.group(1) if funcao else ""
                    if funcoes and funcao not in funcoes:
                        continue
                    linhas.append({
                        "municipality_code": codigo, "uf": _UF[int(codigo[:2])],
                        "reference_year": ano, "coluna": item["coluna"], "funcao_codigo": funcao,
                        "conta": conta, "cod_conta": item.get("cod_conta", ""),
                        "valor_reais": item.get("valor")})
        if not linhas:
            raise DataValidationError("Nenhuma declaração com essas contas no SICONFI.")
        frame = pd.DataFrame(linhas)
        parametros = {"anos": anos, "ufs": ufs or [], "codigos": codigos, "funcoes": funcoes,
                      "anexo": anexo}
        dataset_id = ANEXOS[anexo] + "_" + hashlib.sha256(
            repr(parametros).encode()).hexdigest()[:8]
        digestos = [r["sha256"] for r in respostas]
        provenance = {
            "dataset_id": dataset_id, "institution": self.institution, "source_url": API,
            "parameters": parametros, "value_column": "valor_reais",
            "file_sha256": hashlib.sha256("\n".join(digestos).encode()).hexdigest(),
            "file_size_bytes": sum(r["size_bytes"] for r in respostas),
            "acquisition_date_utc": max(r["acquired_at_utc"] for r in respostas),
            "served_from_cache": all(r["served_from_cache"] for r in respostas),
            "respostas": respostas, "pedidos": total, "sem_declaracao": sem_declaracao,
            "distrito_federal": "" if codigos else "Não consultado: declara como estado.",
            "cuidado": "Valores correntes, como declarados pelo município; sem correção pela "
                       "inflação. Município sem declaração não aparece e não vale zero.",
        }
        return ConnectorResult(dataset_id, self.institution, API, parametros, frame, provenance)
