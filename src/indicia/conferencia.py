"""Confere se uma tabela baixada continua igual ao que o comprovante registrou."""
from __future__ import annotations

import hashlib
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Iterable

IGUAL = "igual"
ALTERADO = "alterado"
SEM_COMPROVANTE = "sem_comprovante"
COMPROVANTE_INVALIDO = "comprovante_invalido"
SEM_TABELA = "sem_tabela"
ILEGIVEL = "ilegivel"

_SUFIXO = ".origem.json"
_LIMITE_COMPROVANTE = 1024 * 1024

_MENSAGENS = {
    IGUAL: "✅ {nome}: está igual ao original registrado no comprovante.",
    ALTERADO: (
        "⚠️ {nome}: foi alterado depois do download. Salvar pelo Excel já pode causar isso. "
        "Para análise, baixe os dados de novo e guarde uma cópia sem mexer."
    ),
    SEM_COMPROVANTE: (
        "❓ {nome}: não achei o comprovante ({base}.origem.json). "
        "Envie o arquivo .zip que o INDICIA entregou."
    ),
    COMPROVANTE_INVALIDO: "❓ {nome}: o comprovante está estragado ou não é de um download do INDICIA.",
    SEM_TABELA: "❓ {nome}: achei o comprovante, mas a tabela .csv não está junto.",
    ILEGIVEL: "❓ {nome}: não consegui abrir este arquivo. Escolha o .zip ou o .csv do INDICIA.",
}


@dataclass(frozen=True)
class Conferencia:
    nome: str
    situacao: str

    @property
    def mensagem(self) -> str:
        return _MENSAGENS[self.situacao].format(nome=self.nome, base=Path(self.nome).stem)


def _sha256(stream: IO[bytes]) -> str:
    digest = hashlib.sha256()
    for bloco in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(bloco)
    return digest.hexdigest()


def _comparar(nome: str, tabela: IO[bytes], comprovante: bytes) -> Conferencia:
    try:
        esperado = json.loads(comprovante.decode("utf-8-sig"))["csv_sha256"].lower()
        if len(esperado) != 64:
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        return Conferencia(nome, COMPROVANTE_INVALIDO)
    return Conferencia(nome, IGUAL if _sha256(tabela) == esperado else ALTERADO)


def _conferir_zip(caminho: Path) -> list[Conferencia]:
    resultados = []
    with zipfile.ZipFile(caminho) as pacote:
        nomes = set(pacote.namelist())
        for nome in sorted(nomes):
            if nome.lower().endswith(".csv"):
                recibo = nome[:-4] + _SUFIXO
                if recibo not in nomes:
                    resultados.append(Conferencia(nome, SEM_COMPROVANTE))
                    continue
                with pacote.open(recibo) as stream:
                    conteudo = stream.read(_LIMITE_COMPROVANTE)
                with pacote.open(nome) as tabela:
                    resultados.append(_comparar(nome, tabela, conteudo))
            elif nome.endswith(_SUFIXO) and nome[: -len(_SUFIXO)] + ".csv" not in nomes:
                resultados.append(Conferencia(nome, SEM_TABELA))
    return resultados or [Conferencia(caminho.name, ILEGIVEL)]


def conferir(caminho: str | Path) -> list[Conferencia]:
    """Confere um ``.zip`` do INDICIA ou um ``.csv`` com o comprovante ao lado."""
    caminho = Path(caminho).expanduser()
    try:
        if caminho.suffix.lower() == ".zip":
            return _conferir_zip(caminho)
        if caminho.name.endswith(_SUFIXO):
            caminho = caminho.with_name(caminho.name[: -len(_SUFIXO)] + ".csv")
            if not caminho.exists():
                return [Conferencia(caminho.name, SEM_TABELA)]
        if caminho.suffix.lower() != ".csv":
            return [Conferencia(caminho.name, ILEGIVEL)]
        with caminho.open("rb") as tabela:
            recibo = caminho.with_name(caminho.stem + _SUFIXO)
            if not recibo.exists():
                return [Conferencia(caminho.name, SEM_COMPROVANTE)]
            with recibo.open("rb") as stream:
                return [_comparar(caminho.name, tabela, stream.read(_LIMITE_COMPROVANTE))]
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
        return [Conferencia(caminho.name, ILEGIVEL)]


def explicar(caminhos: Iterable[str | Path]) -> str:
    """Texto em português para os arquivos que a pessoa escolheu."""
    escolhidos = [Path(c) for c in caminhos]
    if not escolhidos:
        return "Nenhum arquivo foi escolhido. Aperte o ▶ de novo e escolha o .zip."
    tabelas = {c.stem for c in escolhidos if c.suffix.lower() == ".csv"}
    mensagens = [
        resultado.mensagem
        for c in escolhidos
        if not (c.name.endswith(_SUFIXO) and c.name[: -len(_SUFIXO)] in tabelas)
        for resultado in conferir(c)
    ]
    return "\n".join(mensagens)
