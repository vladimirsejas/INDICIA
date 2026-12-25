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
    with pytest.raises(DownloadIntegrityError, match="SHA-256 recebido"):
        DownloadManager(opener=opener).download(
            DownloadRequest("dataset", "https://example.org/data.csv", target,
                            expected_sha256="0" * 64)
        )
    assert not target.exists()
    assert not list(tmp_path.glob("*.part"))


def test_download_enforces_maximum_size_even_without_content_length(tmp_path):
    opener, _ = fake_opener(b"0123456789", include_content_length=False)
    with pytest.raises(AcquisitionError, match="excedeu o limite"):
        DownloadManager(opener=opener).download(
            DownloadRequest("dataset", "https://example.org/data.bin", tmp_path / "data.bin",
                            max_bytes=5)
        )
    assert not (tmp_path / "data.bin").exists()


def test_download_refuses_to_overwrite_by_default(tmp_path):
    target = tmp_path / "existing.csv"
    target.write_text("keep", encoding="utf-8")
    opener, calls = fake_opener(b"new")
    with pytest.raises(AcquisitionError, match="já existe"):
        DownloadManager(opener=opener).download(
            DownloadRequest("dataset", "https://example.org/data.csv", target)
        )
    assert target.read_text(encoding="utf-8") == "keep"
    assert calls == []


@pytest.mark.parametrize("url", ["ftp://example.org/data", "file:///etc/passwd", "/relative/path"])
def test_download_rejects_unsupported_url_schemes(tmp_path, url):
    with pytest.raises(AcquisitionError, match="HTTP ou HTTPS"):
        DownloadManager().download(DownloadRequest("dataset", url, tmp_path / "data"))


def test_download_rejects_embedded_credentials(tmp_path):
    with pytest.raises(AcquisitionError, match="credenciais"):
        DownloadManager().download(
            DownloadRequest("dataset", "https://user:secret@example.org/data", tmp_path / "data")
        )


def test_download_rejects_invalid_source_id_and_hash(tmp_path):
    with pytest.raises(AcquisitionError, match="source_id"):
        DownloadManager().download(
            DownloadRequest("../unsafe", "https://example.org/data", tmp_path / "data")
        )
    with pytest.raises(AcquisitionError, match="64 caracteres"):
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

    with pytest.raises(AcquisitionError, match="tamanho informado"):
        DownloadManager(opener=opener).download(
            DownloadRequest("dataset", "https://example.org/large.bin", tmp_path / "large.bin",
                            max_bytes=10)
        )
    assert not (tmp_path / "large.bin").exists()



def test_download_retries_server_error_with_increasing_wait_and_publishes_once(tmp_path):
    payload = b"arquivo completo"
    calls, waits = [], []

    def opener(request, timeout):
        calls.append(request.full_url)
        if len(calls) == 1:
            return FakeResponse(b"temporario", status=503)
        return FakeResponse(payload)

    target = tmp_path / "dados.csv"
    receipt = DownloadManager(opener=opener, sleeper=waits.append, chunk_size=4).download(
        DownloadRequest("dataset", "https://example.org/dados.csv", target)
    )
    assert target.read_bytes() == payload
    assert receipt.size_bytes == len(payload)
    assert len(calls) == 2
    assert waits == [1.0]
    assert not list(tmp_path.glob("*.part"))
    assert not list(tmp_path.glob(".*.part"))


def test_download_retries_timeout_and_cleans_partial_attempt(tmp_path):
    payload = b"conteudo final"
    calls, waits = [], []

    class PartialThenTimeout(FakeResponse):
        def __init__(self):
            super().__init__(b"parte")
            self.first = True

        def read(self, size=-1):
            if self.first:
                self.first = False
                return super().read(size)
            raise TimeoutError("tempo esgotado")

    def opener(request, timeout):
        calls.append(request.full_url)
        return PartialThenTimeout() if len(calls) == 1 else FakeResponse(payload)

    target = tmp_path / "dados.bin"
    DownloadManager(opener=opener, sleeper=waits.append, chunk_size=8).download(
        DownloadRequest("dataset", "https://example.org/dados.bin", target)
    )
    assert target.read_bytes() == payload
    assert len(calls) == 2 and waits == [1.0]
    assert not list(tmp_path.glob(".*.part"))


def test_download_retries_429_and_5xx_at_most_three_attempts(tmp_path):
    waits, calls = [], []

    def opener(request, timeout):
        calls.append(request.full_url)
        return FakeResponse(b"indisponivel", status=429)

    with pytest.raises(AcquisitionError, match="HTTP 429"):
        DownloadManager(opener=opener, sleeper=waits.append).download(
            DownloadRequest("dataset", "https://example.org/dados.csv", tmp_path / "dados.csv")
        )
    assert len(calls) == 3
    assert waits == [1.0, 2.0]
    assert not (tmp_path / "dados.csv").exists()
    assert not list(tmp_path.glob(".*.part"))


def test_download_does_not_retry_other_client_errors(tmp_path):
    from urllib.error import HTTPError

    calls, waits = [], []

    def opener(request, timeout):
        calls.append(request.full_url)
        raise HTTPError(request.full_url, 404, "não encontrado", None, None)

    with pytest.raises(AcquisitionError, match="HTTP 404"):
        DownloadManager(opener=opener, sleeper=waits.append).download(
            DownloadRequest("dataset", "https://example.org/inexistente.csv", tmp_path / "dados.csv")
        )
    assert len(calls) == 1
    assert waits == []


def test_fetch_url_bytes_retries_timeout_without_network():
    from indicia.acquisition import fetch_url_bytes

    calls, waits = [], []

    class Response(FakeResponse):
        pass

    def opener(request, timeout):
        calls.append(request.full_url)
        if len(calls) == 1:
            raise TimeoutError("timeout")
        return Response(b"resposta")

    assert fetch_url_bytes(
        "https://example.org/api", 5, opener=opener, sleeper=waits.append
    ) == b"resposta"
    assert len(calls) == 2 and waits == [1.0]


def test_fetch_url_bytes_does_not_retry_http_400():
    from urllib.error import HTTPError
    from indicia.acquisition import fetch_url_bytes

    calls, waits = [], []

    def opener(request, timeout):
        calls.append(request.full_url)
        raise HTTPError(request.full_url, 400, "solicitação inválida", None, None)

    with pytest.raises(AcquisitionError, match="HTTP 400"):
        fetch_url_bytes("https://example.org/api", 5, opener=opener, sleeper=waits.append)
    assert len(calls) == 1 and waits == []



def test_all_download_paths_send_the_single_ascii_user_agent(monkeypatch, tmp_path):
    from indicia.acquisition import USER_AGENT, fetch_url_bytes
    import indicia.sources as sources

    assert USER_AGENT == "INDICIA/0.2.0 (research reproducibility)"
    assert USER_AGENT.isascii()

    seen = []

    def opener(request, timeout):
        seen.append(request.get_header("User-agent"))
        return FakeResponse(b"ok")

    fetch_url_bytes("https://example.org/shared", 5, opener=opener)
    DownloadManager(opener=opener).download(
        DownloadRequest("dataset", "https://example.org/download", tmp_path / "download.bin")
    )
    monkeypatch.setattr(sources, "urlopen", opener)
    sources._http_get("https://example.org/source-connector", 5)

    assert seen == [USER_AGENT, USER_AGENT, USER_AGENT]
    assert all(value.isascii() for value in seen)
