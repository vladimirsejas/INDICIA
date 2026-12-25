"""Perfil de um arquivo local ou baixado: o que há nele, sem mostrar registro algum.

Lê tudo como texto, para preservar zeros à esquerda, e nunca altera o original.
"""
from __future__ import annotations

import json
import re
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import pandas as pd

from .data import IBGE_UF_CODES, DataValidationError, _detect_delimiter
from .dictionaries import VERIFICACAO, column_definition, dictionaries_for
from .history import record

SUFIXOS = (".csv", ".tsv", ".parquet", ".pq", ".json", ".xlsx")
LINHAS_DE_TELA = 12
_LIMITE_NO_ZIP = 1_000_000_000


def _decodificar(dados: bytes, origem: str) -> str:
    codificacoes = ["utf-8-sig", "cp1252"]
    if dados.startswith((b"\xff\xfe", b"\xfe\xff")):
        codificacoes.insert(0, "utf-16")
    for codificacao in codificacoes:
        try:
            return dados.decode(codificacao)
        except UnicodeDecodeError:
            continue
    raise DataValidationError(f"Não consegui descobrir a codificação do texto: {origem}")


def _como_texto(dados: bytes, sufixo: str, origem: str) -> pd.DataFrame:
    if sufixo in {".csv", ".tsv"}:
        texto = _decodificar(dados, origem)
        separador, _ = _detect_delimiter(texto, origem, "\t" if sufixo == ".tsv" else None)
        return pd.read_csv(StringIO(texto), sep=separador, dtype=str, keep_default_na=False,
                           index_col=False)
    if sufixo in {".parquet", ".pq"}:
        return pd.read_parquet(BytesIO(dados))
    if sufixo == ".xlsx":
        return pd.read_excel(BytesIO(dados), engine="openpyxl", dtype=str, keep_default_na=False)
    try:
        valor = json.loads(dados.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise DataValidationError(f"JSON inválido: {origem}") from exc
    if isinstance(valor, dict):
        for chave in ("data", "value"):
            if isinstance(valor.get(chave), list):
                valor = valor[chave]
                break
        else:
            if valor and all(isinstance(item, dict) for item in valor.values()):
                valor = pd.DataFrame(valor, dtype=object).to_dict("records")
    if not isinstance(valor, list):
        raise DataValidationError(f"O JSON não contém uma lista de registros: {origem}")
    return pd.DataFrame(valor, dtype=object)


def ler_como_texto(caminho: str | Path) -> pd.DataFrame:
    """Tabela do arquivo, com os códigos como estão. ZIP: um único arquivo de dados."""
    arquivo = Path(caminho).expanduser()
    if not arquivo.is_file():
        raise DataValidationError(f"Arquivo não encontrado: {arquivo}")
    sufixo = arquivo.suffix.lower()
    try:
        if sufixo == ".zip":
            with ZipFile(arquivo) as pacote:
                # comprovantes e históricos acompanham a tabela e não são dados
                membros = [m for m in pacote.infolist() if not m.is_dir()
                           and Path(m.filename).suffix.lower() in SUFIXOS
                           and not m.filename.endswith((".origem.json", ".historico.json"))]
                if len(membros) != 1:
                    raise DataValidationError(
                        "O ZIP precisa ter exatamente um arquivo de dados (CSV, TSV, Parquet, "
                        f"JSON ou XLSX); este tem {len(membros)}.")
                if membros[0].flag_bits & 0x1:
                    raise DataValidationError("ZIP protegido por senha não é aceito.")
                if membros[0].file_size > _LIMITE_NO_ZIP:
                    raise DataValidationError("O arquivo dentro do ZIP passa de 1 GB.")
                return _como_texto(pacote.read(membros[0]),
                                   Path(membros[0].filename).suffix.lower(), membros[0].filename)
        if sufixo not in SUFIXOS:
            raise DataValidationError(
                f"Não sei ler arquivos {sufixo or 'sem extensão'}. Use CSV, TSV, Parquet, JSON, "
                "XLSX ou ZIP.")
        return _como_texto(arquivo.read_bytes(), sufixo, str(arquivo))
    except DataValidationError:
        raise
    except BadZipFile as exc:
        raise DataValidationError("O arquivo ZIP está incompleto ou corrompido.") from exc
    except (ValueError, OSError, KeyError) as exc:
        raise DataValidationError(f"Não consegui ler o arquivo: {exc}") from exc


def _vazios(coluna: pd.Series) -> pd.Series:
    return coluna.isna() | coluna.astype("string").str.strip().eq("").fillna(True)


def parece_municipio(nome: str, valores: pd.Series) -> bool:
    """Códigos do IBGE de 6 ou 7 dígitos com prefixo de estado conhecido."""
    if valores.empty:
        return False
    codigos = valores.str.fullmatch(r"[0-9]{6,7}")
    if codigos.mean() < 0.95:
        return False
    # códigos como 999999 ("ignorado") são comuns; o nome e o formato já indicam município
    conhecidos = valores[codigos].str[:2].astype(int).isin(IBGE_UF_CODES).mean() >= 0.7
    return bool(conhecidos and re.search(r"mun|ibge|cidade", nome, re.IGNORECASE))


def parece_ano(nome: str, valores: pd.Series) -> bool:
    if valores.empty or not valores.str.fullmatch(r"(19|20)[0-9]{2}(\.0)?").all():
        return False
    return bool(re.search(r"ano|year|periodo|período", nome, re.IGNORECASE))


def parece_data(nome: str, valores: pd.Series) -> bool:
    if valores.empty:
        return False
    amostra = valores.head(5000)
    formatos = (r"\d{4}-\d{2}-\d{2}([ T].*)?", r"\d{1,2}/\d{1,2}/\d{4}")
    if any(amostra.str.fullmatch(f).mean() >= 0.95 for f in formatos):
        return True
    # ddmmaaaa, como no DATASUS: só quando o nome diz que é data
    return bool(re.match(r"(dt|data|date)", nome, re.IGNORECASE)
                and amostra.str.fullmatch(r"(0[1-9]|[12]\d|3[01])(0[1-9]|1[0-2])(19|20)\d\d")
                .mean() >= 0.95)


# CPF, CNPJ ou e-mail no lugar do nome da coluna: o arquivo não tem cabeçalho
_DADO_PESSOAL = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}|\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|[^@\s]+@[^@\s]+\.\w+")
_AVISO_SEM_CABECALHO = ("Atenção: a primeira linha parece ser um dado, não o nome das colunas. "
                        "Não mostro esses valores.")


