"""Conector opcional para microdados do SIM via PySUS."""
from __future__ import annotations

from datetime import datetime
from importlib import import_module
from io import BytesIO
from typing import Any, Callable

import pandas as pd

from ..data import DataValidationError
from ..sources import DataStore
from .base import ConnectorResult

UF_CODES = set("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split())
SIM_FTP_URL = "https://ftp.datasus.gov.br/dissemin/publicos/SIM/"


class PySUSSimConnector:
    """Baixa registros do SIM por UF/ano sem alterar as colunas retornadas."""

    institution = "Ministério da Saúde — DATASUS (SIM)"
    documentation_url = "https://pysus.readthedocs.io/en/latest/databases/data-sources.html"

    def __init__(self, store: DataStore, *, pysus_module: Any | None = None,
                 module_loader: Callable[[str], Any] = import_module):
        self.store = store
        self._pysus_module = pysus_module
        self._module_loader = module_loader

    def _load_pysus(self):
        if self._pysus_module is not None:
            return self._pysus_module
        try:
            self._pysus_module = self._module_loader("pysus")
        except ImportError as exc:
            raise DataValidationError(
                'O conector SIM requer o PySUS opcional. Instale com: '
                'python -m pip install "indicia[datasus]" '
                '(PySUS 2.12.4 requer Python 3.11 ou superior).'
            ) from exc
        return self._pysus_module

    def fetch(self, *, uf: str, ano: int) -> ConnectorResult:
        state = str(uf).strip().upper()
        if state not in UF_CODES:
            raise DataValidationError("Informe uma UF brasileira válida, com duas letras.")
        if isinstance(ano, bool) or not isinstance(ano, int) or not 1979 <= ano <= datetime.now().year:
            raise DataValidationError("Informe um ano válido do SIM (a partir de 1979, sem ano futuro).")

        dataset_id = f"datasus_sim_{state}_{ano}"
        parameters = {"uf": state, "ano": ano, "dataset": "SIM", "origin": "DATASUS FTP"}
        url = SIM_FTP_URL

        def fetch_parquet() -> bytes:
            pysus = self._load_pysus()
            try:
                frame = pysus.ftp.sim(state=state, year=ano, source="origin",
                                      as_dataframe=True, show_progress=False)
            except Exception as exc:
                raise DataValidationError(
                    f"PySUS não conseguiu obter o SIM para {state}/{ano}: {exc}"
                ) from exc
            if not isinstance(frame, pd.DataFrame):
                raise DataValidationError("O PySUS não retornou um DataFrame para o SIM.")
            if frame.empty:
                raise DataValidationError(f"A fonte não retornou registros do SIM para {state}/{ano}.")
            # O cache serializa o DataFrame sem renomear, decodificar, recodificar,
            # filtrar ou transformar as colunas retornadas pelo PySUS.
            buffer = BytesIO()
            frame.to_parquet(buffer, index=False)
            return buffer.getvalue()

        cached = self.store.get(dataset_id, url=url, params=parameters,
                                fetcher=fetch_parquet, suffix=".parquet")
        frame = pd.read_parquet(cached.path)
        pysus_version = getattr(self._load_pysus(), "__version__", "desconhecida")
        provenance = {
            "dataset_id": dataset_id,
            "institution": self.institution,
            "name": f"Óbitos do SIM — {state}, {ano}",
            "source_url": url,
            "parameters": parameters,
            "file_sha256": cached.sha256,
            "file_size_bytes": cached.size_bytes,
            "acquisition_date_utc": cached.acquired_at_utc,
            "served_from_cache": cached.from_cache,
            "live_status": "não testado ao vivo",
            "pysus_version": str(pysus_version),
            "raw_microdata": True,
            "columns_transformed_by_indicia": False,
        }
        return ConnectorResult(dataset_id, self.institution, url, parameters, frame, provenance)
