from dataclasses import dataclass
from typing import Any, Protocol
import pandas as pd

PROVENANCE_SCHEMA = 1
PROVENANCE_FIELDS = ('schema_version', 'method', 'dataset_id', 'institution', 'source_url',
                     'parameters', 'acquisition_date_utc', 'file_sha256', 'file_size_bytes',
                     'served_from_cache')


def standard_provenance(*, method: str, **values: Any) -> dict[str, Any]:
    """Mesmo formato para conectores e download genérico; o que não se sabe fica None."""
    record = {name: values.get(name) for name in PROVENANCE_FIELDS}
    record.update(schema_version=PROVENANCE_SCHEMA, method=method)
    return record


@dataclass(frozen=True)
class Capabilities:
    """O que um conector sabe fazer."""
    provider: str
    parameters: tuple[str, ...]
    optional_parameters: tuple[str, ...] = ()
    columns: str = ''
    requires: tuple[str, ...] = ()
    uses_cache: bool = True


@dataclass(frozen=True)
class ConnectorResult:
    dataset_id: str
    institution: str
    source_url: str
    parameters: dict[str, Any]
    frame: pd.DataFrame
    provenance: dict[str, Any]

    def standard(self) -> dict[str, Any]:
        return standard_provenance(method='conector', **{
            **self.provenance, 'dataset_id': self.dataset_id, 'institution': self.institution,
            'source_url': self.source_url, 'parameters': self.parameters})

class Connector(Protocol):
    institution: str
    capabilities: Capabilities
    def fetch(self, **parameters: Any) -> ConnectorResult: ...
