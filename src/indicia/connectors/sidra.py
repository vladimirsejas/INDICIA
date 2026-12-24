from ..sources import DataStore, SidraQuery, fetch_sidra
from .base import ConnectorResult

class SidraConnector:
    institution = 'IBGE'
    documentation_url = 'https://servicodados.ibge.gov.br/api/docs/'
    def __init__(self, store: DataStore): self.store = store
    def fetch(self, *, table: str, variable: str, period: str, value_column: str,
              level: str = 'n6', territory: str = 'all', classifications: tuple = (), unit: str = '') -> ConnectorResult:
        query = SidraQuery(table, variable, period, level, territory, classifications)
        frame, metadata = fetch_sidra(query, self.store, value_column=value_column, unit=unit)
        return ConnectorResult(metadata['dataset_id'], self.institution, query.url, query.params(), frame, metadata)
