"""Conector para séries numéricas da API OData oficial do Ipeadata."""
from __future__ import annotations
import hashlib
import json
import re
from typing import Callable
from urllib.parse import quote, urljoin, urlsplit
import pandas as pd
from ..data import DataValidationError
from ..sources import DataStore, _http_get
from .base import Capabilities, ConnectorResult

class IpeadataConnector:
    capabilities = Capabilities("ipea", ("series_code",), ("name",), "date, value e território quando houver")
    institution = "Instituto de Pesquisa Econômica Aplicada (IPEA)"
    documentation_url = "https://www.ipeadata.gov.br/api/"
    api_root = "http://www.ipeadata.gov.br/api/odata4"

    def __init__(self, store: DataStore, http_get: Callable[[str, int], bytes] = _http_get):
        self.store, self.http_get = store, http_get

    @staticmethod
    def _odata_value(payload, *, entity=False):
        if isinstance(payload, dict) and isinstance(payload.get("value"), list): return payload["value"]
        if isinstance(payload, list): return payload
        if entity and isinstance(payload, dict) and "SERCODIGO" in payload: return [payload]
        raise DataValidationError("Resposta Ipeadata não contém a entidade ou coleção OData esperada.")

    def _conferir_metadados(self, data: bytes) -> None:
        rows = self._odata_value(json.loads(data.decode("utf-8")), entity=True)
        if not rows or not isinstance(rows[0], dict):
            raise ValueError("série não encontrada")

    def _conferir_valores(self, data: bytes) -> None:
        rows = self._odata_value(json.loads(data.decode("utf-8")))
        if not rows or not all(isinstance(r, dict) and "VALDATA" in r and "VALVALOR" in r for r in rows):
            raise ValueError("série sem observações")

    @staticmethod
    def _date(value):
        if isinstance(value, str) and value.startswith("/Date(") and value.endswith(")/"):
            return pd.to_datetime(int(value[6:-2]), unit="ms", utc=True).tz_localize(None)
        return pd.to_datetime(value, errors="raise")

    def _download_all_values(self, first_url: str) -> bytes:
        url, records, visited = first_url, [], set()
        for _ in range(1000):
            if url in visited: raise DataValidationError("A API Ipeadata repetiu um link de paginação.")
            visited.add(url)
            parsed, root = urlsplit(url), urlsplit(self.api_root)
            if parsed.scheme != root.scheme or parsed.netloc != root.netloc or not parsed.path.startswith(root.path):
                raise DataValidationError("A API Ipeadata retornou um link de paginação fora do endpoint oficial.")
            try: payload = json.loads(self.http_get(url, 90).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise DataValidationError("A resposta de valores Ipeadata não é JSON válido.") from exc
            records.extend(self._odata_value(payload))
            next_link = payload.get("@odata.nextLink") if isinstance(payload, dict) else None
            url = urljoin(url, next_link) if next_link else ""
            if not url: return json.dumps({"value": records}, ensure_ascii=False).encode("utf-8")
        raise DataValidationError("A série Ipeadata excedeu 1.000 páginas.")

    def fetch(self, *, series_code: str, name: str | None = None) -> ConnectorResult:
        if not isinstance(series_code, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,50}", series_code):
            raise DataValidationError("O código da série Ipeadata deve conter de 1 a 50 caracteres seguros.")
        code = quote(series_code, safe="._-")
        metadata_url = f"{self.api_root}/Metadados('{code}')"
        values_url = f"{metadata_url}/Valores?$format=json"
        params = {"series_code": series_code}
        metadata_file = self.store.get(f"ipeadata_metadata_{series_code}", url=metadata_url, params=params,
                                       fetcher=lambda: self.http_get(metadata_url, 90),
                                       validar=self._conferir_metadados)
        values_file = self.store.get(f"ipeadata_values_{series_code}", url=values_url, params=params,
                                     fetcher=lambda: self._download_all_values(values_url),
                                     validar=self._conferir_valores)
        try:
            metadata_payload = json.loads(metadata_file.path.read_text(encoding="utf-8"))
            values_payload = json.loads(values_file.path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DataValidationError("A resposta Ipeadata não é JSON válido.") from exc
        metadata_rows = self._odata_value(metadata_payload, entity=True)
        rows = self._odata_value(values_payload)
        if not metadata_rows or not isinstance(metadata_rows[0], dict):
            raise DataValidationError(f"Série Ipeadata não encontrada: {series_code}.")
        if not rows: raise DataValidationError(f"A série Ipeadata {series_code} não possui observações.")
        series_meta, normalized = metadata_rows[0], []
        for item in rows:
            if not isinstance(item, dict) or "VALDATA" not in item or "VALVALOR" not in item:
                raise DataValidationError("Observação Ipeadata sem VALDATA ou VALVALOR.")
            try:
                record = {"date": self._date(item["VALDATA"]),
                          "value": pd.to_numeric(item["VALVALOR"], errors="raise")}
            except (TypeError, ValueError) as exc:
                raise DataValidationError(f"Observação Ipeadata inválida: {item!r}") from exc
            if "NIVNOME" in item: record["territory_level"] = item["NIVNOME"]
            if "TERCODIGO" in item: record["territory_code"] = item["TERCODIGO"]
            normalized.append(record)
        frame = pd.DataFrame(normalized).sort_values("date").reset_index(drop=True)
        keys = ["date"] + (["territory_level", "territory_code"]
                           if {"territory_level", "territory_code"}.issubset(frame.columns) else [])
        if frame.duplicated(keys).any(): raise DataValidationError("A série Ipeadata contém observações duplicadas.")
        provenance = {
            "dataset_id": f"ipeadata_{series_code}", "institution": self.institution,
            "name": name or str(series_meta.get("SERNOME") or series_code),
            "series_code": series_code, "source_url": values_url,
            "documentation_url": self.documentation_url, "unit": series_meta.get("UNINOME"),
            "database": series_meta.get("BASNOME"), "source_name": series_meta.get("FNTNOME"),
            "periodicity": series_meta.get("PERNOME"), "series_updated_at": series_meta.get("SERATUALIZACAO"),
            "parameters": params, "file_sha256": values_file.sha256,
            "metadata_sha256": metadata_file.sha256, "file_size_bytes": values_file.size_bytes,
            "acquisition_date_utc": values_file.acquired_at_utc,
            "served_from_cache": values_file.from_cache and metadata_file.from_cache,
            "live_status": "consulta não conferida individualmente",
        }
        return ConnectorResult(provenance["dataset_id"], self.institution, values_url, params, frame, provenance)

    def fetch_municipal(self, *, anos: list[int], municipios: list[str] | None = None,
                        series: tuple[str, ...] = ("FAM_PBF", "VAL_PBF")) -> ConnectorResult:
        """Séries com nível "Municípios"; a fonte não filtra, então o recorte é feito aqui."""
        nomes = {"FAM_PBF": "beneficios_dezembro", "VAL_PBF": "valor_dezembro_mil_reais"}
        anos_texto, cidades = set(anos), {str(c) for c in municipios or []}
        tabela, origens = None, []
        for serie in series:
            resultado = self.fetch(series_code=serie)
            frame = resultado.frame
            if "territory_level" not in frame.columns:
                raise DataValidationError(f"A série {serie} não tem dados por município.")
            frame = frame[frame.territory_level == "Municípios"]
            frame = frame.assign(municipality_code=frame.territory_code.astype(str),
                                 reference_year=frame.date.astype(str).str[:4].astype(int))
            frame = frame[frame.reference_year.isin(anos_texto)]
            if cidades:
                frame = frame[frame.municipality_code.str[:6].isin({c[:6] for c in cidades})]
            parte = frame[["municipality_code", "reference_year", "value"]].rename(
                columns={"value": nomes.get(serie, serie)})
            tabela = parte if tabela is None else tabela.merge(
                parte, on=["municipality_code", "reference_year"], how="outer",
                validate="one_to_one")
            origens.append(resultado.provenance)
        if tabela is None or tabela.empty:
            raise DataValidationError("A fonte não tem esses anos ou municípios.")
        tabela = tabela.sort_values(["municipality_code", "reference_year"]).reset_index(drop=True)
        parametros = {"series": list(series), "anos": sorted(anos_texto),
                      "municipios": sorted(cidades)}
        dataset_id = "ipeadata_bolsa_familia_" + hashlib.sha256(
            repr(parametros).encode()).hexdigest()[:8]
        provenance = {
            "dataset_id": dataset_id, "institution": self.institution,
            "source_url": self.api_root, "parameters": parametros,
            "file_sha256": hashlib.sha256("\n".join(
                o["file_sha256"] for o in origens).encode()).hexdigest(),
            "file_size_bytes": sum(o["file_size_bytes"] for o in origens),
            "acquisition_date_utc": max(o["acquisition_date_utc"] for o in origens),
            "served_from_cache": all(o["served_from_cache"] for o in origens),
            "series_origem": origens,
            "cuidado": "Valores de dezembro de cada ano. Entre 2021 e 2023 o programa se "
                       "chamou Auxílio Brasil.",
        }
        return ConnectorResult(dataset_id, self.institution, self.api_root, parametros,
                               tabela, provenance)
