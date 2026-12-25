"""Casos de uso de aquisição e publicação de tabelas com proveniência."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Callable

from .acquisition import AcquisitionError
from .connectors import BcbSgsConnector, IpeadataConnector, SidraConnector
from .connectors.datasus import PySUSSimConnector, PySUSSinascConnector, validate_request
from .data import DataValidationError
from .sources import DataStore


def _copy_exclusive(source: Path, destination: Path) -> None:
    """Fallback sem hard links; cria o destino exclusivamente e nunca o substitui."""
    with source.open("rb") as origin:
        descriptor = os.open(
            destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666
        )
        try:
            with os.fdopen(descriptor, "wb") as output:
                shutil.copyfileobj(origin, output, length=1024 * 1024)
                output.flush()
                os.fsync(output.fileno())
        except Exception:
            destination.unlink(missing_ok=True)
            raise


def _publish_no_replace(source: Path, destination: Path) -> None:
    """Publica sem sobrescrever: hard link quando disponível, cópia exclusiva senão."""
    try:
        os.link(source, destination)
    except FileExistsError:
        raise
    except OSError:
        # FAT/exFAT e alguns volumes virtuais não oferecem hard links.
        # O_EXCL reserva o nome sem corrida e impede substituir um arquivo existente.
        _copy_exclusive(source, destination)


def save_connector_result(result, folder: str | Path) -> dict:
    """Grava CSV + proveniência sem sobrescrever saídas existentes.

    Os dois arquivos são preparados em temporários no diretório de destino.
    A publicação usa hard link quando suportado e cópia exclusiva como fallback.
    Se o sidecar falhar, o CSV recém-publicado é revertido. Não há transação
    multi-arquivo resistente a encerramento abrupto entre as duas publicações.
    """
    folder = Path(folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", result.dataset_id).strip("._")
    if not safe_id:
        raise DataValidationError("O identificador do conjunto não produz um nome de arquivo seguro.")

    csv_path = folder / f"{safe_id}.csv"
    metadata_path = folder / f"{safe_id}.origem.json"
    if csv_path.exists() or metadata_path.exists():
        raise AcquisitionError(f"Já existe arquivo de saída para {result.dataset_id}: {folder}")

    def temporary_path(label: str) -> Path:
        descriptor, name = tempfile.mkstemp(
            prefix=f".{safe_id}.{label}.", suffix=".part", dir=folder
        )
        os.close(descriptor)
        return Path(name)

    temporary_csv = temporary_path("csv")
    temporary_json = temporary_path("origem")
    csv_published = False
    try:
        result.frame.to_csv(temporary_csv, index=False, encoding="utf-8")
        digest = hashlib.sha256()
        with temporary_csv.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        csv_digest = digest.hexdigest()
        metadata = {
            **result.provenance,
            "source_id": result.dataset_id,
            "source_url": result.source_url,
            "parameters": result.parameters,
            "institution": result.institution,
            "saved_csv": str(csv_path.resolve()),
            "csv_sha256": csv_digest,
            "csv_size_bytes": temporary_csv.stat().st_size,
            "registration_date_utc": result.provenance.get("acquisition_date_utc"),
        }
        temporary_json.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8",
        )
        try:
            _publish_no_replace(temporary_csv, csv_path)
            csv_published = True
            _publish_no_replace(temporary_json, metadata_path)
        except FileExistsError as exc:
            if csv_published:
                csv_path.unlink(missing_ok=True)
                csv_published = False
            raise AcquisitionError(
                f"Já existe arquivo de saída para {result.dataset_id}: {folder}"
            ) from exc
        except OSError as exc:
            if csv_published:
                csv_path.unlink(missing_ok=True)
                csv_published = False
            raise AcquisitionError(
                "Não foi possível publicar o CSV e seu comprovante de proveniência."
            ) from exc
    finally:
        temporary_csv.unlink(missing_ok=True)
        temporary_json.unlink(missing_ok=True)

    return {
        "csv": str(csv_path.resolve()),
        "provenance": str(metadata_path.resolve()),
        "csv_sha256": csv_digest,
        "rows": int(len(result.frame)),
    }


def acquire_dataset(
    provider: str,
    folder: str | Path,
    *,
    http_get: Callable | None = None,
    **parameters,
) -> dict:
    """Adquire uma fonte e publica CSV + proveniência sem depender de CLI ou assistente."""
    destination = Path(folder).expanduser()
    destination.mkdir(parents=True, exist_ok=True)
    store = DataStore(destination / ".indicia-cache")
    injection = {"http_get": http_get} if http_get is not None else {}

    if provider == "ibge":
        result = SidraConnector(store, **injection).fetch(
            table=parameters["table"], variable=parameters["variable"],
            period=parameters["period"], value_column=parameters.get("value_column", "valor"),
            level=parameters.get("level", "n6"), territory=parameters.get("territory", "all"),
            unit=parameters.get("unit", ""),
        )
    elif provider == "bcb":
        result = BcbSgsConnector(store, **injection).fetch(
            code=parameters["code"], start=parameters["start"], end=parameters["end"],
            name=parameters.get("name", "Série SGS"), unit=parameters.get("unit", ""),
        )
    elif provider == "ipea":
        result = IpeadataConnector(store, **injection).fetch(
            series_code=parameters["series_code"], name=parameters.get("name"),
        )
    elif provider == "datasus":
        dataset = parameters["dataset"]
        state, year = validate_request(dataset, parameters["uf"], parameters["ano"])
        dataset_id = f"datasus_{dataset}_{state}_{year}"
        if (destination / f"{dataset_id}.csv").exists() or (
            destination / f"{dataset_id}.origem.json"
        ).exists():
            raise AcquisitionError(f"Já existe arquivo de saída para {dataset_id}: {destination}")
        connector = PySUSSimConnector if dataset == "sim" else PySUSSinascConnector
        result = connector(store).fetch(uf=state, ano=year)
    else:
        raise DataValidationError(f"Fonte de aquisição desconhecida: {provider!r}.")
    return save_connector_result(result, destination)
