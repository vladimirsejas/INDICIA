"""Casos de uso de aquisição e publicação de tabelas com proveniência."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Callable

from .acquisition import AcquisitionError
from .connectors import BcbSgsConnector, IpeadataConnector, SidraConnector
from .connectors.datasus import PySUSSimConnector, PySUSSinascConnector, validate_request
from .data import DataValidationError
from .sources import DataStore


def save_connector_result(result, folder: str | Path) -> dict:
    """Grava o CSV e o comprovante .origem.json e devolve o recibo comum às interfaces."""
    folder = Path(folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", result.dataset_id).strip("._")
    csv_path = folder / f"{safe_id}.csv"
    metadata_path = folder / f"{safe_id}.origem.json"
    if csv_path.exists() or metadata_path.exists():
        raise AcquisitionError(f"Já existe arquivo de saída para {result.dataset_id}: {folder}")
    temporary_csv = folder / f".{safe_id}.csv.part"
    temporary_json = folder / f".{safe_id}.origem.json.part"
    try:
        result.frame.to_csv(temporary_csv, index=False, encoding="utf-8")
        csv_digest = hashlib.sha256(temporary_csv.read_bytes()).hexdigest()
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
        temporary_csv.replace(csv_path)
        temporary_json.replace(metadata_path)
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
