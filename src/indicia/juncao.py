"""Junção com diagnóstico: dizer antes o que vai acontecer, e só juntar com o sim.

A regra é uma só: ficam todas as linhas do primeiro arquivo, e o segundo precisa ter
no máximo uma linha por código. Assim nenhuma linha é multiplicada.
"""
from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .data import DataValidationError, merge_explicit
from .history import record
from .perfil import ler_como_texto, parece_ano, parece_data, parece_municipio

PODE, CUIDADO, NAO = "pode juntar", "pode juntar, com cuidado", "não junte"


@dataclass(frozen=True)
class Chave:
    """Colunas usadas em cada arquivo; ``municipio6`` compara só os 6 primeiros dígitos."""
    primeiro: tuple[str, ...]
    segundo: tuple[str, ...]
    municipio6: bool = False

    def descricao(self) -> str:
        return " + ".join(a if a == b else f"{a} = {b}"
                          for a, b in zip(self.primeiro, self.segundo))


def _texto(coluna: pd.Series) -> pd.Series:
    return coluna.astype("string").fillna("").str.strip()


def _colunas(tabela: pd.DataFrame, teste) -> list[str]:
    achadas = []
    for nome in map(str, tabela.columns):
        valores = _texto(tabela[nome])
        if teste(nome, valores[valores != ""]):
            achadas.append(nome)
    return achadas


def _anos(tabela: pd.DataFrame) -> set[str]:
    anos: set[str] = set()
    for nome in map(str, tabela.columns):
        valores = _texto(tabela[nome])
        valores = valores[valores != ""]
        # datas de nascimento não dizem o período dos dados
        if re.search("nasc|birth", nome, re.IGNORECASE):
            continue
        if parece_ano(nome, valores):
            anos |= set(valores.str[:4])
        elif parece_data(nome, valores):
            achados = valores.str.extract(r"^((?:19|20)\d\d)-|((?:19|20)\d\d)$")
            anos |= set(achados[0].fillna(achados[1]).dropna())
    return anos


def _valores_da_chave(tabela: pd.DataFrame, colunas: tuple[str, ...], seis: bool,
                      municipios: set[str]) -> pd.Series:
    """Uma chave por linha; vazia quando qualquer parte está vazia."""
    partes = []
    for nome in colunas:
        parte = _texto(tabela[nome])
        if seis and nome in municipios:
            parte = parte.str[:6]
        partes.append(parte)
    chave = partes[0]
    vazia = partes[0] == ""
    for parte in partes[1:]:
        chave = chave + "\x1f" + parte
        vazia |= parte == ""
    return chave.mask(vazia, "")


def chaves_candidatas(primeiro: pd.DataFrame, segundo: pd.DataFrame) -> list[Chave]:
    municipios_1 = _colunas(primeiro, parece_municipio)
    municipios_2 = _colunas(segundo, parece_municipio)
    anos_1, anos_2 = _colunas(primeiro, parece_ano), _colunas(segundo, parece_ano)
    candidatas = []
    for a in municipios_1:
        for b in municipios_2:
            larguras = {len(v) for v in _texto(primeiro[a]) if v} | {
                len(v) for v in _texto(segundo[b]) if v}
            candidatas.append(Chave((a,), (b,), larguras == {6, 7}))
    nomes_2 = {str(c).casefold(): str(c) for c in segundo.columns}
    for a in map(str, primeiro.columns):
        b = nomes_2.get(a.casefold())
        identificador = re.search(r"(^|_)(id|cod|codigo|code|uf|data|date)", a, re.IGNORECASE)
        if b and identificador and a not in municipios_1:
            candidatas.append(Chave((a,), (b,)))
    # município + ano quando o segundo arquivo repete o município em vários anos
    if anos_1 and anos_2 and segundo[anos_2[0]].nunique() > 1:
        candidatas = [Chave((*c.primeiro, anos_1[0]), (*c.segundo, anos_2[0]), c.municipio6)
                      for c in candidatas
                      if c.primeiro[0] != anos_1[0]] + candidatas
    return candidatas


