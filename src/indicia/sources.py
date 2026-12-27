"""Cache local de fontes públicas com hash, manifesto e modo offline.

Princípios: nada é baixado em silêncio; todo arquivo bruto guarda URL, parâmetros, data de
aquisição e SHA-256; com ``offline=True`` só se usa o que já está no cache; um arquivo do
cache alterado depois de registrado é recusado.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
import time
from urllib.request import Request, urlopen
import pandas as pd

from .acquisition import USER_AGENT, fetch_url_bytes

from .data import DataValidationError
from .provenance import canonical_json


class OfflineCacheMiss(DataValidationError):
    """O dado não está no cache e o modo offline impede o download."""


class CacheIntegrityError(DataValidationError):
    """O arquivo do cache não confere com o hash registrado."""


@dataclass(frozen=True)
class CachedFile:
    source_id: str
    path: Path
    sha256: str
    size_bytes: int
    url: str
    params: dict[str, Any]
    acquired_at_utc: str
    from_cache: bool


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _atomic_write(path: Path, data: bytes) -> None:
    """Publica bytes no cache sem expor arquivos parcialmente gravados."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", prefix=f".{path.name}.", suffix=".part", dir=path.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_path, path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)



_MANIFEST_THREAD_LOCKS: dict[str, threading.RLock] = {}
_MANIFEST_THREAD_LOCKS_GUARD = threading.Lock()


@contextmanager
def _manifest_lock(path: Path):
    """Serializa atualizações do manifesto entre threads e processos, em Windows e POSIX."""
    lock_path = path.with_name(path.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    key = str(lock_path.resolve())
    with _MANIFEST_THREAD_LOCKS_GUARD:
        thread_lock = _MANIFEST_THREAD_LOCKS.setdefault(key, threading.RLock())
    with thread_lock:
        with lock_path.open("a+b") as handle:
            if os.name == "nt":
                import msvcrt

                # Avoid reading a byte while another process may hold its region lock.
                # In append mode this safely ensures the lock file has at least one byte.
                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"\0")
                    handle.flush()
                while True:
                    try:
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        time.sleep(0.05)
                try:
                    yield
                finally:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _aprovado(validar: Callable[[bytes], object], data: bytes) -> bool:
    try:
        validar(data)
    except Exception:
        return False
    return True


