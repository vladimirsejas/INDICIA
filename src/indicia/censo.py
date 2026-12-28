"""Microdados da amostra do Censo 2022: rendimento do trabalho e aluguel por município.

Roda só no computador de quem baixou os arquivos. Lê em blocos, nunca altera os
originais e grava apenas resultados agregados. Os códigos das variáveis seguem o
Dicionário de Variáveis dos microdados da amostra (IBGE, Censo 2022).
"""
from __future__ import annotations

import json
import re
import unicodedata
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

from .data import DataValidationError

BLOCO = 200_000
MINIMO_PADRAO = 50
REPETICOES_PADRAO = 200

PESSOAS = ["P0080", "P0090", "P0100", "P0111", "P0181", "P1020", "P1030", "P1080"]
DOMICILIOS = ["D0080", "D0090", "D0100", "D0111", "D0190"]

GRUPOS = {"Todos os ocupados": tuple(range(1, 10)), "Formal": (1, 3, 5, 7),
          "Informal": (2, 4, 6), "Empregador": (8,), "Conta própria": (9,)}
SETORES = {
    1: "Agropecuária", 2: "Indústrias extrativas", 3: "Indústrias de transformação",
    4: "Eletricidade e gás", 5: "Água, esgoto e resíduos", 6: "Construção", 7: "Comércio e reparação",
    8: "Transporte e correio", 9: "Alojamento e alimentação", 10: "Informação e comunicação",
    11: "Atividades financeiras", 12: "Atividades imobiliárias", 13: "Atividades profissionais e técnicas",
    14: "Atividades administrativas", 15: "Administração pública", 16: "Educação",
    17: "Saúde e serviços sociais", 18: "Artes e recreação", 19: "Outros serviços",
    20: "Serviços domésticos", 21: "Organismos internacionais", 22: "Mal definidas",
}

METODO = [
    "Fonte: IBGE, Censo Demográfico 2022, microdados da amostra (acesso controlado).",
    "Rendimento: P1080 (bruto mensal habitual de todos os trabalhos), só valores maiores que zero.",
    "Formal: P1020 = 1, 3, 5 ou 7. Informal: 2, 4 ou 6. Empregador (8) e conta própria (9) à parte.",
    "Setor: P1030 (trabalho principal). Média e mediana ponderadas pelo peso P0111.",
    "Domicílios alugados: D0190 = 3, ponderado por D0111. O Censo 2022 não informa o valor do aluguel.",
    "Intervalo de 95%: reamostragem (bootstrap) de domicílios dentro de cada área de ponderação.",
    "O intervalo é aproximado: os setores censitários do desenho não estão no arquivo, e a calibração",
    "dos pesos e a correção para população finita não são refeitas.",
]


def arquivos_do_censo(pasta: str | Path) -> dict[str, dict[str, Path]]:
    """{UF: {"Pessoas": caminho, "Domicilios": caminho}} dentro da pasta indicada."""
    raiz = Path(pasta).expanduser()
    if not raiz.is_dir():
        raise DataValidationError(f"Não achei a pasta: {raiz}")
    achados: dict[str, dict[str, Path]] = {}
    for caminho in sorted(raiz.rglob("*.csv")):
        nome = re.match(r"(Pessoas|Domicilios)_(\d{2})(?!\d)", caminho.name, re.IGNORECASE)
        if nome:
            achados.setdefault(nome.group(2), {})[nome.group(1).capitalize()] = caminho
    if not achados:
        raise DataValidationError(
            f"Não achei arquivos como Pessoas_35...csv dentro de {raiz}. Extraia o ZIP do IBGE antes.")
    return achados


def codigo_municipio(serie: pd.Series, uf: str) -> pd.Series:
    """Código com a UF na frente, aceite o arquivo o código completo ou só o do município."""
    texto = serie.str.strip()
    return texto.where(texto.str.len() >= 6, uf + texto.str.zfill(5))


def _numero(serie: pd.Series) -> pd.Series:
    return pd.to_numeric(serie.str.strip().str.replace(",", ".", regex=False), errors="coerce")


def _casa(codigo: pd.Series, municipios: list[str] | None) -> pd.Series:
    # aceita o código com 7 dígitos (com verificador) ou com 6
    if not municipios:
        return pd.Series(True, index=codigo.index)
    return codigo.str[:6].isin({m[:6] for m in municipios})


def _compacto(serie: pd.Series) -> pd.Series:
    """Guarda identificadores numéricos como inteiros, para caber estado grande na memória."""
    texto = serie.str.strip()
    if texto.str.fullmatch(r"\d{1,18}").all():
        return texto.astype("int64")
    return texto


