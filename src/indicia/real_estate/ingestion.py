"""Experimental: individual-listing ingestion has not yet been run with real public data.

Leitura de arquivos de anúncios já existentes, com hash, sem copiar."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ..sources import read_local_source
from .schema import validate_listings


def ingest_listings(path: str | Path, *, source_id: str, description: str,
                    operation: str = "sale") -> tuple[pd.DataFrame, dict[str, Any]]:
    raw, meta = read_local_source(path, source_id=source_id, description=description)
    frame, audit = validate_listings(raw, operation=operation)
    meta["validation_audit"] = audit
    return frame, meta
