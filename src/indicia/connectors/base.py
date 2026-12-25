from dataclasses import dataclass
from typing import Any, Protocol
import pandas as pd

@dataclass(frozen=True)
class ConnectorResult:
    dataset_id: str
    institution: str
    source_url: str
    parameters: dict[str, Any]
    frame: pd.DataFrame
    provenance: dict[str, Any]

class Connector(Protocol):
    institution: str
    def fetch(self, **parameters: Any) -> ConnectorResult: ...