def ler_em_blocos(caminho: Path, colunas: list[str], uf: str,
                  municipios: list[str] | None, bloco: int = BLOCO) -> pd.DataFrame:
    with caminho.open(encoding="latin-1") as arquivo:
        cabecalho = arquivo.readline()
    separador = max(";,\t|", key=cabecalho.count)
    nomes = [n.strip().strip('"').lstrip("ï»¿") for n in cabecalho.rstrip("\r\n").split(separador)]
    faltam = [c for c in colunas if c not in nomes]
    if faltam:
        raise DataValidationError(f"{caminho.name} não tem as colunas: {', '.join(faltam)}")
    partes = []
    leitor = pd.read_csv(caminho, sep=separador, names=nomes, skiprows=1, usecols=colunas,
                         dtype=str, keep_default_na=False, chunksize=bloco, encoding="latin-1")
    letra = colunas[0][0]
    for pedaco in leitor:
        codigo = codigo_municipio(pedaco[f"{letra}0080"], uf)
        manter = _casa(codigo, municipios)
        if not manter.any():
            continue
        pedaco, codigo = pedaco[manter], codigo[manter]
        limpo = pd.DataFrame({"municipio": codigo,
                              "area": _compacto(pedaco[f"{letra}0090"]),
                              "domicilio": _compacto(pedaco[f"{letra}0100"]),
                              "peso": _numero(pedaco[f"{letra}0111"])})
        for coluna in colunas[4:]:
            limpo[coluna] = _numero(pedaco[coluna]).astype("float32")
        partes.append(limpo)
    if not partes:
        return pd.DataFrame(columns=["municipio", "area", "domicilio", "peso", *colunas[4:]])
    tabela = pd.concat(partes, ignore_index=True)
    if tabela["peso"].isna().any():
        raise DataValidationError(f"{caminho.name}: há linhas sem peso amostral.")
    if tabela["peso"].median() > 1000:
        raise DataValidationError(
            f"{caminho.name}: os pesos estão grandes demais (parecem sem a vírgula decimal). "
            "Não calculei nada; confira o layout do IBGE.")
    return tabela


def replicas(area: pd.Series, domicilio: pd.Series, repeticoes: int, semente: int):
    """Fatores de peso por domicílio (bootstrap de Rao-Wu dentro da área de ponderação)."""
    casas = pd.DataFrame({"area": area.to_numpy(), "domicilio": domicilio.to_numpy()})
    linha = casas.groupby(["area", "domicilio"], sort=True).ngroup().to_numpy()
    _, tamanhos = np.unique(casas.drop_duplicates()["area"].to_numpy(), return_counts=True)
    inicios = np.concatenate([[0], np.cumsum(tamanhos)[:-1]])
    sorteios = np.where(tamanhos > 1, tamanhos - 1, 0)
    base = np.repeat(inicios, sorteios)
    alcance = np.repeat(tamanhos, sorteios)
    escala = np.repeat(np.where(tamanhos > 1, tamanhos / np.maximum(tamanhos - 1, 1), 1.0), tamanhos)
    unico = np.repeat(tamanhos == 1, tamanhos)
    total = int(tamanhos.sum())
    gerador = np.random.default_rng(semente)

    def gerar():
        for _ in range(repeticoes):
            escolhidos = base + (gerador.random(base.size) * alcance).astype(np.int64)
            vezes = np.bincount(escolhidos, minlength=total).astype(float)
            vezes[unico] = 1.0
            yield (vezes * escala)[linha]

    return gerar()


def _mediana(valores: np.ndarray, pesos: np.ndarray) -> float:
    """Mediana ponderada de valores já ordenados."""
    acumulado = np.cumsum(pesos)
    return float(valores[np.searchsorted(acumulado, acumulado[-1] / 2)])


def _limites(amostras: list[float]) -> tuple[float, float]:
    validas = [a for a in amostras if np.isfinite(a)]
    if not validas:
        return (np.nan, np.nan)
    baixo, alto = np.percentile(validas, [2.5, 97.5])
    return (float(baixo), float(alto))


