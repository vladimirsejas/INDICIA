from typing import Callable
from ..sources import DataStore, SidraQuery, fetch_sidra, _http_get
from .base import Capabilities, ConnectorResult

class SidraConnector:
    institution = "IBGE"
    capabilities = Capabilities("ibge", ("table", "variable", "period"),
                                ("value_column", "level", "territory", "unit"),
                                "municipality_code, municipality_name, valor, reference_year")
    documentation_url = "https://servicodados.ibge.gov.br/api/docs/"

    def __init__(self, store: DataStore, http_get: Callable[[str, int], bytes] = _http_get):
        self.store = store
        self.http_get = http_get

    def fetch(self, *, table: str, variable: str, period: str, value_column: str,
              level: str = "n6", territory: str = "all", classifications: tuple = (),
              unit: str = "") -> ConnectorResult:
        query = SidraQuery(table, variable, period, level, territory, classifications)
        frame, metadata = fetch_sidra(
            query, self.store, value_column=value_column, unit=unit, http_get=self.http_get
        )
        return ConnectorResult(metadata["dataset_id"], self.institution, query.url,
                               query.params(), frame, metadata)
