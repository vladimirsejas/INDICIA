"""Retrato de uma cidade: várias fontes, ano a ano, pelo mesmo caminho de sempre.

Cada bloco é um download comum (``fluxo.acquire_dataset``) recortado para as cidades pedidas,
reduzido a uma linha por cidade e ano e juntado pela ``juncao.montar_grade``. O que não vem
fica vazio e é dito no resumo. Nada aqui aponta causa.
"""
from __future__ import annotations

import difflib
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

import pandas as pd

from .acquisition import AcquisitionError
from .data import DataValidationError
from .fluxo import acquire_dataset, save_connector_result
from .juncao import _nome_simples, montar_grade
from .presets import montar_pedido

_CHAVE = ["municipality_code", "reference_year"]
ERROS = (DataValidationError, AcquisitionError, OSError, ValueError, KeyError)


# ---------------------------------------------------------------- achar a cidade

def tabela_de_municipios(pasta: Path, http_get: Callable | None = None) -> pd.DataFrame:
    destino = pasta / "municipios"
    arquivo = destino / "ibge_municipios.csv"
    if not arquivo.is_file():
        acquire_dataset("territorio", destino, http_get=http_get, tabela="municipios")
    return pd.read_csv(arquivo, dtype=str, keep_default_na=False)


# o que leigos escrevem quando entendem que a pergunta é sobre o assunto
_ASSUNTOS = frozenset(
    "assunto assuntos escola escolas educacao ensino ideb saude hospital hospitais leitos upa "
    "dengue mortes obitos nascimentos economia pib emprego empregos empresas trabalho populacao "
    "habitantes moradores contas receita gastos impostos dinheiro bolsa familia".split())
_LIGACOES = frozenset("a as o os de da do das dos e sobre publicas publica".split())


def e_assunto(texto: str) -> bool:
    """A resposta é só um assunto ("ESCOLAS", "as contas"), não um nome?"""
    palavras = [p for p in _nome_simples(texto).split() if p not in _LIGACOES]
    return bool(palavras) and all(p in _ASSUNTOS for p in palavras)


def explicar_assunto(texto: str) -> str:
    return (f"\"{texto.strip()}\" é um assunto, e aqui vai o NOME DE UMA CIDADE (exemplo: Rio "
            "Claro). Não precisa escolher assunto: todos vêm juntos.")


def nomes_parecidos(nomes: list[str], pedido: str, quantos: int = 5) -> list[str]:
    """Nomes oficiais próximos do que foi escrito (erro de digitação ou pedaço do nome)."""
    simples: dict[str, str] = {}
    for nome in nomes:
        simples.setdefault(_nome_simples(nome), nome)
    alvo = _nome_simples(pedido)
    achados = difflib.get_close_matches(alvo, list(simples), n=quantos, cutoff=0.7)
    if len(alvo) >= 4:
        achados += sorted(n for n in simples if alvo in n and n not in achados)
    return [simples[n] for n in achados[:quantos]]


def achar_cidade(tabela: pd.DataFrame, nome: str, uf: str) -> dict:
    """Só o nome oficial (sem exigir acento ou maiúscula); na dúvida, pergunta em vez de chutar."""
    uf = uf.strip().upper()
    do_estado = tabela[tabela.uf == uf]
    if do_estado.empty:
        raise DataValidationError(f"Não conheço o estado {uf!r}. Use a sigla, como SP.")
    pedido = _nome_simples(nome)
    nomes = {_nome_simples(n): n for n in do_estado.municipality_name}
    if pedido not in nomes:
        if e_assunto(nome):
            raise DataValidationError(explicar_assunto(nome))
        parecidos = nomes_parecidos(list(do_estado.municipality_name), nome)
        dica = f" Você quis dizer: {', '.join(parecidos)}?" if parecidos else ""
        raise DataValidationError(f"Não achei a cidade {nome!r} em {uf}.{dica}")
    linha = do_estado[do_estado.municipality_name == nomes[pedido]].iloc[0]
    return {"municipality_code": linha.municipality_code,
            "municipality_name": linha.municipality_name, "uf": uf}


# ---------------------------------------------------------------- blocos de informação