def rendimento_do_municipio(pessoas: pd.DataFrame, repeticoes: int, semente: int,
                            minimo: int, idade_minima: int) -> list[dict]:
    valido = ((pessoas["P1080"] > 0) & (pessoas["P0181"] >= idade_minima)
              & pessoas["P1020"].between(1, 9)).to_numpy()
    renda = pessoas["P1080"].to_numpy(float)
    posicao, setor = pessoas["P1020"].to_numpy(float), pessoas["P1030"].to_numpy(float)
    peso = pessoas["peso"].to_numpy(float)
    cortes = [(grupo, "Todos os setores", valido & np.isin(posicao, codigos))
              for grupo, codigos in GRUPOS.items()]
    for numero, nome in SETORES.items():
        for grupo in ("Todos os ocupados", "Formal"):
            cortes.append((grupo, nome, valido & (setor == numero) & np.isin(posicao, GRUPOS[grupo])))
    linhas, celulas = [], []
    for grupo, nome, mascara in cortes:
        indices = np.flatnonzero(mascara)
        if not indices.size:
            continue
        linha = {"grupo": grupo, "setor": nome}
        linhas.append(linha)
        if indices.size < minimo:
            linha["observacao"] = f"não divulgado: menos de {minimo} entrevistas"
            continue
        indices = indices[np.argsort(renda[indices], kind="stable")]
        v, w = renda[indices], peso[indices]
        linha.update(entrevistas=int(indices.size), pessoas_estimadas=round(float(w.sum())),
                     media=float(np.average(v, weights=w)), mediana=_mediana(v, w), observacao="")
        celulas.append((linha, indices, v, w, [], []))
    for fator in replicas(pessoas["area"], pessoas["domicilio"], repeticoes, semente):
        for _, indices, v, w, medias, medianas in celulas:
            novo = w * fator[indices]
            soma = novo.sum()
            medias.append(float(v @ novo / soma) if soma > 0 else np.nan)
            medianas.append(_mediana(v, novo) if soma > 0 else np.nan)
    for linha, _, _, _, medias, medianas in celulas:
        linha["media_ic95_min"], linha["media_ic95_max"] = _limites(medias)
        linha["mediana_ic95_min"], linha["mediana_ic95_max"] = _limites(medianas)
    return linhas


def aluguel_do_municipio(casas: pd.DataFrame, repeticoes: int, semente: int, minimo: int) -> dict:
    validas = casas["D0190"].between(1, 9).to_numpy()
    alugada = (casas["D0190"] == 3).to_numpy()
    peso = casas["peso"].to_numpy(float) * validas
    if validas.sum() < minimo:
        return {}
    amostras = []
    for fator in replicas(casas["area"], casas["domicilio"], repeticoes, semente):
        novo = peso * fator
        amostras.append(float(novo @ alugada / novo.sum()) * 100)
    baixo, alto = _limites(amostras)
    return {"domicilios_entrevistados": int(validas.sum()),
            "alugados_pct": float(peso @ alugada / peso.sum()) * 100,
            "alugados_pct_ic95_min": baixo, "alugados_pct_ic95_max": alto}


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower().strip()


def nomes_dos_municipios(uf: str) -> dict[str, str]:
    """{código: nome} pela API do IBGE. Só o número do estado é enviado. Vazio se sem internet."""
    url = f"https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios"
    try:
        with urllib.request.urlopen(url, timeout=20) as resposta:
            dados = resposta.read()
            if dados[:2] == b"\x1f\x8b":
                import gzip
                dados = gzip.decompress(dados)
            return {str(m["id"]): m["nome"] for m in json.loads(dados)}
    except (OSError, ValueError, KeyError):
        return {}


def escolher_municipios(pedido: str, nomes: dict[str, str]) -> list[str] | None:
    """Transforma "Rio Claro, 3550308" em códigos. Vazio = todos (None)."""
    codigos = []
    por_nome = {_sem_acento(nome): codigo for codigo, nome in nomes.items()}
    for item in (p.strip() for p in pedido.split(",")):
        if not item:
            continue
        if item.isdigit() and len(item) in (6, 7):
            codigos.append(item)
        elif _sem_acento(item) in por_nome:
            codigos.append(por_nome[_sem_acento(item)])
        else:
            raise DataValidationError(
                f"Não reconheci o município '{item}'. Confira a grafia ou use o código do IBGE.")
    return codigos or None


