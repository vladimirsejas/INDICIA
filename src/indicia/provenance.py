"""Content fingerprints and execution manifests."""
import hashlib
import json
import math
import platform
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from typing import Any, Mapping
from . import __version__

def _validate_json_value(value: Any, path: str = "$") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"Non-finite number at {path}")
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _validate_json_value(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"JSON object key at {path} must be a string")
            _validate_json_value(item, f"{path}.{key}")
        return
    raise TypeError(f"Unsupported JSON value at {path}: {type(value).__name__}")

def canonical_json(value: Any) -> str:
    """Serialize strict JSON deterministically and reject unsupported values."""
    _validate_json_value(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

def content_fingerprint(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()

def _library_versions() -> dict:
    """Versões instaladas das bibliotecas que fazem as contas."""
    found = {}
    for name in ("numpy", "pandas", "scipy", "statsmodels"):
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            continue
    return found

def create_manifest(
    *,
    scenario_metadata: list[Mapping[str, Any]],
    configuration: Mapping[str, Any] | None = None,
    input_fingerprints: Mapping[str, str] | None = None,
) -> dict:
    payload = {
        "indicia_version": __version__,
        "scenario_metadata": list(scenario_metadata),
        "configuration": dict(configuration or {}),
        "input_fingerprints": dict(input_fingerprints or {}),
    }
    return {
        **payload,
        "content_fingerprint": content_fingerprint(payload),
        "environment": {"python_version": platform.python_version(),
                        "libraries": _library_versions(),
                        "note": "Ambiente registrado fora da impressão digital, para que ela não mude entre versões do Python."},
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "note": "Fingerprint covers recorded JSON metadata (not the Python environment); callers must supply hashes for input files.",
    }
