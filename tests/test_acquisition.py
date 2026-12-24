from __future__ import annotations

import hashlib
import io
from email.message import Message

import pytest

from indicia.acquisition import (
    AcquisitionError,
    DownloadIntegrityError,
    DownloadManager,
    DownloadRequest,
)


class FakeResponse:
    def __init__(self, data: bytes, *, status: int = 200, content_type: str = "text/csv", include_content_length: bool = True):
        self._stream = io.BytesIO(data)
        self.status = status
        self.headers = Message()
        self.headers["Content-Type"] = content_type
        if include_content_length:
            self.headers["Content-Length"] = str(len(data))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return self._stream.read(size)


def fake_opener(data: bytes, *, status: int = 200, include_content_length: bool = True):
    calls = []

    def opener(request, timeout):
        calls.append((request.full_url, timeout))
        return FakeResponse(data, status=status, include_content_length=include_content_length)

    return opener, calls


def test_download_streams_and_returns_auditable_receipt(tmp_path):
    payload = b"municipality_code,population\n3550308,12000000\n"
    opener, calls = fake_opener(payload)
    target = tmp_path / "raw" / "population.csv"

    receipt = DownloadManager(opener=opener, chunk_size=7).download(
        DownloadRequest("ibge_population", "https://example.org/population.csv", target)
    )

    assert target.read_bytes() == payload
    assert receipt.size_bytes == len(payload)
    assert receipt.sha256 == hashlib.sha256(payload).hexdigest()
    assert receipt.content_type == "text/csv"
    assert receipt.destination == str(target.resolve())
    assert calls == [("https://example.org/population.csv", 60)]
    assert not list(target.parent.glob("*.part"))


def test_download_checks_expected_hash(tmp_path):
    payload = b"data"
    opener, _ = fake_opener(payload)
    expected = hashlib.sha256(payload).hexdigest()
    receipt = DownloadManager(opener=opener).download(
        DownloadRequest("dataset", "https://example.org/data.csv", tmp_path / "data.csv",
                        expected_sha256=expected)
    )
    assert receipt.sha256 == expected


def test_download_rejects_hash_mismatch_without_publishing_file(tmp_path):
    opener, _ = fake_opener(b"tampered")
    target = tmp_path / "data.csv"
    with pytest.raises(DownloadIntegrityError, match="SHA-256 mismatch"):
        DownloadManager(opener=opener).download(
            DownloadRequest("dataset", "https://example.org/data.csv", target,
                            expected_sha256="0" * 64)
        )
    assert not target.exists()
    assert not list(tmp_path.glob("*.part"))


def test_download_enforces_maximum_size_even_without_content_length(tmp_path):
    opener, _ = fake_opener(b"0123456789", include_content_length=False)
    with pytest.raises(AcquisitionError, match="exceeded max_bytes"):
        DownloadManager(opener=opener).download(
            DownloadRequest("dataset", "https://example.org/data.bin", tmp_path / "data.bin",
                            max_bytes=5)
        )
    assert not (tmp_path / "data.bin").exists()


def test_download_refuses_to_overwrite_by_default(tmp_path):
    target = tmp_path / "existing.csv"
    target.write_text("keep", encoding="utf-8")
    opener, calls = fake_opener(b"new")
    with pytest.raises(AcquisitionError, match="already exists"):
        DownloadManager(opener=opener).download(
            DownloadRequest("dataset", "https://example.org/data.csv", target)
        )
    assert target.read_text(encoding="utf-8") == "keep"
    assert calls == []


@pytest.mark.parametrize("url", ["ftp://example.org/data", "file:///etc/passwd", "/relative/path"])
def test_download_rejects_unsupported_url_schemes(tmp_path, url):
    with pytest.raises(AcquisitionError, match="HTTP or HTTPS"):
        DownloadManager().download(DownloadRequest("dataset", url, tmp_path / "data"))


def test_download_rejects_embedded_credentials(tmp_path):
    with pytest.raises(AcquisitionError, match="credentials"):
        DownloadManager().download(
            DownloadRequest("dataset", "https://user:secret@example.org/data", tmp_path / "data")
        )


def test_download_rejects_invalid_source_id_and_hash(tmp_path):
    with pytest.raises(AcquisitionError, match="source_id"):
        DownloadManager().download(
            DownloadRequest("../unsafe", "https://example.org/data", tmp_path / "data")
        )
    with pytest.raises(AcquisitionError, match="64-character"):
        DownloadManager().download(
            DownloadRequest("dataset", "https://example.org/data", tmp_path / "data",
                            expected_sha256="not-a-hash")
        )


def test_download_refuses_declared_size_over_limit(tmp_path):
    class LargeResponse(FakeResponse):
        def __init__(self):
            super().__init__(b"x")
            self.headers.replace_header("Content-Length", "999")

    def opener(request, timeout):
        return LargeResponse()

    with pytest.raises(AcquisitionError, match="Declared download size"):
        DownloadManager(opener=opener).download(
            DownloadRequest("dataset", "https://example.org/large.bin", tmp_path / "large.bin",
                            max_bytes=10)
        )
    assert not (tmp_path / "large.bin").exists()
