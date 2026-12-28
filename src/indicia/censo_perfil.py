"""Perfil do trabalho nos microdados da amostra do Censo 2022: idade, desemprego e ocupação.

Complementa o comando censo. Roda no computador de quem baixou os arquivos, lê em blocos,
não altera os originais e grava só resultados agregados, por município e por região imediata.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import censo
from .data import DataValidationError

OCUPACOES = {
    1: "Diretores e gerentes", 2: "Profissionais das ciências e intelectuais",
    3: "Técnicos de nível médio", 4: "Apoio administrativo", 5: "Serviços e vendedores",
    6: "Qualificados da agropecuária", 7: "Operários e artesãos", 8: "Operadores de máquinas e montadores",
    9: "Ocupações elementares", 10: "Forças armadas, policiais e bombeiros", 11: "Mal definidas",
}
VINCULOS = {"Todos": tuple(range(1, 11)), "Formal": (1, 3, 5, 7), "Informal": (2, 4, 6),
            "Empregador": (8,), "Conta própria": (9,)}
SETORES_COM_OCUPACAO = {0: "Todos os setores", 1: censo.SETORES[1], 3: censo.SETORES[3],
                        7: censo.SETORES[7]}

PCT_OCUPACAO = [f"ocup_{n}_pct" for n in OCUPACOES]
COLUNAS = ["uf", "nivel", "codigo", "nome", "recorte", "categoria", "vinculo", "setor", "entrevistas",
           "pessoas_estimadas", "forca_de_trabalho", "ocupados", "desocupados", "participacao_pct",
           "desocupacao_pct", "desocupacao_ic95_min", "desocupacao_ic95_max", "idade_media",
           "idade_mediana", "mulheres_pct", "superior_pct", "previdencia_pct", "renda_media",
           "renda_mediana", *PCT_OCUPACAO, "observacao"]

METODO = [
    "Fonte: IBGE, Censo Demográfico 2022, microdados da amostra (acesso controlado).",
    "Pessoas de 14 anos ou mais. Força de trabalho: P0930 = 1. Ocupadas: também P0950 = 1.",
    "Desocupadas: na força de trabalho e não ocupadas. Taxa = desocupadas / força de trabalho.",
    "Não comparar com a taxa oficial da PNAD Contínua: os levantamentos são diferentes.",
    "Ocupação: P1040. Setor: P1030. Vínculo: P1020 (formal 1, 3, 5, 7; informal 2, 4, 6).",
    "Previdência: P0940. Superior completo: P0770 = 4. Renda: P1080 maior que zero.",
    "Valores ponderados pelo peso P0111. Grupos com poucas entrevistas não são divulgados.",
    "Intervalo de 95% só para a desocupação total (bootstrap de domicílios na área de ponderação).",
]


def colunas_de_pessoas(caminho: Path) -> list[str]:
    """Confere o cabeçalho antes de ler o arquivo inteiro e escolhe a coluna de sexo."""
    with caminho.open(encoding="latin-1") as arquivo:
        cabecalho = arquivo.readline()
    separador = max(";,\t|", key=cabecalho.count)
    nomes = [n.strip().strip('"').lstrip("ï»¿") for n in cabecalho.rstrip("\r\n").split(separador)]
    sexo = "P0160" if "P0160" in nomes else "P0150"
    colunas = ["P0080", "P0090", "P0100", "P0111", "P0060", "P0181", sexo, "P0770", "P0930",
               "P0940", "P0950", "P1020", "P1030", "P1040", "P1080"]
    faltam = [c for c in colunas if c not in nomes]
    if faltam:
        raise DataValidationError(f"{caminho.name} não tem as colunas: {', '.join(faltam)}")
    return colunas


class _Area:
    """Vetores de um município ou região, prontos para somar."""

    def __init__(self, t: pd.DataFrame):
        sexo = "P0160" if "P0160" in t else "P0150"
        self.tabela = t
        self.peso = t["peso"].to_numpy(float)
        self.idade = t["P0181"].to_numpy(float)
        self.sexo = t[sexo].to_numpy(float)
        self.ensino = t["P0770"].to_numpy(float)
        self.adulto = self.idade >= 14
        self.forca = self.adulto & (t["P0930"].to_numpy(float) == 1)
        self.ocupado = self.forca & (t["P0950"].to_numpy(float) == 1)
        self.previdencia = t["P0940"].to_numpy(float) == 1
        self.vinculo = t["P1020"].to_numpy(float)
        self.setor = t["P1030"].to_numpy(float)
        self.ocupacao = t["P1040"].to_numpy(float)
        self.renda = t["P1080"].to_numpy(float)


def _pct(peso: np.ndarray, condicao: np.ndarray) -> float:
    return float(peso @ condicao / peso.sum()) * 100


def forca_de_trabalho(a: _Area, repeticoes: int, semente: int, minimo: int) -> list[dict]:
    i = a.idade
    cortes = {"Todos": np.ones(i.size, bool), "Homens": a.sexo == 1, "Mulheres": a.sexo == 2,
              "14 a 17 anos": (i >= 14) & (i <= 17), "18 a 24 anos": (i >= 18) & (i <= 24),
              "25 a 39 anos": (i >= 25) & (i <= 39), "40 a 59 anos": (i >= 40) & (i <= 59),
              "60 anos ou mais": i >= 60, "Sem fundamental completo": a.ensino == 1,
              "Fundamental completo": a.ensino == 2, "Médio completo": a.ensino == 3,
              "Superior completo": a.ensino == 4}
    linhas = []
    for nome, corte in cortes.items():
        base = corte & a.adulto
        if not base.any():
            continue
        linha = {"recorte": "força de trabalho", "categoria": nome, "observacao": ""}
        linhas.append(linha)
        forca, ocupado = base & a.forca, base & a.ocupado
        if forca.sum() < minimo:
            linha["observacao"] = f"não divulgado: menos de {minimo} entrevistas na força de trabalho"
            continue
        na_forca, empregados = float(a.peso @ forca), float(a.peso @ ocupado)
        linha.update(entrevistas=int(base.sum()), pessoas_estimadas=round(float(a.peso @ base)),
                     forca_de_trabalho=round(na_forca), ocupados=round(empregados),
                     desocupados=round(na_forca - empregados),
                     participacao_pct=na_forca / float(a.peso @ base) * 100,
                     desocupacao_pct=(1 - empregados / na_forca) * 100)
        if nome == "Todos":
            taxas = []
            for fator in censo.replicas(a.tabela["area"], a.tabela["domicilio"], repeticoes, semente):
                novo = a.peso * fator
                total = float(novo @ forca)
                taxas.append((1 - float(novo @ ocupado) / total) * 100 if total > 0 else np.nan)
            linha["desocupacao_ic95_min"], linha["desocupacao_ic95_max"] = censo._limites(taxas)
    return linhas


def _perfil(a: _Area, mascara: np.ndarray, minimo: int) -> dict | None:
    indices = np.flatnonzero(mascara)
    if not indices.size:
        return None
    if indices.size < minimo:
        return {"observacao": f"não divulgado: menos de {minimo} entrevistas"}
    w, idade = a.peso[indices], a.idade[indices]
    ordem = np.argsort(idade, kind="stable")
    linha = {"entrevistas": int(indices.size), "pessoas_estimadas": round(float(w.sum())),
             "idade_media": float(np.average(idade, weights=w)),
             "idade_mediana": censo._mediana(idade[ordem], w[ordem]),
             "mulheres_pct": _pct(w, a.sexo[indices] == 2),
             "superior_pct": _pct(w, a.ensino[indices] == 4),
             "previdencia_pct": _pct(w, a.previdencia[indices]), "observacao": ""}
    for numero in OCUPACOES:
        linha[f"ocup_{numero}_pct"] = _pct(w, a.ocupacao[indices] == numero)
    com_renda = indices[a.renda[indices] > 0]
    if com_renda.size >= minimo:
        com_renda = com_renda[np.argsort(a.renda[com_renda], kind="stable")]
        v, p = a.renda[com_renda], a.peso[com_renda]
        linha.update(renda_media=float(np.average(v, weights=p)), renda_mediana=censo._mediana(v, p))
    return linha


def perfil_dos_ocupados(a: _Area, minimo: int) -> list[dict]:
    linhas = []

    def juntar(recorte, categoria, vinculo, setor, mascara):
        dados = _perfil(a, mascara, minimo)
        if dados:
            linhas.append({"recorte": recorte, "categoria": categoria, "vinculo": vinculo,
                           "setor": setor, **dados})

    for vinculo, codigos in VINCULOS.items():
        base = a.ocupado & np.isin(a.vinculo, codigos)
        juntar("setor", "Todos os setores", vinculo, "Todos os setores", base)
        for numero, nome in censo.SETORES.items():
            juntar("setor", nome, vinculo, nome, base & (a.setor == numero))
        if vinculo not in ("Todos", "Formal"):
            continue
        for numero_setor, nome_setor in SETORES_COM_OCUPACAO.items():
            no_setor = base if not numero_setor else base & (a.setor == numero_setor)
            for numero, nome in OCUPACOES.items():
                juntar("ocupação", nome, vinculo, nome_setor, no_setor & (a.ocupacao == numero))
    return linhas


def analisar_uf(uf: str, arquivos: dict[str, Path], nomes: dict[str, str],
                municipios: list[str] | None, repeticoes: int, minimo: int,
                semente: int = 2022, avisar=print) -> list[dict]:
    if "Pessoas" not in arquivos:
        raise DataValidationError(f"Falta o arquivo de Pessoas do estado {uf}.")
    colunas = colunas_de_pessoas(arquivos["Pessoas"])
    avisar(f"Estado {uf}: lendo pessoas (pode demorar)...")
    pessoas = censo.ler_em_blocos(arquivos["Pessoas"], colunas, uf, municipios)
    por_nome = {codigo[:6]: nome for codigo, nome in nomes.items()}
    niveis = [("município", "municipio")]
    if not municipios:  # região só faz sentido com o estado inteiro
        niveis.append(("região imediata", "P0060"))
    saida = []
    for nivel, chave in niveis:
        for codigo, grupo in pessoas.groupby(chave, sort=True):
            if chave == "P0060":
                codigo, nome = str(int(codigo)), ""
            else:
                nome = por_nome.get(codigo[:6], "")
            avisar(f"  calculando {nivel} {nome or codigo}...")
            area = _Area(grupo)
            for linha in (forca_de_trabalho(area, repeticoes, semente, minimo)
                          + perfil_dos_ocupados(area, minimo)):
                saida.append({"uf": uf, "nivel": nivel, "codigo": codigo, "nome": nome, **linha})
    return saida


def gravar(linhas: list[dict], destino: Path) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    tabela = pd.DataFrame(linhas).reindex(columns=COLUNAS)
    for coluna in ("entrevistas", "pessoas_estimadas", "forca_de_trabalho", "ocupados", "desocupados"):
        tabela[coluna] = tabela[coluna].astype("Int64")
    tabela.to_csv(destino, index=False, sep=";", decimal=",", float_format="%.2f", encoding="utf-8-sig")
    destino.with_name(destino.stem + "_metodo.txt").write_text("\n".join(METODO) + "\n", encoding="utf-8")
    return destino


def comando(pasta: str | None, uf: str | None, municipios: str | None, saida: str | None,
            repeticoes: int, minimo: int, input_fn=input) -> Path:
    """Grava um arquivo por estado; o que já existe é pulado, para poder continuar depois."""
    if not pasta:
        pasta = input_fn("Cole o caminho da pasta do Censo (a que tem as pastas 11, 12, ... 53): ")
    achados = censo.arquivos_do_censo(pasta.strip().strip('"'))
    if not uf:
        uf = input_fn(f"Estados encontrados: {', '.join(sorted(achados))}.\n"
                      "Digite os números separados por vírgula, ou todos: ")
    estados = sorted(achados) if uf.strip().lower() == "todos" else [
        e.strip() for e in uf.split(",") if e.strip()]
    errados = [e for e in estados if e not in achados]
    if errados or not estados:
        raise DataValidationError(f"Estado não encontrado na pasta: {', '.join(errados) or '(nenhum)'}")
    if municipios is None:
        municipios = input_fn("Nomes das cidades, separados por vírgula (ou Enter para todas): ")
    # confere todos os cabeçalhos antes de começar a parte demorada
    for estado in estados:
        if "Pessoas" in achados[estado]:
            colunas_de_pessoas(achados[estado]["Pessoas"])
    nomes_uf = {e: censo.nomes_dos_municipios(e) for e in estados}
    escolhidos = censo.escolher_municipios(
        municipios, {c: n for d in nomes_uf.values() for c, n in d.items()})
    destino = Path(saida).expanduser() if saida else Path.home() / "Downloads"
    for estado in estados:
        do_estado = [m for m in escolhidos if m.startswith(estado)] if escolhidos else None
        if escolhidos and not do_estado:
            continue
        arquivo = destino / f"perfil_{estado}.csv"
        if arquivo.exists():
            print(f"Estado {estado}: {arquivo.name} já existe, pulei.")
            continue
        linhas = analisar_uf(estado, achados[estado], nomes_uf[estado], do_estado, repeticoes, minimo)
        gravar(linhas, arquivo)
    return destino
