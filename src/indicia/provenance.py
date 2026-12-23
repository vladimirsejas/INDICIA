"""Content fingerprints and execution manifests."""
import hashlib
import json
import platform
from datetime import datetime, timezone
from typing import Any, Mapping
from . import __version__

def canonical_json(value: Any) -> str:
    """Serialize strict JSON deterministically; reject unsupported and non-finite values."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

def content_fingerprint(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()

def create_manifest(
    *,
    scenario_metadata: list[Mapping[str, Any]],
    configuration: Mapping[str, Any] | None = None,
    input_fingerprints: Mapping[str, str] | None = None,
) -> dict:
    payload = {
        "indicia_version": __version__,
        "python_version": platform.python_version(),
        "scenario_metadata": list(scenario_metadata),
        "configuration": dict(configuration or {}),
        "input_fingerprints": dict(input_fingerprints or {}),
    }
    return {
        **payload,
        "content_fingerprint": content_fingerprint(payload),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "note": "Fingerprint covers recorded JSON metadata; callers must supply hashes for input files.",
    }
