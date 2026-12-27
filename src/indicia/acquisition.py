"""Downloads explícitos, auditáveis e resistentes para dados públicos."""
from __future__ import annotations

import hashlib
import os
import re
import socket
import tempfile
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


_MAX_ATTEMPTS = 3
USER_AGENT = "INDICIA/0.2.0 (research reproducibility)"


class AcquisitionError(ValueError):
    """Erro de aquisição ou de validação de um pedido de download."""


class DownloadIntegrityError(AcquisitionError):
    """Os bytes recebidos não correspondem às condições de integridade declaradas."""


class _RetryableHTTPStatus(Exception):
    def __init__(self, status: int):
        self.status = status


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

    def standard(self) -> dict:
        """Proveniência no mesmo formato dos conectores."""
        from .connectors.base import standard_provenance

        return standard_provenance(
            method="download_generico", dataset_id=self.source_id, source_url=self.source_url,
            parameters={}, acquisition_date_utc=self.acquired_at_utc, file_sha256=self.sha256,
            file_size_bytes=self.size_bytes, served_from_cache=False)


def _retryable_status(status: int) -> bool:
    return status == 429 or 500 <= status <= 599


def _http_status_error(status: int) -> AcquisitionError:
    if 400 <= status <= 499:
        return AcquisitionError(
            f"A fonte recusou a solicitação (HTTP {status}). Confira o endereço, o código e os parâmetros; "
            "esse erro não será repetido."
        )
    return AcquisitionError(f"A fonte respondeu com um status HTTP inesperado ({status}). Confira o endereço e tente novamente.")


def _is_timeout_reason(reason) -> bool:
    return isinstance(reason, (TimeoutError, socket.timeout)) or (
        isinstance(reason, str) and ("timed out" in reason.lower() or "timeout" in reason.lower())
    )


def _retry_failure_message(kind: str, status: int | None = None) -> str:
    if kind == "timeout":
        return (
            f"A conexão expirou após {_MAX_ATTEMPTS} tentativas. Aumente --timeout ou tente novamente "
            "quando a conexão estiver mais estável."
        )
    if status == 429:
        return (
            f"A fonte limitou as solicitações (HTTP 429) após {_MAX_ATTEMPTS} tentativas. "
            "Aguarde alguns minutos antes de executar o comando novamente."
        )
    return (
        f"A fonte está temporariamente indisponível (HTTP {status}) após {_MAX_ATTEMPTS} tentativas. "
        "Tente novamente mais tarde."
    )


def _validate_request(request: DownloadRequest) -> Path:
    if not request.source_id or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", request.source_id):
        raise AcquisitionError("O identificador source_id da fonte deve ter de 1 a 100 caracteres ASCII seguros.")
    parsed = urlsplit(request.url)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise AcquisitionError("Informe um endereço absoluto HTTP ou HTTPS.")
    if parsed.username is not None or parsed.password is not None:
        raise AcquisitionError("URLs com credenciais (usuário ou senha) embutidas não são permitidas.")
    if request.max_bytes <= 0:
        raise AcquisitionError("O limite máximo de bytes deve ser positivo.")
    if request.timeout <= 0:
        raise AcquisitionError("O tempo limite deve ser positivo.")
    if request.expected_sha256 is not None and not re.fullmatch(r"[0-9a-fA-F]{64}", request.expected_sha256):
        raise AcquisitionError("O SHA-256 esperado deve conter exatamente 64 caracteres hexadecimais.")
    destination = Path(request.destination).expanduser()
    if destination.exists() and not request.overwrite:
        raise AcquisitionError(f"O arquivo de destino já existe: {destination}")
    if destination.exists() and destination.is_dir():
        raise AcquisitionError("O destino precisa ser um caminho de arquivo, não uma pasta.")
    return destination


def _retry_after(exc: HTTPError) -> float:
    """Segundos que a fonte pediu para esperar (Retry-After), no máximo dois minutos."""
    valor = exc.headers.get("Retry-After") if exc.headers else None
    return min(float(valor), 120.0) if valor and valor.strip().isdigit() else 0.0


def fetch_url_bytes(
    url: str,
    timeout: int,
    *,
    opener: Callable = urlopen,
    sleeper: Callable[[float], None] = time.sleep,
    backoff_seconds: float = 1.0,
    user_agent: str = USER_AGENT,
    request: Request | None = None,
) -> bytes:
    """Obtém uma resposta HTTP em memória com política comum de repetição."""
    http_request = request or Request(url, headers={"User-Agent": user_agent, "Accept": "*/*"})
    last_failure: tuple[str, int | None] | None = None
    espera_pedida = 0.0
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            with opener(http_request, timeout=timeout) as response:
                status = getattr(response, "status", 200)
                if _retryable_status(status):
                    last_failure = ("http", status)
                elif status >= 400:
                    raise _http_status_error(status)
                else:
                    payload = response.read()
                    if not payload:
                        raise AcquisitionError("A fonte retornou uma resposta vazia. Confira os parâmetros da consulta.")
                    return payload
        except HTTPError as exc:
            if _retryable_status(exc.code):
                last_failure = ("http", exc.code)
                espera_pedida = _retry_after(exc)
            else:
                raise _http_status_error(exc.code) from exc
        except (TimeoutError, socket.timeout):
            last_failure = ("timeout", None)
        except URLError as exc:
            # conexão derrubada no meio (o INEP faz isso) também merece nova tentativa
            if _is_timeout_reason(exc.reason) or isinstance(exc.reason, ConnectionResetError):
                last_failure = ("timeout", None)
            else:
                raise AcquisitionError(
                    "Não foi possível conectar à fonte. Verifique a internet e o endereço oficial antes de tentar novamente."
                ) from exc
        except OSError as exc:
            if isinstance(exc, (TimeoutError, socket.timeout)):
                last_failure = ("timeout", None)
            else:
                raise AcquisitionError(
                    "Falha ao receber os dados. Verifique a conexão e tente novamente."
                ) from exc
        if last_failure is not None:
            if attempt < _MAX_ATTEMPTS:
                sleeper(max(backoff_seconds * (2 ** (attempt - 1)), espera_pedida))
            else:
                raise AcquisitionError(_retry_failure_message(*last_failure))