def _numero(coluna: pd.Series) -> pd.Series:
    return pd.to_numeric(coluna.replace("", None), errors="coerce")


def _soma(df: pd.DataFrame, valor: str, nome: str) -> pd.DataFrame:
    """Uma linha por cidade e ano; só há soma onde a fonte escreveu algum número."""
    df = df.assign(_v=_numero(df[valor]))
    return (df.groupby(_CHAVE, as_index=False)["_v"].sum(min_count=1)
            .rename(columns={"_v": nome}))


# Contagens de estrutura: o TabNet esconde a cidade que tem zero. Pedimos as linhas zeradas,
# em que a própria fonte escreve "-" (legenda: "Dado numérico igual a 0").
COM_LINHAS_ZERADAS = {"leitos": "leitos", "cnes": "estabelecimentos"}


def zeros_declarados(df: pd.DataFrame, coluna: str) -> pd.DataFrame:
    """Só o "-" escrito pela fonte vira 0; cidade ausente ou outro texto continua vazio."""
    return df.assign(**{coluna: df[coluna].mask(df[f"{coluna}_fonte"] == "-", "0")})


def _por_categoria(df: pd.DataFrame, categoria: str, valor: str, prefixo: str) -> pd.DataFrame:
    df = df.assign(_v=_numero(df[valor]))
    aberta = df.groupby([*_CHAVE, categoria])["_v"].sum(min_count=1).unstack(categoria)
    aberta.columns = [f"{prefixo}: {c}" for c in aberta.columns]
    return aberta.reset_index()


def _colunas(*nomes: str):
    return lambda df: df[[*_CHAVE, *nomes]]


def _receita(df: pd.DataFrame) -> pd.DataFrame:
    brutas = df[df.coluna == "Receitas Brutas Realizadas"]
    partes = None
    for nome, comeco in (("receita_total", "TOTAL DAS RECEITAS"),
                         ("receita_impostos_e_taxas", "1.1.0.0.00.0.0"),
                         ("transferencias_correntes", "1.7.0.0.00.0.0")):
        parte = _soma(brutas[brutas.conta.str.startswith(comeco)], "valor_reais", nome)
        partes = parte if partes is None else partes.merge(parte, on=_CHAVE, how="outer")
    return partes


def _gasto(df: pd.DataFrame) -> pd.DataFrame:
    empenhadas = df[(df.coluna == "Despesas Empenhadas") & (df.funcao_codigo == "10")]
    return _soma(empenhadas, "valor_reais", "gasto_em_saude_reais")


def _ideb(etapa: str):
    def resumir(df: pd.DataFrame) -> pd.DataFrame:
        return _por_categoria(df[df.ideb != ""], "rede", "ideb", f"IDEB {etapa.replace('_', ' ')}")

    return resumir


@dataclass(frozen=True)
class Bloco:
    nome: str
    fonte: str          # nome do comando "indicia baixar"
    resumir: Callable
    extras: tuple = ()  # respostas além de anos e cidade


BLOCOS = (
    Bloco("populacao", "populacao", lambda d: _soma(d, "populacao", "populacao")),
    Bloco("pib", "pib", _colunas("pib_mil_reais")),
    Bloco("nascidos", "nascidos", lambda d: _soma(d, "nascidos_vivos", "nascidos_vivos")),
    Bloco("obitos", "obitos", lambda d: _soma(d, "obitos", "obitos")),
    Bloco("obitos_infantis", "obitos-infantis",
          lambda d: _soma(d, "obitos_infantis", "obitos_infantis")),
    Bloco("obitos_externos", "obitos-violentos",
          lambda d: _por_categoria(d, "grande_grupo_cid10", "obitos", "óbitos por causa externa")),
    Bloco("dengue", "dengue", lambda d: _soma(d, "casos", "casos_de_dengue")),
    Bloco("emprego", "emprego", lambda d: d.drop(columns=[c for c in d if c.startswith("uf")])),
    Bloco("bolsa_familia", "bolsa-familia",
          _colunas("beneficios_dezembro", "valor_dezembro_mil_reais")),
    Bloco("receita", "receita", _receita),
    Bloco("gasto_saude", "gasto", _gasto, (("funcao", "10"),)),
    Bloco("leitos", "leitos", lambda d: _soma(d, "leitos", "leitos_de_internacao")),
    Bloco("estabelecimentos", "cnes",
          lambda d: _soma(d, "estabelecimentos", "estabelecimentos_de_saude")),
    Bloco("atendimentos_upa", "sia",
          lambda d: _soma(d, "quantidade", "atendimento_medico_em_upa"),
          (("procedimento", "0301060096"),)),
    Bloco("ideb_iniciais", "ideb", _ideb("anos_iniciais"), (("etapa", "anos_iniciais"),)),
    Bloco("ideb_finais", "ideb", _ideb("anos_finais"), (("etapa", "anos_finais"),)),
)
NOMES_DOS_BLOCOS = tuple(b.nome for b in BLOCOS)