class DataStore:
    """Pasta de cache: ``raw/<fonte>/<chave>.<ext>`` mais ``manifest.json``."""

    def __init__(self, root: str | Path, *, offline: bool = False):
        self.root = Path(root)
        self.offline = offline
        self._manifest_path = self.root / "manifest.json"

    def _read_manifest(self) -> dict[str, Any]:
        if not self._manifest_path.exists():
            return {}
        return json.loads(self._manifest_path.read_text(encoding="utf-8"))

    def _write_manifest(self, manifest: dict[str, Any]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        payload = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
        _atomic_write(self._manifest_path, payload)

    @staticmethod
    def cache_key(source_id: str, params: dict[str, Any], url: str | None = None) -> str:
        """Identifica a consulta; URL participa da chave para evitar cache de endpoint antigo."""
        identity = {"source_id": source_id, "params": params}
        if url is not None:
            identity["url"] = url
        return _sha256(canonical_json(identity).encode("utf-8"))[:20]

    def get(self, source_id: str, *, url: str, params: dict[str, Any],
            fetcher: Callable[[], bytes], suffix: str = ".json",
            validar: Callable[[bytes], object] | None = None) -> CachedFile:
        """``validar`` recebe os bytes e levanta erro se não forem os dados esperados.

        Resposta reprovada não é guardada: senão uma página de manutenção ficaria no
        cache e a mesma consulta falharia para sempre.
        """
        if not isinstance(source_id, str) or not source_id or any(
            marker in source_id for marker in ("/", "\\", "..")
        ):
            raise DataValidationError("Cache source_id must be a non-empty path-safe identifier.")
        if not isinstance(suffix, str) or not re.fullmatch(r"\.[A-Za-z0-9][A-Za-z0-9._-]{0,19}", suffix):
            raise DataValidationError("Cache suffix must be a file extension without path separators.")
        # Uma trava por consulta: quem chegar depois espera e usa o cache, sem baixar de novo.
        lock_target = self.root / "raw" / source_id / self.cache_key(source_id, params, url)
        with _manifest_lock(lock_target):
            return self._get_locked(source_id, url, params, fetcher, suffix, validar)

    def _get_locked(self, source_id: str, url: str, params: dict[str, Any],
                    fetcher: Callable[[], bytes], suffix: str,
                    validar: Callable[[bytes], object] | None) -> CachedFile:
        key = self.cache_key(source_id, params, url)
        path = self.root / "raw" / source_id / f"{key}{suffix}"
        # No Windows, ler enquanto outro processo troca o manifesto dá PermissionError.
        with _manifest_lock(self._manifest_path):
            manifest = self._read_manifest()
        entry = manifest.get(key)

        # Reuse pre-URL-key cache entries only when their recorded endpoint matches.
        # This keeps existing offline caches usable without serving stale endpoints.
        if entry is None:
            legacy_key = self.cache_key(source_id, params)
            legacy_entry = manifest.get(legacy_key)
            if (
                legacy_entry is not None
                and legacy_entry.get("source_id") == source_id
                and legacy_entry.get("url") == url
                and legacy_entry.get("params") == params
            ):
                key = legacy_key
                path = self.root / "raw" / source_id / f"{key}{suffix}"
                entry = legacy_entry

        if path.exists() and entry is not None:
            if (
                entry.get("source_id") != source_id
                or entry.get("url") != url
                or entry.get("params") != params
            ):
                raise CacheIntegrityError("Cached request metadata does not match the requested source.")
            data = path.read_bytes()
            if _sha256(data) != entry["sha256"]:
                raise CacheIntegrityError(f"Cached file changed after registration: {path}")
            # Cache gravado por versão antiga pode ter resposta ruim: baixa de novo.
            if validar is None or self.offline or _aprovado(validar, data):
                return CachedFile(source_id, path, entry["sha256"], entry["size_bytes"], entry["url"],
                                  entry["params"], entry["acquired_at_utc"], True)
        if self.offline:
            raise OfflineCacheMiss(f"{source_id} {params} is not cached and offline mode is on.")
        data = fetcher()
        if not isinstance(data, (bytes, bytearray)) or not data:
            raise DataValidationError(f"Fetcher for {source_id} returned no bytes.")
        if validar is not None:
            try:
                validar(bytes(data))
            except Exception as exc:  # JSON quebrado, lista vazia, página de erro etc.
                raise DataValidationError(
                    "A fonte respondeu algo que não são os dados (pode estar em manutenção). "
                    "Nada foi guardado; tente de novo daqui a pouco.") from exc
        _atomic_write(path, bytes(data))
        entry = {"source_id": source_id, "url": url, "params": params, "sha256": _sha256(bytes(data)),
                 "size_bytes": len(data),
                 "acquired_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        with _manifest_lock(self._manifest_path):
            manifest = self._read_manifest()
            manifest[key] = entry
            self._write_manifest(manifest)
        return CachedFile(source_id, path, entry["sha256"], entry["size_bytes"], url, params,
                          entry["acquired_at_utc"], False)


# ---------------------------------------------------------------- SIDRA (consulta genérica)

SUPPRESSED_SYMBOLS = {"", "-", "...", "..", "X"}


@dataclass(frozen=True)
class SidraQuery:
    table: str
    variable: str
    period: str
    level: str = "n6"          # n6 = município
    territory: str = "all"
    classifications: tuple[tuple[str, str], ...] = ()

    @property
    def url(self) -> str:
        extra = "".join(f"/c{code}/{cats}" for code, cats in self.classifications)
        return (f"https://apisidra.ibge.gov.br/values/t/{self.table}/{self.level}/{self.territory}"
                f"/v/{self.variable}{extra}/p/{self.period}")

    def params(self) -> dict[str, Any]:
        return {"table": self.table, "variable": self.variable, "period": self.period,
                "level": self.level, "territory": self.territory,
                "classifications": [list(c) for c in self.classifications]}


def parse_sidra_payload(payload: Any, query: SidraQuery, *, value_column: str) -> tuple[pd.DataFrame, dict]:
    """Valida o cabeçalho e as linhas; conta o que foi descartado e por quê."""
    if not isinstance(payload, list) or len(payload) < 2 or not isinstance(payload[0], dict):
        raise DataValidationError("SIDRA payload has no header row and observations.")
    header, items = payload[0], payload[1:]
    labels = {key: str(value) for key, value in header.items()}
    code_cols = {k: v for k, v in labels.items() if k.startswith("D") and k.endswith("C")}
    unit_col = next((k for k, v in code_cols.items() if v.lower().startswith("munic")), None)
    if query.level == "n6" and unit_col is None:
        raise DataValidationError("SIDRA header has no municipality code column.")
    var_col = next((k for k, v in code_cols.items() if v.lower().startswith("vari")), None)
    year_col = next((k for k, v in code_cols.items() if v.lower().startswith("ano")), None)
    several = not query.period.isdigit() and year_col is not None
    rows, dropped, bad_variable, bad_level = [], {}, 0, 0
    seen: set[str] = set()
    for item in items:
        if var_col is not None and str(item.get(var_col, "")).strip() != query.variable:
            bad_variable += 1
            continue
        if query.level == "n6" and str(item.get("NC", "6")).strip() != "6":
            bad_level += 1
            continue
        code = str(item.get(unit_col, "")).strip()
        raw_value = str(item.get("V", "")).strip()
        if raw_value in SUPPRESSED_SYMBOLS:
            dropped[raw_value or "<vazio>"] = dropped.get(raw_value or "<vazio>", 0) + 1
            continue
        try:
            value = float(raw_value.replace(",", "."))
        except ValueError as exc:
            raise DataValidationError(f"Unexpected SIDRA value {raw_value!r} for code {code}") from exc
        year = str(item.get(year_col, "")).strip() if several else ""
        if (code, year) in seen:
            raise DataValidationError(f"Duplicate SIDRA unit code: {code}")
        seen.add((code, year))
        rows.append({"municipality_code": code, "municipality_name": item.get("D1N", ""),
                     value_column: value, **({"reference_year": int(year)} if several else {})})
    if bad_variable or bad_level:
        raise DataValidationError(
            f"SIDRA returned rows for another variable ({bad_variable}) or level ({bad_level}).")
    frame = pd.DataFrame(rows)
    if frame.empty:
        raise DataValidationError("SIDRA returned no usable numeric observations.")
    summary = {"records_received": len(items), "records_used": len(frame),
               "records_dropped_by_symbol": dropped,
               "records_dropped_total": int(sum(dropped.values()))}
    return frame, summary


def _http_get(url: str, timeout: int, data: bytes | None = None) -> bytes:
    """Obtém bytes usando a política compartilhada de repetição; com ``data``, envia por POST."""
    request = None if data is None else Request(url, data=data, headers={
        "User-Agent": USER_AGENT, "Accept": "*/*",
        "Content-Type": "application/x-www-form-urlencoded"})
    return fetch_url_bytes(
        url,
        timeout,
        user_agent=USER_AGENT,
        opener=urlopen,
        sleeper=time.sleep,
        request=request,
    )


def com_ritmo(intervalo: float = 0.5, http_get: Callable = _http_get,
              relogio: Callable[[], float] = time.monotonic,
              esperar: Callable[[float], None] = time.sleep) -> Callable:
    """Espaça os pedidos a uma fonte; o que vem do cache não passa por aqui e não espera."""
    ultimo: list[float] = []

    def pedir(url, timeout, data=None):
        if ultimo:
            falta = intervalo - (relogio() - ultimo[0])
            if falta > 0:
                esperar(falta)
        ultimo[:] = [relogio()]
        return http_get(url, timeout) if data is None else http_get(url, timeout, data)

    return pedir


def fetch_sidra(query: SidraQuery, store: DataStore, *, value_column: str, unit: str = "",
                timeout: int = 90, http_get: Callable[[str, int], bytes] = _http_get
                ) -> tuple[pd.DataFrame, dict]:
    """Baixa (ou lê do cache) uma consulta SIDRA e devolve tabela e metadados auditáveis."""
    cached = store.get(f"sidra_{query.table}_{query.variable}", url=query.url, params=query.params(),
                       fetcher=lambda: http_get(query.url, timeout),
                       validar=lambda data: parse_sidra_payload(
                           json.loads(data.decode("utf-8")), query, value_column=value_column))
    payload = json.loads(cached.path.read_text(encoding="utf-8"))
    frame, summary = parse_sidra_payload(payload, query, value_column=value_column)
    if "reference_year" not in frame.columns:
        frame["reference_year"] = int(query.period) if query.period.isdigit() else query.period
    metadata = {
        "dataset_id": f"ibge_sidra_{query.table}_{query.variable}_{query.period}",
        "institution": "IBGE", "source_url": query.url, "table": query.table,
        "variable": query.variable, "reference_year": int(query.period) if query.period.isdigit() else query.period,
        "value_column": value_column, "unit": unit,
        "acquisition_date_utc": cached.acquired_at_utc, "served_from_cache": cached.from_cache,
        "file_sha256": cached.sha256, "file_size_bytes": cached.size_bytes, **summary,
    }
    return frame, metadata


# ---------------------------------------------------------------- Arquivos locais já existentes

def read_local_source(path: str | Path, *, source_id: str, description: str,
                      reader: Callable[[Path], pd.DataFrame] | None = None) -> tuple[pd.DataFrame, dict]:
    """Usa um arquivo que já está no computador (sem copiar) e registra o hash dele.

    Serve para saídas do EXPVIDA, do mosaico-sus ou do PySUS que o usuário já tem.
    """
    from .data import read_dataset
    source = Path(path)
    if not source.exists():
        raise DataValidationError(f"Local source not found: {source}")
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    frame = reader(source) if reader else read_dataset(source)
    return frame, {"dataset_id": source_id, "institution": "arquivo local", "description": description,
                   "source_url": source.as_posix(), "file_sha256": digest.hexdigest(),
                   "file_size_bytes": source.stat().st_size, "records_received": int(len(frame))}
