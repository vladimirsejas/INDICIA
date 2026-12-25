"""Explicação local de arquivos SIM sem alterar os microdados originais."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path

import pandas as pd


_DICTIONARY_PATH = Path(__file__).with_name("data") / "sim_dictionary.json"
_MISSING_DEFINITION = "Não encontrei uma definição oficial cadastrada"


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


def _origin_details(csv_path: Path) -> tuple[dict | None, str]:
    sidecar = csv_path.with_name(f"{csv_path.stem}.origem.json")
    if not sidecar.is_file():
        return None, "Arquivo .origem.json não encontrado ao lado do CSV."
    try:
        payload = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None, "Não foi possível ler o arquivo .origem.json."
    keys = (
        "dataset_id", "source_id", "institution", "source_url", "origin_url",
        "source_description", "parameters", "acquisition_date_utc",
        "registration_date_utc", "pysus_version", "file_sha256", "csv_sha256",
        "live_status", "served_from_cache",
    )
    return {key: payload[key] for key in keys if key in payload}, "Dados copiados do .origem.json."


def _column_report(name: str, values: pd.Series, definitions: dict) -> tuple[list[str], str]:
    definition = definitions.get(name)
    lines = [f"### {name}"]
    if definition is None or definition.get("status") != "verified":
        lines.append(_MISSING_DEFINITION)
        return lines, f"{name}: {_MISSING_DEFINITION}."
    lines.append(f"**Nome comum:** {definition['name_pt']}.")
    lines.append(f"**Significado:** {definition['meaning']}")
    if definition.get("format"):
        lines.append(f"**Formato:** {definition['format']}.")
    accepted = definition.get("accepted_codes")
    if isinstance(accepted, dict):
        lines.append("**Códigos aceitos:** " + "; ".join(
            f"`{code}` = {label}" for code, label in accepted.items()
        ) + ".")
        normalized = values.astype("string").str.strip()
        present = normalized[~_is_empty(normalized)]
        unknown = Counter(present[~present.isin(accepted)].tolist())
        if unknown:
            lines.append("**Códigos não reconhecidos:** " + "; ".join(
                f"`{code}` ({count})" for code, count in sorted(unknown.items())
            ) + ".")
        else:
            lines.append("**Códigos não reconhecidos:** nenhum encontrado.")
    elif accepted is None:
        lines.append("**Códigos aceitos:** o verbete consultado não fornece uma lista fechada.")
    else:
        lines.append("**Códigos aceitos:** não se aplica; campo de data.")
    lines.append(f"**Cuidado:** {definition['care']}")
    document = load_sim_dictionary()["document"]
    lines.append(
        f"**Fonte oficial:** [{document['title']}]({document['official_url']}) "
        f"(versão {document['version']})."
    )
    return lines, f"{name}: {definition['name_pt']} — {definition['meaning']}"


def explain_sim_csv(csv_file: str | Path) -> dict:
    """Gera explicação ao lado do CSV, preservando seus bytes."""
    csv_path = Path(csv_file)
    if not csv_path.is_file():
        raise FileNotFoundError(csv_path)
    before_hash = _sha256(csv_path)
    frame = pd.read_csv(csv_path, dtype="string", keep_default_na=False)
    dictionary = load_sim_dictionary()
    definitions = dictionary["fields"]
    lines = [
        "# Entenda seus dados — SIM", "",
        "Este relatório descreve o CSV sem recodificar, renomear ou salvar uma cópia dos dados.",
        "", f"- **Linhas:** {len(frame)}", f"- **Colunas:** {len(frame.columns)}",
        f"- **SHA-256 do CSV antes da leitura:** `{before_hash}`", "",
        "## Colunas e significados", "",
    ]
    screen_lines = [f"Planilha SIM: {len(frame)} linhas e {len(frame.columns)} colunas."]
    unknown_columns = []
    for name in frame.columns:
        column_lines, screen_line = _column_report(name, frame[name], definitions)
        lines.extend(column_lines)
        lines.append(f"**Valores vazios:** {int(_is_empty(frame[name]).sum())}.")
        lines.append("")
        if name not in definitions or definitions[name].get("status") != "verified":
            unknown_columns.append(name)
        if len(screen_lines) <= 7:
            screen_lines.append(screen_line)

    lines.extend(["## Origem dos dados", ""])
    origin, origin_message = _origin_details(csv_path)
    lines.append(origin_message)
    if origin:
        lines.extend(["", "```json", json.dumps(origin, ensure_ascii=False, indent=2, default=str), "```"])
    else:
        lines.extend(["", "Nenhum dado de origem foi acrescentado além do que está disponível no arquivo .origem.json."])
    lines.extend([
        "", "## Limites do dicionário", "",
        f"- Colunas sem definição oficial cadastrada: {', '.join(unknown_columns) if unknown_columns else 'nenhuma'}.",
        "- Códigos só são marcados como não reconhecidos quando o dicionário local apresenta uma lista explícita de valores aceitos.",
        "- A presença de um código não substitui a leitura do documento oficial nem a avaliação metodológica.", "",
    ])
    report_path = csv_path.with_name(f"{csv_path.stem}.entenda.md")
    suffix = 2
    while report_path.exists():
        report_path = csv_path.with_name(f"{csv_path.stem}.entenda-{suffix}.md")
        suffix += 1
    with report_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(lines))
    after_hash = _sha256(csv_path)
    if after_hash != before_hash:
        report_path.unlink(missing_ok=True)
        raise RuntimeError("O CSV mudou durante a explicação; o relatório foi descartado.")
    return {
        "report": str(report_path.resolve()), "rows": len(frame), "columns": len(frame.columns),
        "csv_sha256": before_hash, "screen": screen_lines, "unknown_columns": unknown_columns,
    }
