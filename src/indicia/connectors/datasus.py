"""Conector opcional para microdados vitais do DATASUS via PySUS."""
from __future__ import annotations

from datetime import datetime
from importlib import import_module, metadata
from pathlib import PurePosixPath
from typing import Any, Callable
import io
from contextlib import redirect_stderr, redirect_stdout

import pandas as pd

from ..data import DataValidationError
from ..sources import DataStore
from .base import Capabilities, ConnectorResult

UF_CODES = frozenset("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split())
PYSUS_DUCKLAKE_URL = "https://github.com/AlertaDengue/PySUS/blob/main/docs/source/guides/ducklake.rst"
DATASUS_ORIGIN_URLS = {
    "sim": "https://ftp.datasus.gov.br/dissemin/publicos/SIM/",
    "sinasc": "https://ftp.datasus.gov.br/dissemin/publicos/SINASC/",
}
DATASETS = {
    "sim": {
        "id": "datasus_sim", "name": "Óbitos do Sistema de Informações sobre Mortalidade (SIM)",
        "prefix": "DO", "minimum_year": 1979,
        "institution": "Ministério da Saúde — DATASUS (SIM)",
    },
    "sinasc": {
        "id": "datasus_sinasc", "name": "Nascidos vivos do Sistema de Informações sobre Nascidos Vivos (SINASC)",
        "prefix": "DN", "minimum_year": 1994,
        "institution": "Ministério da Saúde — DATASUS (SINASC)",
    },
}


def validate_request(dataset: str, uf: str, ano: int) -> tuple[str, int]:
    if dataset not in DATASETS:
        raise DataValidationError(f"Sistema DATASUS não suportado: {dataset}.")
    state = str(uf).strip().upper()
    if state not in UF_CODES:
        raise DataValidationError("Informe uma UF brasileira válida, com duas letras.")
    current_year = datetime.now().year
    minimum = DATASETS[dataset]["minimum_year"]
    if isinstance(ano, bool) or not isinstance(ano, int) or not minimum <= ano <= current_year:
        raise DataValidationError(f"Informe um ano válido para {dataset.upper()} (de {minimum} até {current_year}).")
    return state, ano


class PySUSDatasusConnector:
    """Fetch SIM/SINASC microdata, rejecting any non-exact UF/year file."""
    capabilities = Capabilities("datasus", ("uf", "ano"), (), "as colunas do PySUS, sem alteração", ("pysus",))

    def __init__(self, store: DataStore, dataset: str, *, pysus_module: Any | None = None,
                 module_loader: Callable[[str], Any] = import_module):
        if dataset not in DATASETS:
            raise ValueError(f"Dataset DATASUS não suportado: {dataset}")
        self.store = store
        self.dataset = dataset
        self._pysus_module = pysus_module
        self._module_loader = module_loader
        self.config = DATASETS[dataset]

    def _load_pysus(self):
        if self._pysus_module is not None:
            return self._pysus_module
        try:
            self._pysus_module = self._module_loader("pysus")
        except ImportError as exc:
            raise DataValidationError(
                "Este conector requer o PySUS opcional. Instale com: "
                'python -m pip install "indicia[datasus]" '
                "(PySUS 2.12.4 requer Python 3.11 ou superior)."
            ) from exc
        return self._pysus_module

    @staticmethod
    def _paths(file_bag: Any) -> list[str]:
        paths = getattr(file_bag, "paths", None)
        if paths is not None:
            return [str(path).replace("\\", "/") for path in paths]
        result = []
        for item in file_bag:
            result.append(str(getattr(item, "path", item)).replace("\\", "/"))
        return result

    def _fetch_frame(self, state: str, year: int) -> tuple[pd.DataFrame, str]:
        pysus = self._load_pysus()
        fetcher = getattr(pysus.ftp, self.dataset)
        expected_stem = f"{self.config['prefix']}{state}{year}"
        try:
            # In PySUS 2.12.4 as_dataframe=False returns a FileBag whose
            # .paths expose the downloaded Parquet paths before data loading.
            file_bag = fetcher(state, year, as_dataframe=False, download=False)
            paths = self._paths(file_bag)
            if len(paths) != 1:
                received = ", ".join(PurePosixPath(path).name for path in paths) or "nenhum arquivo"
                raise DataValidationError(
                    f"O PySUS retornou {received}; era esperado somente "
                    f"{expected_stem}.parquet para {state}/{year}. "
                    "Nenhum CSV ou arquivo de proveniência foi gravado."
                )
            actual_name = PurePosixPath(paths[0]).name
            if (PurePosixPath(actual_name).stem != expected_stem
                    or PurePosixPath(actual_name).suffix.lower() != ".parquet"):
                raise DataValidationError(
                    f"Arquivo recusado: o PySUS retornou {actual_name}, mas a consulta "
                    f"solicitou {expected_stem}.parquet ({state}/{year}). "
                    "Nenhum CSV ou arquivo de proveniência foi gravado."
                )
            # Exact tested call shape: pysus.ftp.sim('AC', 2022, as_dataframe=True).
            frame = fetcher(state, year, as_dataframe=True)
        except DataValidationError:
            raise
        except Exception as exc:
            raise DataValidationError(
                f"PySUS não conseguiu obter {self.dataset.upper()} para {state}/{year}: {exc}"
            ) from exc
        if not isinstance(frame, pd.DataFrame):
            raise DataValidationError(f"O PySUS não retornou um DataFrame para {self.dataset.upper()}.")
        if frame.empty:
            raise DataValidationError(f"A fonte não retornou registros de {self.dataset.upper()} para {state}/{year}.")
        try:
            pysus_version = metadata.version("pysus")
        except metadata.PackageNotFoundError:
            pysus_version = "não disponível (PySUS simulado no teste)"
        return frame, pysus_version

    def fetch(self, *, uf: str, ano: int) -> ConnectorResult:
        state, year = validate_request(self.dataset, uf, ano)
        dataset_id = f"{self.config['id']}_{state}_{year}"
        origin_url = DATASUS_ORIGIN_URLS[self.dataset]
        parameters = {
            "uf": state, "ano": year, "dataset": self.dataset.upper(),
            "data_origin": "DATASUS FTP (origem lógica)",
            "delivery": "PySUS DuckLake / S3 mirror",
        }
        version_holder: dict[str, str] = {}

        def fetch_parquet() -> bytes:
            # O PySUS imprime uma linha a cada 1% baixado, o que esconde as perguntas.
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                frame, pysus_version = self._fetch_frame(state, year)
            version_holder["value"] = pysus_version
            buffer = io.BytesIO()
            frame.to_parquet(buffer, index=False)
            return buffer.getvalue()

        cached = self.store.get(
            dataset_id, url=PYSUS_DUCKLAKE_URL, params=parameters,
            fetcher=fetch_parquet, suffix=".parquet",
        )
        frame = pd.read_parquet(cached.path)
        if "value" in version_holder:
            pysus_version = version_holder["value"]
        else:
            try:
                pysus_version = metadata.version("pysus")
            except metadata.PackageNotFoundError:
                pysus_version = "não instalado (resultado servido do cache)"
        provenance = {
            "dataset_id": dataset_id, "institution": self.config["institution"],
            "name": f"{self.config['name']} — {state}, {year}",
            "source_url": PYSUS_DUCKLAKE_URL,
            "source_description": "PySUS DuckLake, catálogo em nuvem com espelho S3 dos dados de origem DATASUS FTP.",
            "origin_url": origin_url, "parameters": parameters,
            "file_sha256": cached.sha256, "file_size_bytes": cached.size_bytes,
            "acquisition_date_utc": cached.acquired_at_utc,
            "served_from_cache": cached.from_cache,
            "live_status": "consulta não conferida individualmente", "pysus_version": pysus_version,
            "raw_microdata": True, "columns_transformed_by_indicia": False,
            "accepted_pysus_file": f"{expected_file_name(self.dataset, state, year)}.parquet",
        }
        return ConnectorResult(dataset_id, self.config["institution"], PYSUS_DUCKLAKE_URL,
                               parameters, frame, provenance)


def expected_file_name(dataset: str, state: str, year: int) -> str:
    return f"{DATASETS[dataset]['prefix']}{state}{year}"


class PySUSSimConnector(PySUSDatasusConnector):
    def __init__(self, store: DataStore, **kwargs):
        super().__init__(store, "sim", **kwargs)


class PySUSSinascConnector(PySUSDatasusConnector):
    def __init__(self, store: DataStore, **kwargs):
        super().__init__(store, "sinasc", **kwargs)