class DownloadManager:
    """Baixa um único recurso HTTP(S), verificando integridade e publicando atomicamente."""

    def __init__(
        self,
        *,
        opener: Callable = urlopen,
        chunk_size: int = 1024 * 1024,
        user_agent: str = USER_AGENT,
        sleeper: Callable[[float], None] = time.sleep,
        backoff_seconds: float = 1.0,
    ):
        if chunk_size <= 0:
            raise ValueError("O tamanho do bloco deve ser positivo.")
        if backoff_seconds < 0:
            raise ValueError("O intervalo de espera não pode ser negativo.")
        self._opener = opener
        self.chunk_size = chunk_size
        self.user_agent = user_agent
        self._sleeper = sleeper
        self.backoff_seconds = backoff_seconds

    def download(self, request: DownloadRequest) -> DownloadReceipt:
        destination = _validate_request(request)
        destination.parent.mkdir(parents=True, exist_ok=True)
        http_request = Request(
            request.url,
            headers={"User-Agent": self.user_agent, "Accept": "*/*"},
        )
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            temporary_path: Path | None = None
            last_failure: tuple[str, int | None] | None = None
            digest = hashlib.sha256()
            total = 0
            content_type = None
            try:
                with self._opener(http_request, timeout=request.timeout) as response:
                    status = getattr(response, "status", 200)
                    if _retryable_status(status):
                        raise _RetryableHTTPStatus(status)
                    if status >= 400:
                        raise _http_status_error(status)
                    content_type = response.headers.get("Content-Type")
                    declared_length = response.headers.get("Content-Length")
                    if declared_length:
                        try:
                            declared_size = int(declared_length)
                        except ValueError as exc:
                            raise AcquisitionError("A fonte informou um tamanho de arquivo inválido.") from exc
                        if declared_size > request.max_bytes:
                            raise AcquisitionError(
                                "O tamanho informado pela fonte excede o limite configurado. "
                                "Aumente --max-bytes somente se confiar na origem."
                            )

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
                                raise AcquisitionError(
                                    "O download excedeu o limite configurado. "
                                    "Aumente --max-bytes somente se confiar na origem."
                                )
                            digest.update(chunk)
                            temporary.write(chunk)
                        temporary.flush()
                        os.fsync(temporary.fileno())

                if total == 0:
                    raise AcquisitionError("A fonte retornou um arquivo vazio. Confira a URL e os parâmetros.")
                actual_sha256 = digest.hexdigest()
                if request.expected_sha256 and actual_sha256.lower() != request.expected_sha256.lower():
                    raise DownloadIntegrityError(
                        f"O SHA-256 recebido ({actual_sha256}) não corresponde ao esperado "
                        f"({request.expected_sha256}). Confira a origem e o arquivo publicado."
                    )

                if request.overwrite:
                    os.replace(temporary_path, destination)
                else:
                    try:
                        os.link(temporary_path, destination)
                    except FileExistsError as exc:
                        raise AcquisitionError(f"O arquivo de destino já existe: {destination}") from exc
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
            except _RetryableHTTPStatus as exc:
                last_failure = ("http", exc.status)
            except HTTPError as exc:
                if _retryable_status(exc.code):
                    last_failure = ("http", exc.code)
                else:
                    raise _http_status_error(exc.code) from exc
            except (TimeoutError, socket.timeout):
                last_failure = ("timeout", None)
            except URLError as exc:
                if _is_timeout_reason(exc.reason):
                    last_failure = ("timeout", None)
                else:
                    raise AcquisitionError(
                        "Não foi possível conectar à fonte. Verifique a internet e o endereço oficial antes de tentar novamente."
                    ) from exc
            except AcquisitionError:
                raise
            except OSError as exc:
                if isinstance(exc, (TimeoutError, socket.timeout)):
                    last_failure = ("timeout", None)
                else:
                    raise AcquisitionError(
                        "Falha ao receber ou gravar o arquivo. Verifique a conexão, o espaço livre e as permissões da pasta."
                    ) from exc
            finally:
                if temporary_path is not None:
                    temporary_path.unlink(missing_ok=True)

            if last_failure is not None:
                if attempt < _MAX_ATTEMPTS:
                    self._sleeper(self.backoff_seconds * (2 ** (attempt - 1)))
                else:
                    raise AcquisitionError(_retry_failure_message(*last_failure))
        raise AcquisitionError("O download não foi concluído. Verifique a fonte e tente novamente.")
