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
from .connectors.aps import ApsConnector
from .connectors.cempre import CempreConnector
from .connectors.cnes import CnesHabilitacaoConnector
from .connectors.inep import IdebConnector
from .connectors.siconfi import SiconfiConnector
from .connectors.tabnet import TabnetConnector
from .connectors.territorio import TerritorioConnector
from .connectors.datasus import PySUSSimConnector, PySUSSinascConnector, validate_request
from .connectors.base import standard_provenance
from .history import record
from .data import DataValidationError, merge_explicit, transformations_to_dict
from .sources import DataStore, com_ritmo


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


def _proveniencia(result) -> dict:
    return standard_provenance(
        method="conector" if result.institution else "local",
        **{**result.provenance, "dataset_id": result.dataset_id, "institution": result.institution,
           "source_url": result.source_url, "parameters": result.parameters})


def save_connector_result(result, folder: str | Path, *,
                          kind: str = "download", inputs: list = ()) -> dict:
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

    record(kind, inputs=list(inputs), outputs=[csv_path],
           parameters=_proveniencia(result))
    return {
        "csv": str(csv_path.resolve()),
        "provenance": str(metadata_path.resolve()),
        "csv_sha256": csv_digest,
        "rows": int(len(result.frame)),
    }


def build_city_population_gdp_2022(population_csv: str | Path, gdp_csv: str | Path, folder: str | Path) -> dict:
    """Combina população e PIB municipais de 2022, preservando todos os municípios."""
    import pandas as pd
    from types import SimpleNamespace

    destination = Path(folder).expanduser()
    destination.mkdir(parents=True, exist_ok=True)
    output_csv = destination / "ibge_sidra_population_gdp_2022.csv"
    output_json = destination / "ibge_sidra_population_gdp_2022.origem.json"
    if output_csv.exists() and output_json.exists():
        metadata = json.loads(output_json.read_text(encoding="utf-8"))
        return {
            "csv": str(output_csv.resolve()), "provenance": str(output_json.resolve()),
            "rows": len(pd.read_csv(output_csv)),
            "unmatched_municipalities": metadata.get("unmatched_municipalities", {}),
            "already_exists": True,
        }

    population_path, gdp_path = Path(population_csv), Path(gdp_csv)
    population_meta_path = population_path.with_name(f"{population_path.stem}.origem.json")
    gdp_meta_path = gdp_path.with_name(f"{gdp_path.stem}.origem.json")
    for required in (population_path, gdp_path, population_meta_path, gdp_meta_path):
        if not required.is_file():
            raise DataValidationError(f"Arquivo necessário para combinar as fontes não encontrado: {required}")

    population = pd.read_csv(population_path, dtype={"municipality_code": "string"})
    gdp = pd.read_csv(gdp_path, dtype={"municipality_code": "string"})
    required_population = {"municipality_code", "municipality_name", "populacao"}
    required_gdp = {"municipality_code", "municipality_name", "pib"}
    if not required_population.issubset(population.columns):
        raise DataValidationError(f"Colunas ausentes na população: {sorted(required_population - set(population.columns))}")
    if not required_gdp.issubset(gdp.columns):
        raise DataValidationError(f"Colunas ausentes no PIB: {sorted(required_gdp - set(gdp.columns))}")

    population = population[["municipality_code", "municipality_name", "populacao"]].copy()
    gdp = gdp[["municipality_code", "municipality_name", "pib"]].copy()
    for frame in (population, gdp):
        frame["municipality_code"] = frame["municipality_code"].astype("string").str.strip()
        if frame["municipality_code"].isna().any() or frame["municipality_code"].eq("").any():
            raise DataValidationError("Há código municipal vazio; a combinação foi cancelada.")
    population["populacao"] = pd.to_numeric(population["populacao"], errors="coerce")
    gdp["pib"] = pd.to_numeric(gdp["pib"], errors="coerce")

    merged, transformation = merge_explicit(
        population, gdp, on=["municipality_code"], how="outer",
        validate="one_to_one", require_all_matches=False,
    )
    merged["municipality_name"] = merged["municipality_name_left"].combine_first(
        merged["municipality_name_right"]
    )
    # SIDRA 5938 / variável 37 informa PIB em mil reais.
    merged["pib_por_pessoa_reais"] = (
        merged["pib"] * 1000 / merged["populacao"].where(merged["populacao"] > 0)
    )
    merged = merged[
        ["municipality_code", "municipality_name", "populacao", "pib", "pib_por_pessoa_reais"]
    ].sort_values("municipality_code", kind="stable").reset_index(drop=True)

    counts = transformation.details["distinct_key_match_counts"]
    unmatched = {
        "sem_pib": int(counts.get("left_only", 0)),
        "sem_populacao": int(counts.get("right_only", 0)),
    }
    unmatched["total_sem_par"] = unmatched["sem_pib"] + unmatched["sem_populacao"]
    source_metadata = [
        json.loads(population_meta_path.read_text(encoding="utf-8")),
        json.loads(gdp_meta_path.read_text(encoding="utf-8")),
    ]
    sources = [{
        "dataset_id": item.get("dataset_id") or item.get("source_id"),
        "institution": item.get("institution"), "source_url": item.get("source_url"),
        "table": item.get("table"), "variable": item.get("variable"),
        "parameters": item.get("parameters"), "file_sha256": item.get("file_sha256"),
        "csv_sha256": item.get("csv_sha256"),
    } for item in source_metadata]
    result = SimpleNamespace(
        dataset_id="ibge_sidra_population_gdp_2022", institution="IBGE",
        source_url="IBGE SIDRA — tabelas 4709 e 5938",
        parameters={"period": "2022", "join_key": "municipality_code", "join": "outer one_to_one"},
        frame=merged,
        provenance={
            "dataset_id": "ibge_sidra_population_gdp_2022",
            "name": "População, PIB municipal e PIB por pessoa — 2022",
            "reference_year": 2022, "sources": sources,
            "unmatched_municipalities": unmatched,
            "merge_transformation": transformations_to_dict([transformation])[0],
            "units": {"populacao": "pessoas", "pib": "mil reais correntes",
                      "pib_por_pessoa_reais": "reais por pessoa"},
            "pib_por_pessoa_formula": "pib * 1000 / populacao",
            "note": "PIB por pessoa é uma razão descritiva do PIB municipal pelo total de residentes; não representa renda individual.",
        },
    )
    receipt = save_connector_result(result, destination, kind="juncao",
                                    inputs=[population_path, gdp_path])
    receipt["unmatched_municipalities"] = unmatched
    receipt["already_exists"] = False
    return receipt