def _pedido(bloco: Bloco, anos: list[int], codigos: list[str]) -> tuple[str, dict]:
    if bloco.fonte == "pib":
        return "ibge", {"table": "5938", "variable": "37", "period": "all",
                        "value_column": "pib_mil_reais", "territory": ",".join(codigos)}
    faixa = ",".join(map(str, anos))
    valores = {"anos": faixa, **dict(bloco.extras)}
    valores["municipios" if bloco.fonte in {"receita", "gasto"} else "municipio"] = ",".join(codigos)
    fonte, pedido = montar_pedido(bloco.fonte, valores)
    if bloco.fonte in COM_LINHAS_ZERADAS:
        pedido["zeradas"] = True
    return fonte, pedido


def baixar_bloco(bloco: Bloco, pasta: Path, anos: list[int], codigos: list[str],
                 http_get: Callable | None = None, avisar: Callable | None = None) -> Path:
    """Baixa (ou reaproveita) o bloco e grava a versão de uma linha por cidade e ano."""
    fonte, pedido = _pedido(bloco, anos, codigos)
    selo = hashlib.sha256(json.dumps([fonte, pedido], sort_keys=True, default=str)
                          .encode()).hexdigest()[:8]
    derivado = pasta / "blocos" / f"{bloco.nome}_{selo}.csv"
    if derivado.is_file():
        return derivado
    destino = pasta / "fontes" / f"{bloco.nome}_{selo}"
    prontos = sorted(destino.glob("*.origem.json"))
    if not prontos:
        acquire_dataset(fonte, destino, http_get=http_get, avisar=avisar, **pedido)
        prontos = sorted(destino.glob("*.origem.json"))
    origem = json.loads(prontos[0].read_text(encoding="utf-8"))
    bruto = prontos[0].with_name(prontos[0].name.replace(".origem.json", ".csv"))
    tabela = pd.read_csv(bruto, dtype=str, keep_default_na=False)
    curto = tabela.municipality_code.str[:6]
    tabela = tabela[curto.isin({c[:6] for c in codigos})].copy()
    if "reference_year" in tabela:
        tabela = tabela[tabela.reference_year.isin({str(a) for a in anos})]
    if tabela.empty:
        raise DataValidationError("a fonte não tem dado para essas cidades e anos")
    # TabNet escreve 6 dígitos e as outras fontes 7: um código só por cidade
    de_seis = {c[:6]: c for c in codigos}
    tabela["municipality_code"] = tabela.municipality_code.str[:6].map(de_seis)
    if bloco.fonte in COM_LINHAS_ZERADAS:
        tabela = zeros_declarados(tabela, COM_LINHAS_ZERADAS[bloco.fonte])
    frame = bloco.resumir(tabela)
    if frame.empty or len(frame.columns) <= len(_CHAVE):
        raise DataValidationError("a fonte não tem número para essas cidades e anos")
    identificador = f"{bloco.nome}_{selo}"
    save_connector_result(SimpleNamespace(
        dataset_id=identificador, institution=origem.get("institution", ""),
        source_url=origem.get("source_url", ""), parameters=origem.get("parameters", {}),
        frame=frame, provenance={
            "dataset_id": identificador, "institution": origem.get("institution", ""),
            "acquisition_date_utc": origem.get("acquisition_date_utc"),
            "derivado_de": str(bruto), "sha256_do_arquivo_de_origem": origem.get("csv_sha256"),
            "regra": "recorte das cidades e anos pedidos, uma linha por cidade e ano"}),
        derivado.parent, kind="juncao", inputs=[bruto])
    return derivado