def perfil_da_tabela(tabela: pd.DataFrame) -> dict:
    nomes = [str(c) for c in tabela.columns]
    sem_cabecalho = any(_DADO_PESSOAL.search(n) for n in nomes)
    if sem_cabecalho:
        nomes = [f"coluna {i}" for i in range(1, len(nomes) + 1)]
    colunas = []
    for posicao, nome in enumerate(nomes):
        coluna = tabela.iloc[:, posicao]
        vazios = _vazios(coluna)
        presentes = coluna[~vazios].astype("string").str.strip()
        indicios = [rotulo for rotulo, teste in (("município", parece_municipio),
                                                 ("ano", parece_ano), ("data", parece_data))
                    if teste(nome, presentes)]
        colunas.append({
            "nome": nome, "vazios": int(vazios.sum()),
            "constante": bool(len(tabela) > 1 and coluna.astype("string").nunique(dropna=False) == 1),
            "com_zero_a_esquerda": bool(presentes.str.fullmatch(r"0[0-9]+").any()),
            "parece": indicios,
        })
    try:
        iguais = int(tabela.duplicated(keep=False).sum())
    except TypeError:  # valores compostos (listas, objetos) vindos de JSON
        iguais = int(tabela.astype("string").duplicated(keep=False).sum())
    return {"linhas": int(len(tabela)), "colunas": colunas, "linhas_iguais": iguais,
            "sem_cabecalho": sem_cabecalho}


def perfil_do_arquivo(caminho: str | Path) -> dict:
    perfil = perfil_da_tabela(ler_como_texto(caminho))
    perfil["arquivo"] = Path(caminho).name
    perfil["origem"] = _origem(Path(caminho).expanduser())
    return perfil


def _lista(nomes: list[str], limite: int = 4) -> str:
    if not nomes:
        return "nenhuma"
    resto = len(nomes) - limite
    return ", ".join(nomes[:limite]) + (f" e mais {resto}" if resto > 0 else "")


