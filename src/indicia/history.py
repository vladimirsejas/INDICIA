"""Identidade de um conjunto de dados e histórico das operações que o produziram.

Fica em ``<arquivo>.historico.json``, ao lado do arquivo. Não substitui o
``.origem.json``. Guarda nomes de arquivo (sem pastas), hashes e parâmetros;
nunca valores das tabelas.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1
KINDS = ("download", "conversao", "juncao", "perfil", "estudo", "auditoria", "grade", "pacote", "parecidas")


@dataclass(frozen=True)
class DatasetIdentity:
    file: str
    sha256: str
    size_bytes: int
    dataset_id: str | None = None


@dataclass(frozen=True)
class Operation:
    kind: str
    inputs: tuple[DatasetIdentity, ...]
    outputs: tuple[DatasetIdentity, ...]
    parameters: dict = field(default_factory=dict)
    date_utc: str = ""
    indicia_version: str = ""


def _version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("indicia")
    except PackageNotFoundError:
        return "desenvolvimento"


def identify(path: str | Path) -> DatasetIdentity:
    arquivo = Path(path)
    digest = hashlib.sha256()
    with arquivo.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    conjunto = None
    try:
        origem = json.loads(arquivo.with_name(f"{arquivo.stem}.origem.json")
                            .read_text(encoding="utf-8"))
        conjunto = origem.get("dataset_id") or origem.get("source_id")
    except (OSError, UnicodeError, ValueError, AttributeError):
        pass
    return DatasetIdentity(arquivo.name, digest.hexdigest(), arquivo.stat().st_size, conjunto)


def history_path(path: str | Path) -> Path:
    arquivo = Path(path)
    return arquivo.with_name(f"{arquivo.name}.historico.json")


def load_history(path: str | Path) -> list[dict]:
    """Operações registradas de um arquivo; lista vazia se não houver registro legível."""
    try:
        dados = json.loads(history_path(path).read_text(encoding="utf-8"))
        return list(dados["operations"]) if dados["schema_version"] == SCHEMA_VERSION else []
    except (OSError, UnicodeError, ValueError, KeyError, TypeError):
        return []


def record(kind: str, *, inputs: list = (), outputs: list, parameters: dict | None = None,
           beside: str | Path | None = None) -> Path | None:
    """Acrescenta uma operação ao histórico de ``beside`` (padrão: a primeira saída).

    O histórico das entradas vai junto. Falhar ao registrar não desfaz a operação:
    nesse caso devolve None.
    """
    if kind not in KINDS:
        raise ValueError(f"Operação desconhecida: {kind}")
    temporario = None
    try:
        alvo = history_path(beside if beside is not None else outputs[0])
        operacao = Operation(
            kind, tuple(identify(p) for p in inputs), tuple(identify(p) for p in outputs),
            json.loads(json.dumps(parameters or {}, default=str)),
            datetime.now(timezone.utc).isoformat(timespec="seconds"), _version())
        anteriores = []
        for origem in [*inputs, beside if beside is not None else outputs[0]]:
            for antiga in load_history(origem):
                if antiga not in anteriores:
                    anteriores.append(antiga)
        texto = json.dumps({"schema_version": SCHEMA_VERSION,
                            "operations": [*anteriores, asdict(operacao)]},
                           ensure_ascii=False, indent=2)
        descritor, temporario = tempfile.mkstemp(prefix=".historico.", suffix=".part",
                                                 dir=alvo.parent)
        with os.fdopen(descritor, "w", encoding="utf-8", newline="\n") as saida:
            saida.write(texto + "\n")
        os.replace(temporario, alvo)
        return alvo
    except OSError:
        return None
    finally:
        if temporario:
            Path(temporario).unlink(missing_ok=True)


_FRASES = {"download": "Baixado", "conversao": "Convertido", "juncao": "Juntado",
           "perfil": "Resumido (perfil)", "estudo": "Usado em um estudo",
           "auditoria": "Conferida a integração"}


def describe(path: str | Path) -> list[str]:
    """Histórico em frases simples, com aviso se o arquivo mudou depois do registro."""
    arquivo = Path(path)
    operacoes = load_history(arquivo)
    if not operacoes:
        return ["Este arquivo não tem histórico registrado."]
    linhas = [f"Histórico de {arquivo.name}:"]
    for numero, operacao in enumerate(operacoes, start=1):
        entradas = ", ".join(i["file"] for i in operacao["inputs"])
        frase = f"{numero}. {_FRASES.get(operacao['kind'], operacao['kind'])} em {operacao['date_utc'][:10]}"
        linhas.append(frase + (f", a partir de {entradas}." if entradas else "."))
    conhecidos = {o["sha256"] for op in operacoes for o in (*op["inputs"], *op["outputs"])
                  if o["file"] == arquivo.name}
    if conhecidos and arquivo.is_file() and identify(arquivo).sha256 not in conhecidos:
        linhas.append("Atenção: o arquivo mudou depois do último registro.")
    return linhas