def _juntar(cidades: list[dict], anos: list[int], pasta: Path, blocos: list[Bloco], saida: str,
            http_get, avisar) -> tuple[dict, dict, dict]:
    codigos = [c["municipality_code"] for c in cidades]
    arquivos, faltas, fontes = [], {}, {}
    for bloco in blocos:
        avisar(f"Buscando: {bloco.nome.replace('_', ' ')}...")
        try:
            arquivo = baixar_bloco(bloco, pasta, anos, codigos, http_get, avisar)
        except ERROS as exc:
            faltas[bloco.nome] = str(exc)
            avisar(f"Não veio ({bloco.nome.replace('_', ' ')}): {exc}")
            continue
        arquivos.append(arquivo)
        origem = json.loads(arquivo.with_name(f"{arquivo.stem}.origem.json")
                            .read_text(encoding="utf-8"))
        for coluna in pd.read_csv(arquivo, nrows=0).columns:
            if coluna not in _CHAVE:
                fontes[coluna] = origem.get("institution", "")
    if not arquivos:
        raise DataValidationError("Nenhuma fonte respondeu: " + "; ".join(faltas.values()))
    oficial = pasta / f"{Path(saida).stem}.cidades.csv"
    pd.DataFrame(cidades).to_csv(oficial, index=False, encoding="utf-8")
    destino = pasta / saida
    numero = 2
    while destino.exists():
        destino = pasta / f"{Path(saida).stem}-{numero}.csv"
        numero += 1
    resultado = montar_grade(oficial, arquivos, anos, destino)
    return resultado, faltas, fontes


# ---------------------------------------------------------------- retrato

def _formatar(texto: str) -> str:
    try:
        valor = float(texto)
    except ValueError:
        return texto or "sem dado"
    casas = 0 if valor == int(valor) else (1 if abs(valor) < 100 else 2)
    return f"{valor:,.{casas}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _rotulo(nome: str) -> str:
    return nome.replace("_", " ")


def tabela_do_retrato(grade: pd.DataFrame, fontes: dict) -> pd.DataFrame:
    """Uma linha por indicador, uma coluna por ano, com a fonte."""
    anos = list(grade.reference_year)
    linhas = []
    for coluna in grade.columns:
        if coluna not in fontes:
            continue
        linhas.append({"indicador": _rotulo(coluna), **dict(zip(anos, grade[coluna])),
                       "fonte": fontes[coluna]})
    if "populacao" in grade and "pib_mil_reais" in grade:
        razao = _numero(grade.pib_mil_reais) * 1000 / _numero(grade.populacao)
        linhas.insert(2, {"indicador": "pib por pessoa (reais)", **dict(zip(
            anos, ["" if pd.isna(v) else f"{v:.2f}" for v in razao])),
            "fonte": "conta do INDICIA: PIB do IBGE dividido pela população do DATASUS"})
    return pd.DataFrame(linhas)


def resumo_em_portugues(cidade: dict, tabela: pd.DataFrame, faltas: dict,
                        vizinhos: list[str]) -> str:
    anos = [c for c in tabela.columns if c not in {"indicador", "fonte"}]
    linhas = [f"RETRATO DE {cidade['municipality_name'].upper()} ({cidade['uf']})",
              f"Anos pedidos: {', '.join(anos)}.", ""]
    for _, linha in tabela.iterrows():
        tem = [(a, linha[a]) for a in anos if linha[a] != ""]
        if not tem:
            linhas.append(f"- {linha['indicador']}: sem dado nesses anos.")
            continue
        primeiro, ultimo = tem[0], tem[-1]
        frase = f"- {linha['indicador']}: {_formatar(ultimo[1])} em {ultimo[0]}"
        if len(tem) > 1:
            frase += f" (em {primeiro[0]} eram {_formatar(primeiro[1])})"
        sem = [a for a in anos if linha[a] == ""]
        if sem:
            frase += f"; sem dado em {', '.join(sem)}"
        linhas.append(frase + ".")
    if vizinhos:
        linhas += ["", f"Cidades vizinhas: {', '.join(vizinhos)}."]
    empregos = tabela.indicador.isin(["unidades locais", "pessoal ocupado"]).any()
    if empregos and any(int(a) <= 2021 for a in anos) and any(int(a) >= 2022 for a in anos):
        linhas += ["", "Atenção: o IBGE mudou a tabela de empregos e empresas em 2022. Não compare "
                   "direto os números até 2021 com os de 2022 em diante."]
    if faltas:
        linhas += ["", "NÃO VEIO", *[f"- {_rotulo(n)}: {m}" for n, m in faltas.items()]]
    linhas += ["", "Fontes: veja a coluna fonte da tabela. \"Sem dado\" não é zero. Os números "
               "mostram o que foi registrado; não dizem por que mudou.",
               "Valores em reais são os da época, sem correção pela inflação."]
    return "\n".join(linhas) + "\n"


