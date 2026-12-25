"""Pacote de reprodução pronto para depósito (por exemplo, Zenodo)."""
from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path
from typing import Any

from .manuscript import readiness_checks, render_manuscript_support
from .reporting import report_to_json


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_reproducibility_package(report: dict[str, Any], output_dir: str | Path, *,
                                  outliers: dict[str, Any] | None = None, scan_result: dict[str, Any] | None = None,
                                  include_files: list[str | Path] | None = None,
                                  data_doi: str | None = None, code_url: str | None = None,
                                  name: str = "indicia_package",
                                  omitted_files: list[dict[str, Any]] | None = None) -> Path:
    """Gera ``<name>.zip`` com relatório, texto de apoio, conferência, SHA256SUMS e LEIAME."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    members: dict[str, bytes] = {
        "report/indicia_report.json": (report_to_json(report) + "\n").encode("utf-8"),
        "report/indicia_manuscript_support.md":
            render_manuscript_support(report, data_doi=data_doi, code_url=code_url).encode("utf-8"),
        "report/readiness_checks.json":
            (json.dumps(readiness_checks(report), ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    }
    if outliers is not None:
        members["report/robust_outliers.json"] = (report_to_json(outliers) + "\n").encode("utf-8")
    if scan_result is not None:
        members["report/association_scan.json"] = (report_to_json(scan_result) + "\n").encode("utf-8")
    for path in include_files or []:
        file = Path(path)
        base_name = file.name
        member = f"data/{base_name}"
        if member in members:
            stem, suffix = file.stem, file.suffix
            number = 2
            while f"data/{stem}__{number}{suffix}" in members:
                number += 1
            member = f"data/{stem}__{number}{suffix}"
        members[member] = file.read_bytes()
    if len(members) != len(set(members)):
        raise ValueError("Duplicate member names in package")
    sums = "".join(f"{_sha(data)}  {member}\n" for member, data in sorted(members.items()))
    members["SHA256SUMS.txt"] = sums.encode("utf-8")
    members["LEIAME.md"] = _readme(report, sorted(members), data_doi, code_url, omitted_files).encode("utf-8")
    target = out / f"{name}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for member in sorted(members):
            info = zipfile.ZipInfo(member, date_time=(2020, 1, 1, 0, 0, 0))   # zip determinístico
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, members[member])
    return target


def _readme(report: dict[str, Any], files: list[str], data_doi: str | None, code_url: str | None,
            omitted_files: list[dict[str, Any]] | None = None) -> str:
    lines = ["# Pacote de reprodução (INDICIA)", "", "## Pergunta", "", report["question"], "",
             "## Arquivos", ""] + [f"- {f}" for f in files] + [
             "", "## Como conferir", "",
             "Compare cada linha de SHA256SUMS.txt com o SHA-256 do arquivo correspondente.",
             "As fontes públicas e seus hashes estão em report/indicia_report.json (campo sources e provenance).",
             "", "## Como repetir", "",
             "Instale o INDICIA e rode a demonstração com o cache registrado (modo offline) ou com acesso à internet.",
             "", "## Citação e depósito", "",
             f"DOI dos dados: {data_doi or '[PREENCHER]'}. Código: {code_url or '[PREENCHER]'}.", "",
             report["interpretation_warning"], ""]
    if omitted_files:
        lines.extend(["## Arquivos de entrada não incluídos (50 MB ou mais)", "",
                      "Os arquivos abaixo não foram copiados para o ZIP por excederem o limite. "
                      "Os hashes permitem conferir a identidade dos arquivos originais.", ""])
        for item in omitted_files:
            lines.append(
                f"- {item['path']} — {item['size_bytes']} bytes — SHA-256: {item['sha256']}"
            )
        lines.append("")
    return "\n".join(lines)
