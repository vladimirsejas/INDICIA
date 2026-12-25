"""O que mudou entre duas versões de um arquivo. Só contagens e nomes de colunas."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import pandas as pd

from .perfil import ler_como_texto


def _normal(coluna: pd.Series) -> pd.Series:
    # "7" e "7.0" são o mesmo número gravado de dois jeitos; "007" continua diferente
    return (coluna.astype("string").fillna("").str.strip()
            .str.replace(r"^(-?(?:0|[1-9]\d*))\.0+$", r"\1", regex=True))


def _tipo(valores: pd.Series) -> str:
    presentes = valores[valores != ""]
    if presentes.empty:
        return "vazia"
    if presentes.str.fullmatch(r"0\d+").any():
        return "código (com zero à esquerda)"
    if presentes.str.fullmatch(r"-?\d+").all():
        return "número inteiro"
    if presentes.str.fullmatch(r"-?\d+([.,]\d+)?").all():
        return "número decimal"
    if presentes.str.fullmatch(r"\d{4}-\d{2}-\d{2}([ T].*)?|\d{1,2}/\d{1,2}/\d{4}").all():
        return "data"
    return "texto"


def comparar(antigo: str | Path, novo: str | Path) -> dict:
    a, b = ler_como_texto(antigo), ler_como_texto(novo)
    a.columns, b.columns = a.columns.map(str), b.columns.map(str)
    a = pd.DataFrame({c: _normal(a[c]) for c in a.columns}, index=a.index)
    b = pd.DataFrame({c: _normal(b[c]) for c in b.columns}, index=b.index)
    comuns = sorted(set(a.columns) & set(b.columns))

    def linhas(tabela: pd.DataFrame) -> Counter:
        if not comuns:
            return Counter()
        return Counter(pd.util.hash_pandas_object(tabela[comuns], index=False).tolist())

    antes, depois = linhas(a), linhas(b)
    tipos = [(c, _tipo(a[c]), _tipo(b[c])) for c in comuns]
    resultado = {
        "antigo": Path(antigo).name, "novo": Path(novo).name,
        "linhas_antes": len(a), "linhas_depois": len(b),
        "colunas_entraram": [c for c in b.columns if c not in set(a.columns)],
        "colunas_sairam": [c for c in a.columns if c not in set(b.columns)],
        "tipos_mudaram": [t for t in tipos if t[1] != t[2] and "vazia" not in t[1:]],
        "esvaziaram": [c for c, x, y in tipos if y == "vazia" and x != "vazia"],
        "linhas_entraram": sum((depois - antes).values()) if comuns else len(b),
        "linhas_sairam": sum((antes - depois).values()) if comuns else len(a),
        "colunas_comparadas": len(comuns),
    }
    resultado["igual"] = not any(resultado[k] for k in (
        "colunas_entraram", "colunas_sairam", "tipos_mudaram", "esvaziaram",
        "linhas_entraram", "linhas_sairam"))
    return resultado


def telas_das_mudancas(r: dict) -> list[str]:
    def lista(nomes: list[str]) -> str:
        resto = len(nomes) - 4
        return (", ".join(nomes[:4]) + (f" e mais {resto}" if resto > 0 else "")) or "nenhuma"

    linhas = [f"Comparando {r['antigo']} (antes) com {r['novo']} (depois)."]
    if r["igual"]:
        return linhas + ["Nada mudou no conteúdo. Ordem das linhas e das colunas não conta."]
    if not r["colunas_comparadas"]:
        linhas.append("Atenção: não há nenhuma coluna em comum. Parecem ser coisas diferentes, "
                      "não duas versões do mesmo arquivo.")
    linhas += [
        f"Linhas: {r['linhas_antes']} antes, {r['linhas_depois']} depois.",
        f"Linhas que entraram: {r['linhas_entraram']}. Que saíram: {r['linhas_sairam']}.",
        f"Colunas que entraram: {lista(r['colunas_entraram'])}.",
        f"Colunas que saíram: {lista(r['colunas_sairam'])}.",
        f"Colunas que mudaram de tipo: {lista([t[0] for t in r['tipos_mudaram']])}.",
    ]
    if r["esvaziaram"]:
        linhas.append(f"Colunas que ficaram vazias: {lista(r['esvaziaram'])}.")
    linhas.append("Uma linha alterada conta como uma que saiu e uma que entrou.")
    return linhas[:12]


def salvar_comparacao(antigo: str | Path, novo: str | Path) -> dict:
    """Grava <novo>.mudancas.txt sem sobrescrever."""
    r = comparar(antigo, novo)
    arquivo = Path(novo).expanduser()
    destino = arquivo.with_name(f"{arquivo.stem}.mudancas.txt")
    numero = 2
    while destino.exists():
        destino = arquivo.with_name(f"{arquivo.stem}.mudancas-{numero}.txt")
        numero += 1
    texto = ["O QUE MUDOU", "", *telas_das_mudancas(r), "",
             f"Colunas comparadas linha a linha: {r['colunas_comparadas']}."]
    for titulo, chave in (("Entraram", "colunas_entraram"), ("Saíram", "colunas_sairam")):
        texto += [f"{titulo}: {nome}" for nome in r[chave]]
    texto += [f"Tipo de {c}: de {x} para {y}." for c, x, y in r["tipos_mudaram"]]
    with destino.open("x", encoding="utf-8", newline="\n") as saida:
        saida.write("\n".join(texto) + "\n")
    return {"relatorio": str(destino.resolve()), "tela": telas_das_mudancas(r), "resultado": r}