def montar_retrato(nome: str, uf: str, anos: list[int], pasta: str | Path, *,
                   blocos: list[str] | None = None, http_get: Callable | None = None,
                   avisar: Callable[[str], None] | None = None) -> dict:
    avisar = avisar or (lambda texto: None)
    pasta = Path(pasta).expanduser()
    cidade = achar_cidade(tabela_de_municipios(pasta, http_get), nome, uf)
    pasta = pasta / f"retrato_{cidade['municipality_code']}"
    pasta.mkdir(parents=True, exist_ok=True)
    escolhidos = _escolher_blocos(blocos)
    resultado, faltas, fontes = _juntar([cidade], sorted(set(anos)), pasta, escolhidos,
                                        "retrato.grade.csv", http_get, avisar)
    grade = pd.read_csv(resultado["saida"], dtype=str, keep_default_na=False)
    tabela = tabela_do_retrato(grade, fontes)
    vizinhos: list[str] = []
    try:
        destino = pasta.parent / "territorio"
        if not (destino / "ibge_vizinhos.csv").is_file():
            acquire_dataset("territorio", destino, http_get=http_get, tabela="vizinhos")
        pares = pd.read_csv(destino / "ibge_vizinhos.csv", dtype=str, keep_default_na=False)
        vizinhos = sorted(pares.vizinho_nome[
            pares.municipality_code == cidade["municipality_code"]])
    except ERROS as exc:
        faltas["cidades vizinhas"] = str(exc)
    base = Path(resultado["saida"]).with_name(
        Path(resultado["saida"]).stem.replace(".grade", ""))
    arquivo_tabela = base.with_name(base.name + ".csv")
    resumo = base.with_name(base.name + ".resumo.txt")
    tabela.to_csv(arquivo_tabela, index=False, encoding="utf-8")
    texto = resumo_em_portugues(cidade, tabela, faltas, vizinhos)
    resumo.write_text(texto, encoding="utf-8")
    return {"cidade": cidade, "tabela": str(arquivo_tabela.resolve()),
            "resumo": str(resumo.resolve()), "texto": texto, "grade": resultado["saida"],
            "auditoria": resultado["relatorio"], "faltas": faltas}


def _escolher_blocos(nomes: list[str] | None) -> list[Bloco]:
    if not nomes:
        return list(BLOCOS)
    estranhos = [n for n in nomes if n not in NOMES_DOS_BLOCOS]
    if estranhos:
        raise DataValidationError(f"Não conheço {', '.join(estranhos)}. Opções: "
                                  f"{', '.join(NOMES_DOS_BLOCOS)}.")
    return [b for b in BLOCOS if b.nome in nomes]


def comparar_cidades(cidades: list[dict], indicadores: list[str], anos: list[int],
                     pasta: str | Path, *, http_get: Callable | None = None,
                     avisar: Callable[[str], None] | None = None) -> dict:
    """Os mesmos blocos, para várias cidades: uma linha por cidade e ano."""
    pasta = Path(pasta).expanduser()
    pasta.mkdir(parents=True, exist_ok=True)
    resultado, faltas, fontes = _juntar(cidades, sorted(set(anos)), pasta,
                                        _escolher_blocos(indicadores), "comparacao.csv",
                                        http_get, avisar or (lambda texto: None))
    return {"tabela": resultado["saida"], "auditoria": resultado["relatorio"], "faltas": faltas,
            "fontes": fontes}