def analisar_uf(uf: str, arquivos: dict[str, Path], municipios: list[str] | None,
                nomes: dict[str, str], repeticoes: int = REPETICOES_PADRAO, minimo: int = MINIMO_PADRAO,
                idade_minima: int = 14, semente: int = 2022, avisar=print) -> list[dict]:
    if "Pessoas" not in arquivos:
        raise DataValidationError(f"Falta o arquivo de Pessoas do estado {uf}.")
    avisar(f"Estado {uf}: lendo pessoas (pode demorar)...")
    pessoas = ler_em_blocos(arquivos["Pessoas"], PESSOAS, uf, municipios)
    casas = None
    if "Domicilios" in arquivos:
        avisar(f"Estado {uf}: lendo domicílios...")
        casas = ler_em_blocos(arquivos["Domicilios"], DOMICILIOS, uf, municipios)
    else:
        avisar(f"Estado {uf}: sem arquivo de Domicílios; a proporção de alugados ficará vazia.")
    por_nome = {codigo[:6]: nome for codigo, nome in nomes.items()}
    casas_de = dict(tuple(casas.groupby("municipio"))) if casas is not None else {}
    saida = []
    for codigo, grupo in pessoas.groupby("municipio", sort=True):
        nome = por_nome.get(codigo[:6], "")
        avisar(f"  calculando {nome or codigo}...")
        aluguel = (aluguel_do_municipio(casas_de[codigo], repeticoes, semente, minimo)
                   if codigo in casas_de else {})
        populacao = round(float(grupo["peso"].sum()))
        for linha in rendimento_do_municipio(grupo, repeticoes, semente, minimo, idade_minima):
            saida.append({"uf": uf, "codigo_municipio": codigo, "municipio": nome,
                          "populacao_estimada": populacao, **linha, **aluguel})
    return saida


COLUNAS = ["uf", "codigo_municipio", "municipio", "populacao_estimada", "grupo", "setor", "entrevistas",
           "pessoas_estimadas", "media", "media_ic95_min", "media_ic95_max", "mediana",
           "mediana_ic95_min", "mediana_ic95_max", "domicilios_entrevistados", "alugados_pct",
           "alugados_pct_ic95_min", "alugados_pct_ic95_max", "observacao"]


def gravar(linhas: list[dict], destino: Path) -> Path:
    """Grava a tabela (abre direto no Excel em português) e uma nota de método."""
    if destino.exists():
        raise DataValidationError(f"Já existe um arquivo com esse nome, não vou apagar: {destino}")
    destino.parent.mkdir(parents=True, exist_ok=True)
    tabela = pd.DataFrame(linhas).reindex(columns=COLUNAS)
    for coluna in ("entrevistas", "pessoas_estimadas", "domicilios_entrevistados"):
        tabela[coluna] = tabela[coluna].astype("Int64")
    tabela.to_csv(destino, index=False, sep=";", decimal=",", float_format="%.2f", encoding="utf-8-sig")
    destino.with_name(destino.stem + "_metodo.txt").write_text("\n".join(METODO) + "\n", encoding="utf-8")
    return destino


def comando(pasta: str | None, uf: str | None, municipios: str | None, saida: str | None,
            repeticoes: int, minimo: int, idade_minima: int, input_fn=input) -> Path:
    """Executa o comando; o que não vier nas opções é perguntado em português."""
    if not pasta:
        pasta = input_fn("Cole o caminho da pasta do Censo (a que tem as pastas 11, 12, ... 53): ")
    achados = arquivos_do_censo(pasta.strip().strip('"'))
    if not uf:
        uf = input_fn(f"Estados encontrados: {', '.join(sorted(achados))}.\n"
                      "Digite os números que quer, separados por vírgula (ex.: 35): ")
    estados = [e.strip() for e in uf.split(",") if e.strip()]
    errados = [e for e in estados if e not in achados]
    if errados or not estados:
        raise DataValidationError(f"Estado não encontrado na pasta: {', '.join(errados) or '(nenhum)'}")
    if municipios is None:
        municipios = input_fn("Nomes das cidades, separados por vírgula (ou Enter para todas): ")
    nomes_uf = {e: nomes_dos_municipios(e) for e in estados}
    todos = {c: n for d in nomes_uf.values() for c, n in d.items()}
    escolhidos = escolher_municipios(municipios, todos)
    destino = Path(saida).expanduser() if saida else (
        Path.home() / "Downloads" / f"censo_por_municipio_{'_'.join(estados)}.csv")
    if destino.exists():
        raise DataValidationError(f"Já existe um arquivo com esse nome, não vou apagar: {destino}")
    linhas = []
    for estado in estados:
        do_estado = [m for m in escolhidos if m.startswith(estado)] if escolhidos else None
        if escolhidos and not do_estado:
            continue
        linhas += analisar_uf(estado, achados[estado], do_estado, nomes_uf[estado],
                              repeticoes, minimo, idade_minima)
    if not linhas:
        raise DataValidationError("Nenhum dado para as cidades e estados escolhidos.")
    return gravar(linhas, destino)