def _numero(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")


def telas(perfil: dict) -> list[str]:
    """Resumo de no máximo 12 linhas."""
    colunas = perfil["colunas"]
    com_vazios = [c for c in colunas if c["vazios"]]
    linhas = [
        f"Arquivo: {perfil['arquivo']}",
        f"{_numero(perfil['linhas'])} {'linha' if perfil['linhas'] == 1 else 'linhas'} e "
        f"{len(colunas)} {'coluna' if len(colunas) == 1 else 'colunas'}.",
        f"Colunas com vazios: {len(com_vazios)}"
        + (f" ({_lista([c['nome'] for c in com_vazios])})." if com_vazios else "."),
        "Colunas sempre iguais: " + _lista([c["nome"] for c in colunas if c["constante"]]) + ".",
    ]
    if perfil.get("sem_cabecalho"):
        linhas.insert(1, _AVISO_SEM_CABECALHO)
    if perfil["linhas_iguais"]:
        linhas.append(f"Linhas repetidas: {_numero(perfil['linhas_iguais'])} "
                      "(não é necessariamente erro).")
    else:
        linhas.append("Linhas repetidas: nenhuma.")
    for rotulo, titulo in (("município", "Parecem código de município"), ("ano", "Parecem ano"),
                           ("data", "Parecem data")):
        achadas = [c["nome"] for c in colunas if rotulo in c["parece"]]
        linhas.append(f"{titulo}: {_lista(achadas)}.")
    zeros = [c["nome"] for c in colunas if c["com_zero_a_esquerda"]]
    if zeros:
        linhas.append(f"Zeros à esquerda preservados em: {_lista(zeros)}.")
    return linhas[:LINHAS_DE_TELA]


def _significados(perfil: dict) -> list[str]:
    """Definições só existem quando a origem diz qual é o conjunto."""
    origem = perfil.get("origem") or {}
    conjunto = str(origem.get("dataset_id") or origem.get("source_id") or "")
    if not dictionaries_for(conjunto):
        return []
    linhas, sem, fontes = ["", "O QUE CADA COLUNA SIGNIFICA"], [], {}
    for coluna in perfil["colunas"]:
        definicao = column_definition(conjunto, coluna["nome"], origem.get("value_column"))
        if definicao is None:
            sem.append(coluna["nome"])
            continue
        texto = f"- {coluna['nome']}: {definicao['meaning']}"
        if definicao["care"]:
            texto += f" Cuidado: {definicao['care']}"
        linhas.append(f"{texto} [{VERIFICACAO[definicao['verification']]}]")
        if definicao["verification"] != "codigo_do_indicia":
            fontes[definicao["source_title"]] = (definicao["source_url"], definicao["consulted_on"])
    if sem:
        linhas.append(f"- Sem definição: {', '.join(sem)}.")
    linhas += [f"Fonte: {titulo} — {url} (consultada em {data})." for titulo, (url, data) in fontes.items()]
    return linhas


def _origem(arquivo: Path) -> dict:
    registro = arquivo.with_name(f"{arquivo.stem}.origem.json")
    try:
        dados = json.loads(registro.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def relatorio_completo(perfil: dict) -> str:
    linhas = ["PERFIL DO ARQUIVO", "", *telas(perfil), "", "COLUNA POR COLUNA"]
    for coluna in perfil["colunas"]:
        notas = [f"{_numero(coluna['vazios'])} vazios"]
        if coluna["constante"]:
            notas.append("sempre o mesmo valor")
        if coluna["com_zero_a_esquerda"]:
            notas.append("tem zeros à esquerda")
        notas += [f"parece {indicio}" for indicio in coluna["parece"]]
        linhas.append(f"- {coluna['nome']}: {', '.join(notas)}.")
    linhas += _significados(perfil)
    linhas += ["", "\"Parece\" é um palpite pelo nome e pelo formato; confira na documentação da "
               "fonte.", "Nenhum registro é mostrado aqui. O arquivo original não foi alterado."]
    return "\n".join(linhas) + "\n"


def salvar_perfil(caminho: str | Path) -> dict:
    """Grava <nome>.perfil.txt ao lado do arquivo, sem sobrescrever nada."""
    arquivo = Path(caminho).expanduser()
    perfil = perfil_do_arquivo(arquivo)
    destino = arquivo.with_name(f"{arquivo.stem}.perfil.txt")
    numero = 2
    while destino.exists():
        destino = arquivo.with_name(f"{arquivo.stem}.perfil-{numero}.txt")
        numero += 1
    with destino.open("x", encoding="utf-8", newline="\n") as saida:
        saida.write(relatorio_completo(perfil))
    record("perfil", inputs=[arquivo], outputs=[destino], beside=arquivo)
    return {"relatorio": str(destino.resolve()), "perfil": perfil, "tela": telas(perfil)}
