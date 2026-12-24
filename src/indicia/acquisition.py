"""Explicit, auditable downloads for public datasets.

Downloads are opt-in, streamed to a temporary file, size-limited, hashed, and
published atomically. Archive extraction and crawling are deliberately out of
scope: source-specific adapters must define those operations separately.
"""
from __future__ import annotations

import hashlib
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class AcquisitionError(ValueError):
    """Base error for a failed or unsafe acquisition request."""


class DownloadIntegrityError(AcquisitionError):
    """Downloaded bytes do not match the declared integrity constraints."""


@dataclass(frozen=True)
class DownloadRequest:
    source_id: str
    url: str
    destination: str | Path
    expected_sha256: str | None = None
    max_bytes: int = 2_000_000_000
    timeout: int = 60
    overwrite: bool = False


@dataclass(frozen=True)
class DownloadReceipt:
    source_id: str
    source_url: str
    destination: str
    size_bytes: int
    sha256: str
    acquired_at_utc: str
    content_type: str | None

    def to_dict(self) -> dict:
        return asdict(self)


def _validate_request(request: DownloadRequest) -> Path:
    if not request.source_id or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", request.source_id):
        raise AcquisitionError("source_id must contain 1-100 safe ASCII characters.")
    parsed = urlsplit(request.url)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise AcquisitionError("Only absolute HTTP or HTTPS URLs are supported.")
    if parsed.username is not None or parsed.password is not None:
        raise AcquisitionError("URLs containing embedded credentials are not allowed.")
    if request.max_bytes <= 0:
        raise AcquisitionError("max_bytes must be positive.")
    if request.timeout <= 0:
        raise AcquisitionError("timeout must be positive.")
    if request.expected_sha256 is not None and not re.fullmatch(r"[0-9a-fA-F]{64}", request.expected_sha256):
        raise AcquisitionError("expected_sha256 must be a 64-character hexadecimal SHA-256.")
    destination = Path(request.destination).expanduser()
    if destination.exists() and not request.overwrite:
        raise AcquisitionError(f"Destination already exists: {destination}")
    if destination.exists() and destination.is_dir():
        raise AcquisitionError("Destination must be a file path, not a directory.")
    return destination


class DownloadManager:
    """Download a single explicitly selected HTTP(S) resource to local storage."""

    def __init__(
        self,
        *,
        opener: Callable = urlopen,
        chunk_size: int = 1024 * 1024,
        user_agent: str = "INDICIA/0.4 (scientific data acquisition)",
    ):
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive.")
        self._opener = opener
        self.chunk_size = chunk_size
        self.user_agent = user_agent

    def download(self, request: DownloadRequest) -> DownloadReceipt:
        destination = _validate_request(request)
        destination.parent.mkdir(parents=True, exist_ok=True)
        http_request = Request(
            request.url,
            headers={"User-Agent": self.user_agent, "Accept": "*/*"},
        )
        temporary_path: Path | None = None
        digest = hashlib.sha256()
        total = 0
        content_type = None
        try:
            with self._opener(http_request, timeout=request.timeout) as response:
                status = getattr(response, "status", 200)
                if status < 200 or status >= 300:
                    raise AcquisitionError(f"Source returned HTTP status {status}.")
                content_type = response.headers.get("Content-Type")
                declared_length = response.headers.get("Content-Length")
                if declared_length:
                    try:
                        declared_size = int(declared_length)
                    except ValueError as exc:
                        raise AcquisitionError("Source returned an invalid Content-Length header.") from exc
                    if declared_size > request.max_bytes:
                        raise AcquisitionError("Declared download size exceeds max_bytes.")

                with tempfile.NamedTemporaryFile(
                    mode="wb",
                    prefix=f".{destination.name}.",
                    suffix=".part",
                    dir=destination.parent,
                    delete=False,
                ) as temporary:
                    temporary_path = Path(temporary.name)
                    while True:
                        chunk = response.read(self.chunk_size)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > request.max_bytes:
                            raise AcquisitionError("Download exceeded max_bytes.")
                        digest.update(chunk)
                        temporary.write(chunk)
                    temporary.flush()
                    os.fsync(temporary.fileno())

            if total == 0:
                raise AcquisitionError("The source returned an empty file.")
            actual_sha256 = digest.hexdigest()
            if request.expected_sha256 and actual_sha256.lower() != request.expected_sha256.lower():
                raise DownloadIntegrityError(
                    f"SHA-256 mismatch: expected {request.expected_sha256}, received {actual_sha256}."
                )

            if request.overwrite:
                os.replace(temporary_path, destination)
            else:
                try:
                    os.link(temporary_path, destination)
                except FileExistsError as exc:
                    raise AcquisitionError(f"Destination already exists: {destination}") from exc
                temporary_path.unlink()
            temporary_path = None

            return DownloadReceipt(
                source_id=request.source_id,
                source_url=request.url,
                destination=str(destination.resolve()),
                size_bytes=total,
                sha256=actual_sha256,
                acquired_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                content_type=content_type,
            )
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise AcquisitionError(f"Download failed: {exc}") from exc
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
