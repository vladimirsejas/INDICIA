"""Conector genérico para tabulações TabNet (DATASUS e outros que usam o mesmo formulário).

Lê as opções do próprio formulário, envia a consulta por POST e guarda cada resposta bruta
no cache. O travessão "-" do TabNet não é preenchido: a coluna de valor fica vazia e o
texto original fica em ``<valor>_fonte``.
"""
from __future__ import annotations

import csv
import hashlib
import html
import re
import unicodedata
from typing import Callable
from urllib.parse import quote, urljoin

import pandas as pd

from ..data import DataValidationError
from ..sources import DataStore, _http_get
from .base import Capabilities, ConnectorResult

BASE = "http://tabnet.datasus.gov.br/cgi/"
UFS = tuple("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split())
TODAS = "TODAS_AS_CATEGORIAS__"
SEM_COLUNA = "--Não-Ativa--"
_SEM_REGISTRO = "nenhum registro"
_MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()


def _simples(texto: str) -> str:
    """Compara rótulos sem acento, caixa, espaço ou sublinhado."""
    decomposto = unicodedata.normalize("NFKD", texto)
    return re.sub(r"[\s_]+", " ", "".join(c for c in decomposto
                                          if not unicodedata.combining(c))).strip().casefold()


def nome_de_coluna(rotulo: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _simples(rotulo)).strip("_")


def ler_formulario(dados: bytes) -> dict:
    """Ação do formulário e, por lista, os pares (valor enviado, rótulo)."""
    texto = dados.decode("latin-1")
    acao = re.search(r'<form[^>]*action="([^"]+)"', texto, re.IGNORECASE)
    listas: dict[str, list[tuple[str, str]]] = {}
    for bloco in re.finditer(r"<select([^>]*)>(.*?)</select>", texto, re.IGNORECASE | re.DOTALL):
        nome = re.search(r'name="([^"]+)"', bloco.group(1), re.IGNORECASE)
        if not nome or nome.group(1).startswith("listahidden"):
            continue
        listas[html.unescape(nome.group(1))] = [
            (html.unescape(valor), html.unescape(rotulo).strip())
            for valor, rotulo in re.findall(r'value="([^"]*)"[^>]*>([^<\r\n]*)',
                                            bloco.group(2), re.IGNORECASE)]
    if not acao or "Arquivos" not in listas or "Linha" not in listas:
        raise DataValidationError("A página não é um formulário TabNet.")
    return {"acao": html.unescape(acao.group(1)), "listas": listas}


def _escolher(opcoes: list[tuple[str, str]], pedido: str, campo: str) -> tuple[str, str]:
    for valor, rotulo in opcoes:
        if _simples(pedido) in (_simples(valor), _simples(rotulo)):
            return valor, rotulo
    possiveis = ", ".join(r for _, r in opcoes[:40])
    raise DataValidationError(f"Não há {campo} {pedido!r} neste formulário. Opções: {possiveis}.")


def _filtrar(opcoes: list[tuple[str, str]], pedidos: list[str], campo: str) -> list[tuple[str, str]]:
    """Cada pedido é um código (ou começo de código) do rótulo, ou o rótulo inteiro."""
    escolhidas: list[tuple[str, str]] = []
    for pedido in pedidos:
        achadas = [(v, r) for v, r in opcoes if v != TODAS and (
            _simples(r) == _simples(pedido) or (pedido.isdigit() and r.startswith(pedido)))]
        if not achadas:
            raise DataValidationError(f"Não há {pedido!r} na lista {campo} deste formulário.")
        escolhidas += [o for o in achadas if o not in escolhidas]
    return escolhidas


def _periodo(rotulo: str) -> tuple[int, int | None] | None:
    achado = re.fullmatch(r"(?:([A-Za-z]{3})/)?((?:19|20)\d\d)", rotulo.strip())
    if not achado:
        return None
    mes = achado.group(1)
    return int(achado.group(2)), _MESES.index(mes.casefold()) + 1 if mes else None


def ler_prn(dados: bytes) -> tuple[list[str], list[list[str]]] | None:
    """Cabeçalho e linhas do bloco <PRE>; None quando a fonte diz que não há registro."""
    texto = dados.decode("latin-1")
    bloco = re.search(r"<pre>(.*?)</pre>", texto, re.IGNORECASE | re.DOTALL)
    if not bloco:
        if _SEM_REGISTRO in texto.casefold():
            return None
        raise DataValidationError("A resposta do TabNet não traz a tabela.")
    # entidades antes de separar: "Munic&iacute;pio" tem ";" dentro
    linhas = [linha for linha in html.unescape(bloco.group(1)).splitlines()
              if linha.startswith('"')]
    if not linhas:
        return None
    tabela = list(csv.reader(linhas, delimiter=";"))
    cabecalho = tabela[0]
    if any(len(linha) != len(cabecalho) for linha in tabela[1:]):
        raise DataValidationError("A tabela do TabNet tem linhas com número de colunas diferente.")
    return cabecalho, tabela[1:]


class SemRegistro(DataValidationError):
    """A fonte respondeu que não há registro: não é erro, mas também não vai para o cache."""


def validar_resposta(dados: bytes, citar: str = "") -> None:
    """Só entra no cache a tabela inteira: colunas iguais, linha Total e soma que confere."""
    lido = ler_prn(dados)
    if lido is None:
        raise SemRegistro("Nenhum registro selecionado.")
    if citar and citar not in html.unescape(dados.decode("latin-1")):
        raise DataValidationError(f"A resposta não cita o filtro pedido ({citar}).")
    cabecalho, linhas = lido
    total = next((x for x in linhas if x[0].strip().casefold() == "total"), None)
    if total is None:
        raise DataValidationError("A tabela do TabNet veio sem a linha Total (pode estar cortada).")
    partes = [x for x in linhas if x is not total]
    for i in range(1, len(cabecalho)):
        soma = sum(_numero(x[i]) or 0 for x in partes)
        if abs(soma - (_numero(total[i]) or 0)) > 0.5:
            raise DataValidationError(
                f"A soma da coluna {cabecalho[i]} não confere com o total da fonte.")


def _numero(texto: str) -> float | None:
    if texto in {"-", "...", ""}:
        return None
    try:
        return float(texto.replace(".", "").replace(",", "."))
    except ValueError as exc:
        raise DataValidationError(f"Valor inesperado do TabNet: {texto!r}.") from exc


def _corpo(campos: list[tuple[str, str]]) -> bytes:
    return "&".join(f"{quote(k, safe='', encoding='latin-1')}="
                    f"{quote(v, safe='', encoding='latin-1')}" for k, v in campos).encode("ascii")


class TabnetConnector:
    institution = "Ministério da Saúde — DATASUS (TabNet)"
    capabilities = Capabilities(
        "tabnet", ("definicao", "anos"),
        ("ufs", "linha", "coluna", "conteudo", "filtros", "separar", "mes", "base", "abrir",
         "so_com_valor"),
        "municipality_code, municipality_name, reference_year, valor e valor_fonte")

    def __init__(self, store: DataStore, http_get: Callable = _http_get,
                 avisar: Callable[[str], None] | None = None):
        self.store, self.http_get = store, http_get
        self.avisar = avisar or (lambda texto: None)

    def fetch(self, *, definicao: str, anos: list[int], ufs: list[str] | None = None,
              linha: str = "Município", coluna: str | None = None, conteudo: str | None = None,
              filtros: dict[str, list[str]] | None = None, separar: str | None = None,
              mes: int | None = None, base: str = BASE, valor: str = "quantidade",
              conjunto: str = "tabnet", instituicao: str | None = None,
              abrir: str = "deftohtm.exe?",
              so_com_valor: bool = False,
              quebras: list[dict] | None = None,
              zeradas: bool = False) -> ConnectorResult:
        if not re.fullmatch(r"[a-z0-9_]+(/[a-z0-9_{}]+)+\.def", definicao):
            raise DataValidationError("A definição deve ser como sia/cnv/qa{uf}.def.")
        if not base.startswith(("http://", "https://")) or not base.endswith("/"):
            raise DataValidationError("A base do TabNet deve ser um endereço terminado em /.")
        anos = sorted(set(anos))
        if not anos:
            raise DataValidationError("Informe pelo menos um ano.")
        por_uf = "{uf}" in definicao
        ufs = [u.upper() for u in (ufs or [])]
        if por_uf and (not ufs or set(ufs) - set(UFS)):
            raise DataValidationError("Informe as UFs (siglas) desta tabulação.")
        filtros = filtros or {}
        if separar and separar not in filtros:
            raise DataValidationError("Só é possível separar por um filtro informado.")

        quadros, respostas, sem_registro, fora, sem_arquivo, escolhas = [], [], [], {}, [], {}
        for uf in ufs if por_uf else [None]:
            caminho = definicao.format(uf=uf.lower()) if uf else definicao
            endereco = urljoin(base, abrir + caminho)
            chave = hashlib.sha256(endereco.encode()).hexdigest()[:12]
            formulario = self.store.get(
                f"tabnet_form_{chave}", url=endereco, params={"definicao": caminho},
                fetcher=lambda: self.http_get(endereco, 180), validar=ler_formulario, suffix=".html")
            form = ler_formulario(formulario.path.read_bytes())
            listas = form["listas"]
            envio = urljoin(base, form["acao"])
            valor_linha, rotulo_linha = _escolher(listas["Linha"], linha, "linha")
            valor_coluna, rotulo_coluna = _escolher(listas["Coluna"], coluna or SEM_COLUNA, "coluna")
            valor_conteudo = (_escolher(listas["Incremento"], conteudo, "conteúdo")[0] if conteudo
                              else listas["Incremento"][0][0])
            coluna_e_ano = _simples(rotulo_coluna).startswith("ano ")

            arquivos = {}
            for arquivo, rotulo in listas["Arquivos"]:
                periodo = _periodo(rotulo)
                if periodo and (mes is None or periodo[1] in (None, mes)):
                    arquivos[arquivo] = periodo
            if coluna_e_ano:
                # o atendimento de um ano pode ser processado no ano seguinte
                usados = [a for a, (ano, _) in arquivos.items() if anos[0] <= ano <= anos[-1] + 1]
                lotes = [(None, usados)] if usados else []
            else:
                lotes = [(ano, [a for a, p in arquivos.items() if p[0] == ano]) for ano in anos]
                sem_arquivo += [f"{uf or 'BR'} {ano}" for ano, usados in lotes if not usados]
                lotes = [(ano, usados) for ano, usados in lotes if usados]

            fixos, separado = {}, [None]
            nomes_das_listas = {_simples(n[1:].replace("_", " ")): n for n in listas
                                if n.startswith("S")}
            for campo, pedidos in filtros.items():
                nome = nomes_das_listas.get(_simples(campo))
                if nome is None:
                    raise DataValidationError(f"Este formulário não tem o filtro {campo!r}.")
                opcoes = _filtrar(listas[nome], pedidos, campo)
                escolhas.setdefault(campo, set()).update(r for _, r in opcoes)
                if campo == separar:
                    separado = [(nome, v, r) for v, r in opcoes]
                else:
                    fixos[nome] = [v for v, _ in opcoes]

            for parte in separado:
                for ano, usados in lotes:
                    campos = [("Linha", valor_linha), ("Coluna", valor_coluna),
                              ("Incremento", valor_conteudo)]
                    campos += [("Arquivos", a) for a in usados]
                    for nome in (n for n in listas if n.startswith("S")):
                        if parte and nome == parte[0]:
                            campos.append((nome, parte[1]))
                        else:
                            campos += [(nome, v) for v in fixos.get(nome, [TODAS])]
                    if zeradas:  # a opção "Exibir linhas zeradas" do próprio formulário
                        campos.append(("zeradas", "exibirlz"))
                    campos += [("formato", "prn"), ("mostre", "Mostra")]
                    corpo = _corpo(campos)
                    rotulo_parte = " ".join(filter(None, (uf or "BR", str(ano or ""),
                                                          parte and parte[2].split()[0])))
                    self.avisar(f"Consultando {rotulo_parte}...")
                    params = {"definicao": caminho, "consulta": corpo.decode("ascii")}
                    citar = parte[2].split()[0] if parte else ""
                    try:
                        cache = self.store.get(
                            f"tabnet_{chave}", url=envio, params=params,
                            fetcher=lambda: self.http_get(envio, 600, corpo),
                            validar=lambda dados: validar_resposta(dados, citar), suffix=".html")
                    except DataValidationError as exc:
                        if isinstance(exc.__cause__, SemRegistro):
                            sem_registro.append(rotulo_parte)
                            continue
                        if isinstance(exc.__cause__, DataValidationError):
                            raise DataValidationError(
                                f"{exc} Motivo: {exc.__cause__}") from exc
                        raise
                    respostas.append({"consulta": rotulo_parte, "url": envio,
                                      "sha256": cache.sha256, "size_bytes": cache.size_bytes,
                                      "arquivos": usados, "acquired_at_utc": cache.acquired_at_utc,
                                      "served_from_cache": cache.from_cache})
                    lido = ler_prn(cache.path.read_bytes())
                    quadros.append(self._longo(
                        lido, rotulo_linha, rotulo_coluna, coluna_e_ano, anos, ano,
                        uf, parte and (separar, parte[2]), valor, fora))
        if not quadros:
            raise DataValidationError("A fonte não tem registros para essa consulta.")
        frame = pd.concat(quadros, ignore_index=True)
        if frame.empty:
            raise DataValidationError("A fonte não tem os anos pedidos para essa consulta.")

        descartadas = 0
        if so_com_valor:
            descartadas = int(frame[valor].isna().sum())
            frame = frame[frame[valor].notna()].reset_index(drop=True)

        parametros = {"definicao": definicao, "base": base, "ufs": ufs, "anos": anos,
                      "linha": linha, "coluna": coluna, "conteudo": conteudo, "mes": mes,
                      "filtros": filtros, "separar": separar, "abrir": abrir, "so_com_valor": so_com_valor}
        resumo = hashlib.sha256(repr(sorted(parametros.items())).encode()).hexdigest()[:8]
        dataset_id = f"{conjunto}_{resumo}"
        fonte = urljoin(base, abrir + definicao)
        digestos = [r["sha256"] for r in respostas]
        quebras = [q["nota"] for q in quebras or []
                   if any(anos[0] < ano <= anos[-1] for ano in q["anos"])]
        zeros = int((frame[f"{valor}_fonte"] == "-").sum())
        provenance = {
            "dataset_id": dataset_id, "institution": instituicao or self.institution,
            "source_url": fonte, "parameters": parametros, "value_column": valor,
            "file_sha256": (digestos[0] if len(digestos) == 1
                            else hashlib.sha256("\n".join(digestos).encode()).hexdigest()),
            "file_size_bytes": sum(r["size_bytes"] for r in respostas),
            "acquisition_date_utc": max(r["acquired_at_utc"] for r in respostas),
            "served_from_cache": all(r["served_from_cache"] for r in respostas),
            "respostas": respostas, "opcoes_filtradas": {k: sorted(v) for k, v in escolhas.items()},
            "consultas_sem_registro": sem_registro, "anos_sem_arquivo": sem_arquivo,
            "colunas_fora_do_periodo": fora, "celulas_com_travessao": zeros,
            "linhas_sem_valor_descartadas": descartadas,
            "quebras_de_serie": quebras,
            "travessao": ('A legenda do TabNet define "-" como "Dado numérico igual a 0 não '
                          f'resultante de arredondamento". A coluna {valor} fica vazia e o "-" '
                          f"fica em {valor}_fonte."),
        }
        return ConnectorResult(dataset_id, provenance["institution"], fonte, parametros,
                               frame, provenance)

    @staticmethod
    def _longo(lido, rotulo_linha, rotulo_coluna, coluna_e_ano, anos, ano, uf, separado,
               valor, fora) -> pd.DataFrame:
        cabecalho, linhas = lido
        municipio = _simples(rotulo_linha).startswith("municipio")
        ativa = _simples(rotulo_coluna) != _simples("Não ativa")
        total = next((x for x in linhas if x[0] == "Total"), None)
        dados = [x for x in linhas if x[0] != "Total"]
        posicoes = list(range(1, len(cabecalho)))
        if ativa:
            posicoes = [i for i in posicoes if cabecalho[i] != "Total"]
        if coluna_e_ano:
            manter = []
            for i in posicoes:
                if cabecalho[i][:4].isdigit() and int(cabecalho[i][:4]) in anos:
                    manter.append(i)
                else:
                    fora[cabecalho[i]] = fora.get(cabecalho[i], 0) + (
                        _numero(total[i]) or 0 if total else 0)
            posicoes = manter
        registros = []
        for x in dados:
            registro: dict = {}
            if municipio:
                partes = re.fullmatch(r"(\d{6}) (.*)", x[0])
                registro["municipality_code"] = partes.group(1) if partes else ""
                registro["municipality_name"] = partes.group(2) if partes else x[0]
            else:
                registro[nome_de_coluna(rotulo_linha)] = x[0]
            for i in posicoes:
                item = dict(registro)
                if coluna_e_ano:
                    if len(cabecalho[i]) == 4:
                        item["reference_year"] = int(cabecalho[i])
                    else:
                        item["reference_year"] = int(cabecalho[i][:4])
                        item["ano_mes"] = cabecalho[i]
                else:
                    item["reference_year"] = ano
                    if ativa:
                        item[nome_de_coluna(rotulo_coluna)] = cabecalho[i]
                if separado:
                    codigo, _, nome = separado[1].partition(" ")
                    campo = nome_de_coluna(separado[0])
                    if codigo.isdigit():
                        item[f"{campo}_codigo"], item[f"{campo}_nome"] = codigo, nome
                    else:
                        item[campo] = separado[1]
                item[valor] = _numero(x[i])
                item[f"{valor}_fonte"] = x[i]
                if uf:
                    item["uf"] = uf
                registros.append(item)
        frame = pd.DataFrame(registros)
        if not frame.empty:
            numeros = frame[valor].dropna()
            if (numeros % 1 == 0).all():
                frame[valor] = frame[valor].astype("Int64")
        return frame