def acquire_dataset(
    provider: str,
    folder: str | Path,
    *,
    http_get: Callable | None = None,
    avisar: Callable[[str], None] | None = None,
    **parameters,
) -> dict:
    """Adquire uma fonte e publica CSV + proveniência sem depender de CLI ou assistente."""
    destination = Path(folder).expanduser()
    destination.mkdir(parents=True, exist_ok=True)
    store = DataStore(destination / ".indicia-cache")
    injection = {"http_get": http_get} if http_get is not None else {}
    # fontes por município fazem muitos pedidos pequenos: um de cada vez, espaçados
    if http_get is None and provider in {"tabnet", "habilitacoes", "aps", "siconfi", "territorio",
                                         "emprego", "ideb"}:
        injection = {"http_get": com_ritmo(0.5)}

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
    elif provider == "tabnet":
        result = TabnetConnector(store, **injection, avisar=avisar).fetch(**parameters)
    elif provider == "habilitacoes":
        result = CnesHabilitacaoConnector(store, **injection, avisar=avisar).fetch(**parameters)
    elif provider == "emprego":
        result = CempreConnector(store, **injection).fetch(**parameters)
    elif provider == "ideb":
        result = IdebConnector(store, **injection).fetch(**parameters)
    elif provider == "bolsa-familia":
        result = IpeadataConnector(store, **injection).fetch_municipal(**parameters)
    elif provider == "siconfi":
        result = SiconfiConnector(store, **injection, avisar=avisar).fetch(**parameters)
    elif provider == "territorio":
        result = TerritorioConnector(store, **injection).fetch(**parameters)
    elif provider == "aps":
        result = ApsConnector(store, **injection, avisar=avisar).fetch(**parameters)
    else:
        raise DataValidationError(f"Fonte de aquisição desconhecida: {provider!r}.")
    return save_connector_result(result, destination)
