"""Pacote de reprodução pronto para depósito (por exemplo, Zenodo)."""
from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path
from typing import Any

from .data import DataValidationError
from .history import record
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


def build_integration_package(panel_csv: str | Path, output_dir: str | Path, *,
                              name: str | None = None) -> Path:
    """Zip da grade município x ano: dados, origens, auditoria, somas e citação.

    Não é gerado se a auditoria tiver FALHOU, se algum arquivo mudou depois da auditoria
    ou se a releitura da grade não conferir.
    """
    import re

    panel = Path(panel_csv).expanduser()
    audit = panel.with_name(f"{panel.stem}.auditoria.txt")
    if not panel.is_file() or not audit.is_file():
        raise DataValidationError("Preciso da grade e do arquivo .auditoria.txt ao lado dela.")
    text = audit.read_text(encoding="utf-8")
    if "- FALHOU:" in text or "Situação geral: FALHOU" in text:
        raise DataValidationError("A auditoria tem FALHOU: o pacote não foi gerado.")
    expected = re.search(r"SHA-256 da grade: ([0-9a-f]{64})", text)
    data = panel.read_bytes()
    if not expected or expected.group(1) != _sha(data):
        raise DataValidationError("A grade mudou depois da auditoria: o pacote não foi gerado.")
    sources = []
    listed = re.findall(r"FONTE: (.+)\nSHA-256: ([0-9a-f]{64})", text)
    listed += re.findall(r"Tabela oficial: (.+) \(SHA-256 ([0-9a-f]{64})\)", text)
    for source, digest in listed:
        path = panel.with_name(source)
        if not path.is_file():
            path = next((p for p in panel.parent.rglob(source) if p.is_file()), path)
        if not path.is_file() or _sha(path.read_bytes()) != digest:
            raise DataValidationError(f"A fonte {source} não está aqui ou mudou: sem pacote.")
        sources.append(path)
    members = {f"data/{panel.name}": data, f"audit/{audit.name}": audit.read_bytes()}
    citations = []
    for path in sources:
        members[f"sources/{path.name}"] = path.read_bytes()
        origin = path.with_name(f"{path.stem}.origem.json")
        if origin.is_file():
            members[f"sources/{origin.name}"] = origin.read_bytes()
            meta = json.loads(origin.read_text(encoding="utf-8"))
            citations.append(f"- {meta.get('institution', 'instituição não informada')}. "
                             f"{meta.get('source_url', '')} (acesso em "
                             f"{str(meta.get('acquisition_date_utc', ''))[:10]}).")
        else:
            citations.append(f"- {path.name}: sem registro de origem.")
    outside = panel.with_name(f"{panel.stem}.sem-municipio.csv")
    if outside.is_file():
        members[f"audit/{outside.name}"] = outside.read_bytes()
    members["CITACAO.md"] = ("# Fontes a citar\n\n" + "\n".join(citations)
                             + "\n\nFerramenta: INDICIA.\n").encode("utf-8")
    members["SHA256SUMS.txt"] = "".join(
        f"{_sha(content)}  {member}\n" for member, content in sorted(members.items())).encode()
    members["LEIAME.md"] = (
        "# Pacote da integração (INDICIA)\n\n"
        "data/ é a grade; sources/ são as entradas e de onde vieram; audit/ é o que casou e o "
        "que ficou de fora. Confira com SHA256SUMS.txt. Cobertura não é correção, e nada aqui "
        "mostra causa.\n").encode("utf-8")
    out = Path(output_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{name or panel.stem}.zip"
    if target.exists():
        raise DataValidationError(f"O pacote já existe: {target}")
    with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as archive:
        for member in sorted(members):
            info = zipfile.ZipInfo(member, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, members[member])
    record("pacote", inputs=[panel, audit, *sources], outputs=[target], parameters={})
    return target