def diagnosticar(primeiro: pd.DataFrame, segundo: pd.DataFrame, chave: Chave) -> dict:
    for tabela, colunas, qual in ((primeiro, chave.primeiro, "primeiro"),
                                  (segundo, chave.segundo, "segundo")):
        faltam = [c for c in colunas if c not in tabela.columns]
        if faltam:
            raise DataValidationError(f"O {qual} arquivo não tem a coluna {', '.join(faltam)}.")
    municipios_1 = set(_colunas(primeiro, parece_municipio))
    municipios_2 = set(_colunas(segundo, parece_municipio))
    a = _valores_da_chave(primeiro, chave.primeiro, chave.municipio6, municipios_1)
    b = _valores_da_chave(segundo, chave.segundo, chave.municipio6, municipios_2)
    contagem_b = b[b != ""].value_counts()
    casadas = a.isin(contagem_b.index)
    repeticoes = a[casadas].map(contagem_b)
    linhas_depois = int(len(a) - casadas.sum() + repeticoes.sum())
    repetidas_2 = bool((contagem_b > 1).any())
    repetidas_1 = bool(a[a != ""].duplicated().any())
    anos_1, anos_2 = _anos(primeiro), _anos(segundo)
    nas_chaves = set(chave.segundo)
    colunas_repetidas = [str(c) for c in segundo.columns
                         if c in primeiro.columns and c not in nas_chaves]
    cardinalidade = ("muitos para muitos" if repetidas_1 and repetidas_2 else
                     "um para muitos" if repetidas_2 else
                     "muitos para um" if repetidas_1 else "um para um")
    motivos, avisos = [], []
    if not casadas.any():
        motivos.append("nenhum código do primeiro arquivo aparece no segundo")
    if repetidas_2:
        motivos.append(f"o segundo arquivo repete códigos: as linhas passariam de {len(a)} para "
                       f"{linhas_depois}. Resuma-o a uma linha por código antes")
    if anos_1 and anos_2 and not anos_1 & anos_2:
        motivos.append(f"os períodos não se cruzam ({_faixa(anos_1)} e {_faixa(anos_2)})")
    elif anos_1 and anos_2 and anos_1 != anos_2:
        avisos.append(f"períodos diferentes ({_faixa(anos_1)} e {_faixa(anos_2)})")
    sem_par = int((~casadas).sum())
    if casadas.any() and sem_par:
        avisos.append(f"{sem_par} linhas do primeiro ficarão sem informação do segundo")
    if chave.municipio6:
        avisos.append("um arquivo usa código de 6 dígitos e o outro de 7; comparo os 6 primeiros")
    if colunas_repetidas:
        avisos.append("colunas com o mesmo nome nos dois ganharão o final _2")
    municipal = chave.primeiro[0] in municipios_1
    return {
        "chave": chave, "linhas_primeiro": len(a), "linhas_segundo": len(b),
        "linhas_com_par": int(casadas.sum()), "linhas_sem_par": sem_par,
        "codigos_sem_par_primeiro": int((~pd.Index(a[a != ""].unique()).isin(contagem_b.index)).sum()),
        "codigos_sem_par_segundo": int((~contagem_b.index.isin(a)).sum()),
        "vazios_primeiro": int((a == "").sum()), "vazios_segundo": int((b == "").sum()),
        "linhas_depois": linhas_depois, "cardinalidade": cardinalidade,
        "colunas_repetidas": colunas_repetidas, "periodo_primeiro": sorted(anos_1),
        "periodo_segundo": sorted(anos_2), "municipal": municipal,
        "motivos": motivos, "avisos": avisos,
        "veredito": NAO if motivos else CUIDADO if avisos else PODE,
    }


def _faixa(anos: set[str]) -> str:
    return min(anos) if len(anos) == 1 else f"{min(anos)} a {max(anos)}"


def sugerir(primeiro: pd.DataFrame, segundo: pd.DataFrame) -> list[dict]:
    """Diagnósticos das chaves candidatas, os melhores primeiro."""
    diagnosticos = [diagnosticar(primeiro, segundo, c) for c in chaves_candidatas(primeiro, segundo)]
    return sorted(diagnosticos, key=lambda d: (d["veredito"] == NAO, -d["linhas_com_par"]))


