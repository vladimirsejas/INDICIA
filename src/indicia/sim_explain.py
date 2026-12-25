"""Explicação local e legível de arquivos SIM, sem alterar os microdados."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path

import pandas as pd


_DICTIONARY_PATH = Path(__file__).with_name("data") / "sim_dictionary.json"


def load_sim_dictionary() -> dict:
    """Carrega o dicionário SIM empacotado; não consulta a internet."""
    return json.loads(_DICTIONARY_PATH.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_empty(series: pd.Series) -> pd.Series:
    return series.astype("string").str.strip().eq("").fillna(True)


def _origin_sentences(csv_path: Path) -> list[str]:
    """Descreve apenas os metadados que já existem no sidecar de origem."""
    sidecar = csv_path.with_name(f"{csv_path.stem}.origem.json")
    if not sidecar.is_file():
        return ["Não encontrei o arquivo de origem .origem.json ao lado do CSV."]
    try:
        origin = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ["Não consegui ler o arquivo de origem .origem.json."]
    labels = {
        "institution": "Instituição",
        "name": "Conjunto de dados",
        "source_description": "Descrição da fonte",
        "source_url": "Endereço usado pelo INDICIA",
        "origin_url": "Endereço da origem dos dados",
        "acquisition_date_utc": "Data de aquisição (UTC)",
        "registration_date_utc": "Data de registro (UTC)",
        "pysus_version": "Versão do PySUS",
        "dataset_id": "Identificador do conjunto",
        "source_id": "Identificador da fonte",
        "file_sha256": "Hash do arquivo de origem",
        "csv_sha256": "Hash do CSV",
        "live_status": "Situação da consulta ao vivo",
        "served_from_cache": "Arquivo recuperado do cache",
    }
    sentences = [
        f"{label}: {origin[key]}."
        for key, label in labels.items()
        if origin.get(key) is not None and origin.get(key) != ""
    ]
    parameters = origin.get("parameters")
    if isinstance(parameters, dict) and parameters:
        details = "; ".join(f"{key}: {value}" for key, value in parameters.items())
        sentences.append(f"Parâmetros da consulta: {details}.")
    return sentences or ["O arquivo .origem.json não contém campos de origem preenchidos."]


def _explain_column(name: str, values: pd.Series, definition: dict) -> list[str]:
    lines = [f"{definition['name_pt']} ({name}). {definition['meaning']}"]
    if definition.get("format"):
        lines.append(f"Formato: {definition['format'].rstrip('.')}.")
    accepted = definition.get("accepted_codes")
    if isinstance(accepted, dict):
        codes = "; ".join(f"{code} significa {label}" for code, label in accepted.items())
        lines.append(f"Códigos: {codes}.")
        normalized = values.astype("string").str.strip()
        present = normalized[~_is_empty(normalized)]
        unknown = Counter(present[~present.isin(accepted)].tolist())
        if unknown:
            details = "; ".join(
                f"{code} ({count} ocorrência(s))" for code, count in sorted(unknown.items())
            )
            lines.append(f"Códigos não reconhecidos: {details}.")
        else:
            lines.append("Códigos não reconhecidos: nenhum encontrado.")
    elif accepted is None:
        lines.append("O dicionário consultado não apresenta uma lista fechada de códigos aceitos.")
    lines.append(f"Cuidado ao analisar: {definition['care']}")
    lines.append(f"Valores vazios: {int(_is_empty(values).sum())}.")
    return lines


def explain_sim_csv(csv_file: str | Path) -> dict:
    """Gera um TXT simples ao lado do CSV, preservando os bytes originais."""
    csv_path = Path(csv_file)
    if not csv_path.is_file():
        raise FileNotFoundError(csv_path)
    before_hash = _sha256(csv_path)
    frame = pd.read_csv(csv_path, dtype="string", keep_default_na=False)
    definitions = load_sim_dictionary()["fields"]
    explained = []
    unexplained = []
    row_label = "linha" if len(frame) == 1 else "linhas"
    column_label = "coluna" if len(frame.columns) == 1 else "colunas"
    screen_lines = [
        f"Entenda seus dados do SIM: {len(frame)} {row_label} e "
        f"{len(frame.columns)} {column_label}."
    ]
    document = load_sim_dictionary()["document"]
    report_lines = ["ENTENDA SEUS DADOS — SIM", ""]

    for column in frame.columns:
        canonical = str(column).strip().upper()
        definition = definitions.get(canonical)
        if definition is None or definition.get("status") != "verified":
            unexplained.append((str(column), int(_is_empty(frame[column]).sum())))
            continue
        details = _explain_column(str(column), frame[column], definition)
        explained.append(str(column))
        screen_lines.extend(details)
        report_lines.extend(details)
        report_lines.append("")

    unknown_names = ", ".join(name for name, _ in unexplained) if unexplained else "nenhuma"
    unknown_empty = "; ".join(f"{name}: {empty} vazio(s)" for name, empty in unexplained)
    if unexplained:
        report_lines.append(
            f"Colunas sem explicação: {len(unexplained)}. Nomes: {unknown_names}. "
            f"Valores vazios: {unknown_empty}."
        )
    else:
        report_lines.append("Colunas sem explicação: nenhuma.")
    report_lines.extend([
        "",
        f"Resumo da planilha: {len(frame)} {row_label} e {len(frame.columns)} {column_label}.",
        f"Hash SHA-256 do CSV: {before_hash}.",
        "",
        "ORIGEM DOS DADOS",
        *_origin_sentences(csv_path),
        "",
        f"Documento de referência: {document['title']}, versão {document['version']}.",
        f"Endereço oficial: {document['official_url']}.",
        document["access_note"],
        "",
        "O CSV original foi apenas lido. Nenhum valor foi alterado, recodificado ou salvo em outra cópia.",
    ])
    screen_lines.append(f"Outras {len(unexplained)} colunas ainda não têm explicação.")

    report_path = csv_path.with_name(f"{csv_path.stem}.entenda.txt")
    suffix = 2
    while report_path.exists():
        report_path = csv_path.with_name(f"{csv_path.stem}.entenda-{suffix}.txt")
        suffix += 1
    with report_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(report_lines) + "\n")
    after_hash = _sha256(csv_path)
    if after_hash != before_hash:
        report_path.unlink(missing_ok=True)
        raise RuntimeError("O CSV mudou durante a explicação; o relatório foi descartado.")
    return {
        "report": str(report_path.resolve()),
        "rows": len(frame),
        "columns": len(frame.columns),
        "csv_sha256": before_hash,
        "screen": screen_lines,
        "explained_columns": explained,
        "unknown_columns": [name for name, _ in unexplained],
    }
