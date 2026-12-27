"""Cidades parecidas: critérios à vista, que a pessoa pode trocar.

A distância é a diferença entre as cidades em cada critério (em escala logarítmica, medida em
desvios-padrão), com o peso escolhido. Parecida nesses critérios não quer dizer parecida em tudo.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from .data import DataValidationError
from .fluxo import acquire_dataset
from .history import record
from .presets import montar_pedido
from .retrato import (COM_LINHAS_ZERADAS, achar_cidade, tabela_de_municipios,
                      zeros_declarados)

CRITERIOS = {
    "populacao": "número de habitantes",
    "pib_por_pessoa": "PIB por pessoa",
    "leitos_por_mil": "leitos de internação por mil habitantes",
    "estabelecimentos_por_mil": "estabelecimentos de saúde por mil habitantes",
    "area_km2": "tamanho do território",
}
PADRAO = ("populacao", "pib_por_pessoa", "leitos_por_mil", "estabelecimentos_por_mil")
_REGIOES = {"1": "Norte", "2": "Nordeste", "3": "Sudeste", "4": "Sul", "5": "Centro-Oeste"}


def _baixado(pasta: Path, apelido: str, fonte: str, http_get, avisar, **pedido) -> pd.DataFrame:
    destino = pasta / "nacional" / apelido
    prontos = sorted(destino.glob("*.origem.json"))
    if not prontos:
        avisar(f"Buscando {apelido.replace('_', ' ')} de todas as cidades...")
        acquire_dataset(fonte, destino, http_get=http_get, avisar=avisar, **pedido)
        prontos = sorted(destino.glob("*.origem.json"))
    csv = prontos[0].with_name(prontos[0].name.replace(".origem.json", ".csv"))
    tabela = pd.read_csv(csv, dtype=str, keep_default_na=False)
    tabela["curto"] = tabela.municipality_code.str[:6]
    return tabela


def _por_cidade(tabela: pd.DataFrame, coluna: str) -> pd.Series:
    numeros = pd.to_numeric(tabela[coluna].replace("", None), errors="coerce")
    return numeros[tabela.curto != ""].groupby(tabela.curto[tabela.curto != ""]).sum(min_count=1)


def indicadores_nacionais(criterios: tuple[str, ...], ano: int, pasta: Path,
                          http_get: Callable | None = None,
                          avisar: Callable[[str], None] | None = None) -> pd.DataFrame:
    """Uma linha por cidade, só com o que os critérios pedem."""
    avisar = avisar or (lambda texto: None)
    cidades = tabela_de_municipios(pasta, http_get)
    quadro = cidades.set_index(cidades.municipality_code.str[:6])[
        ["municipality_code", "municipality_name", "uf"]].copy()

    def tabnet(apelido, ficha):
        fonte, pedido = montar_pedido(ficha, {"anos": str(ano)})
        if ficha == "cnes":
            pedido["coluna"] = None
        if ficha not in COM_LINHAS_ZERADAS:
            return _baixado(pasta, f"{apelido}_{ano}", fonte, http_get, avisar, **pedido)
        tabela = _baixado(pasta, f"{apelido}_{ano}_com_zeros", fonte, http_get, avisar,
                          zeradas=True, **pedido)
        return zeros_declarados(tabela, COM_LINHAS_ZERADAS[ficha])

    populacao = None
    if set(criterios) & {"populacao", "pib_por_pessoa", "leitos_por_mil",
                         "estabelecimentos_por_mil"}:
        populacao = _por_cidade(tabnet("populacao", "populacao"), "populacao")
    if "populacao" in criterios:
        quadro["populacao"] = populacao
    if "pib_por_pessoa" in criterios:
        pib = _baixado(pasta, f"pib_{ano}", "ibge", http_get, avisar, table="5938",
                       variable="37", period=str(ano), value_column="pib_mil_reais")
        quadro["pib_por_pessoa"] = _por_cidade(pib, "pib_mil_reais") * 1000 / populacao
    if "leitos_por_mil" in criterios:
        quadro["leitos_por_mil"] = _por_cidade(tabnet("leitos", "leitos"), "leitos") * 1000 / populacao
    if "estabelecimentos_por_mil" in criterios:
        quadro["estabelecimentos_por_mil"] = _por_cidade(
            tabnet("estabelecimentos", "cnes"), "estabelecimentos") * 1000 / populacao
    if "area_km2" in criterios:
        area = _baixado(pasta, "area", "territorio", http_get, avisar, tabela="area")
        quadro["area_km2"] = _por_cidade(area, "area_km2")
    return quadro.reset_index(drop=True)


def ordenar(quadro: pd.DataFrame, codigo: str, criterios: tuple[str, ...],
            pesos: dict[str, float] | None = None, mesma: str | None = None,
            quantas: int = 10) -> tuple[pd.DataFrame, int]:
    """A cidade pedida e as mais próximas; devolve também quantas ficaram sem comparação."""
    pesos = {c: float((pesos or {}).get(c, 1.0)) for c in criterios}
    if any(p < 0 for p in pesos.values()) or not sum(pesos.values()):
        raise DataValidationError("Os pesos devem ser positivos.")
    alvo = quadro[quadro.municipality_code == codigo]
    sem = [CRITERIOS[c] for c in criterios if alvo[c].isna().any()]
    if alvo.empty or sem:
        raise DataValidationError(
            "A cidade escolhida não tem dado em: " + ", ".join(sem or criterios)
            + ". Tire esse critério ou troque o ano.")
    completas = quadro.dropna(subset=list(criterios))
    faltam = len(quadro) - len(completas)
    escala = np.log1p(completas[list(criterios)].astype(float))
    desvio = escala.std(ddof=0).replace(0, 1)
    padronizado = (escala - escala.mean()) / desvio
    referencia = padronizado.loc[alvo.index[0]]
    peso = pd.Series(pesos)
    distancia = np.sqrt((((padronizado - referencia) ** 2) * peso).sum(axis=1) / peso.sum())
    saida = completas.assign(distancia=distancia)
    if mesma == "uf":
        saida = saida[saida.uf == alvo.uf.iloc[0]]
    elif mesma == "regiao":
        saida = saida[saida.municipality_code.str[0] == codigo[0]]
    elif mesma not in (None, "", "brasil"):
        raise DataValidationError("Compare no mesmo: uf, regiao ou brasil.")
    outras = saida[saida.municipality_code != codigo].sort_values(
        ["distancia", "municipality_code"]).head(quantas)
    return pd.concat([saida[saida.municipality_code == codigo], outras]), faltam


def achar_parecidas(nome: str, uf: str, pasta: str | Path, *, ano: int = 2021,
                    criterios: tuple[str, ...] = PADRAO, pesos: dict | None = None,
                    mesma: str | None = None, quantas: int = 10,
                    http_get: Callable | None = None,
                    avisar: Callable[[str], None] | None = None) -> dict:
    estranhos = [c for c in criterios if c not in CRITERIOS]
    if estranhos or not criterios:
        raise DataValidationError(f"Critérios possíveis: {', '.join(CRITERIOS)}.")
    pasta = Path(pasta).expanduser()
    pasta.mkdir(parents=True, exist_ok=True)
    cidade = achar_cidade(tabela_de_municipios(pasta, http_get), nome, uf)
    quadro = indicadores_nacionais(tuple(criterios), ano, pasta, http_get, avisar)
    lista, faltam = ordenar(quadro, cidade["municipality_code"], tuple(criterios), pesos,
                            mesma, quantas)
    destino = pasta / f"parecidas_{cidade['municipality_code']}.csv"
    numero = 2
    while destino.exists():
        destino = pasta / f"parecidas_{cidade['municipality_code']}-{numero}.csv"
        numero += 1
    lista.to_csv(destino, index=False, encoding="utf-8", float_format="%.4f")
    usados = {c: (pesos or {}).get(c, 1) for c in criterios}
    por_criterio = "; ".join(f"{CRITERIOS[c]}: {int(quadro[c].isna().sum())}"
                             for c in criterios if quadro[c].isna().any())
    linhas = [f"CIDADES PARECIDAS COM {cidade['municipality_name'].upper()} ({uf.upper()}), {ano}",
              "", "Critérios (peso):",
              *[f"- {CRITERIOS[c]} ({p})" for c, p in usados.items()],
              f"Onde procurei: {({'uf': 'no mesmo estado', 'regiao': 'na mesma região'}).get(mesma, 'no Brasil todo')}.",
              f"Cidades sem dado em algum critério, fora da comparação: {faltam}"
              + (f" ({por_criterio})." if faltam else "."),
              *(["Cidade sem leito ou sem estabelecimento entra como zero: é o que o DATASUS "
                 "registra."] if set(criterios) & {"leitos_por_mil", "estabelecimentos_por_mil"}
                else []), ""]
    for posicao, (_, linha) in enumerate(lista.iloc[1:].iterrows(), start=1):
        linhas.append(f"{posicao}. {linha.municipality_name} ({linha.uf}) — "
                      f"distância {linha.distancia:.2f}")
    linhas += ["", "Quanto menor a distância, mais parecidas nesses critérios (só neles)."]
    texto = "\n".join(linhas) + "\n"
    resumo = destino.with_suffix(".txt")
    resumo.write_text(texto, encoding="utf-8")
    record("parecidas", outputs=[destino, resumo], parameters={
        "cidade": cidade["municipality_code"], "ano": ano, "criterios": usados,
        "mesma": mesma or "brasil", "quantas": quantas})
    colunas = ["municipality_code", "municipality_name", "uf"]
    return {"cidade": cidade, "tabela": str(destino.resolve()), "texto": texto,
            "cidades": lista[colunas].to_dict("records")}