def telas_da_juncao(d: dict) -> list[str]:
    o_que = "Municípios" if d["municipal"] else "Códigos"
    linhas = [
        f"Ligação pela coluna: {d['chave'].descricao()} ({d['cardinalidade']}).",
        f"Linhas com par: {d['linhas_com_par']} de {d['linhas_primeiro']}.",
        f"{o_que} sem par: {d['codigos_sem_par_primeiro']} só no primeiro, "
        f"{d['codigos_sem_par_segundo']} só no segundo.",
        f"Se juntar: {d['linhas_depois']} linhas (hoje são {d['linhas_primeiro']}).",
        f"Conclusão: {d['veredito'].upper()}.",
    ]
    linhas += [f"- Por quê: {m}." for m in d["motivos"]]
    linhas += [f"- Atenção: {a}." for a in d["avisos"]]
    return linhas[:12]


def juntar(primeiro: str | Path, segundo: str | Path, saida: str | Path, chave: Chave) -> dict:
    """Grava a junção em um CSV novo. Recusa quando o diagnóstico diz para não juntar."""
    destino = Path(saida).expanduser()
    if destino.suffix.lower() != ".csv":
        raise DataValidationError("O arquivo de saída deve terminar em .csv.")
    if destino.exists():
        raise DataValidationError(f"O arquivo de saída já existe: {destino}")
    a, b = ler_como_texto(primeiro), ler_como_texto(segundo)
    a.columns, b.columns = a.columns.map(str), b.columns.map(str)
    d = diagnosticar(a, b, chave)
    if d["veredito"] == NAO:
        raise DataValidationError("Não juntei: " + "; ".join(d["motivos"]) + ".")
    k = "__indicia_chave__"
    esquerda = a.assign(**{k: _valores_da_chave(a, chave.primeiro, chave.municipio6,
                                                set(_colunas(a, parece_municipio)))})
    direita = b.assign(**{k: _valores_da_chave(b, chave.segundo, chave.municipio6,
                                               set(_colunas(b, parece_municipio)))})
    direita = direita[direita[k] != ""]
    # códigos vazios do primeiro nunca casam: o segundo não tem chave vazia
    nomes, usados = {}, set(a.columns)
    for coluna in b.columns:
        if coluna in chave.segundo:
            continue
        novo, numero = coluna, 2
        while novo in usados:
            novo, numero = f"{coluna}_{numero}", numero + 1
        usados.add(novo)
        nomes[coluna] = novo
    direita = direita[[k, *nomes]].rename(columns=nomes)
    junta, _ = merge_explicit(esquerda, direita, on=[k], how="left", validate="many_to_one",
                              require_all_matches=False)
    junta = junta.drop(columns=k)
    destino.parent.mkdir(parents=True, exist_ok=True)
    descritor, temporario = tempfile.mkstemp(prefix=".juncao.", suffix=".part", dir=destino.parent)
    os.close(descritor)
    try:
        junta.to_csv(temporario, index=False, encoding="utf-8")
        try:
            os.link(temporario, destino)
        except FileExistsError as exc:
            raise DataValidationError(f"O arquivo de saída já existe: {destino}") from exc
        except OSError:
            with open(temporario, "rb") as origem, open(destino, "xb") as final:
                final.write(origem.read())
    finally:
        Path(temporario).unlink(missing_ok=True)
    record("juncao", inputs=[primeiro, segundo], outputs=[destino], parameters={
        "chave_primeiro": chave.primeiro, "chave_segundo": chave.segundo,
        "municipio_6_digitos": chave.municipio6, "tipo": "todas as linhas do primeiro",
        "linhas_com_par": d["linhas_com_par"], "linhas_sem_par": d["linhas_sem_par"]})
    return {"saida": str(destino.resolve()), "linhas": int(len(junta)),
            "colunas": int(junta.shape[1]), "diagnostico": d}


def nome_de_saida(primeiro: str | Path) -> Path:
    arquivo = Path(primeiro).expanduser()
    destino = arquivo.with_name(f"{arquivo.stem}.junto.csv")
    numero = 2
    while destino.exists():
        destino = arquivo.with_name(f"{arquivo.stem}.junto-{numero}.csv")
        numero += 1
    return destino


__all__ = ["Chave", "chaves_candidatas", "diagnosticar", "juntar", "nome_de_saida", "sugerir",
           "telas_da_juncao"]
