"""IFIX (B3), fechamento mensal, buscado online com cache, hash e modo offline.

Usa o serviço que a própria página de estatísticas históricas da B3 consulta. Esse serviço não tem documentação
pública nem garantia de estabilidade: se mudar, a busca falha com erro claro e nada é preenchido.
"""
from __future__ import annotations

import base64
import json
from typing import Callable

import pandas as pd

from ..data import DataValidationError
from ..sources import DataStore, _http_get

B3_BASE = "https://sistemaswebb3-listados.b3.com.br/indexStatisticsProxy/IndexCall/GetMonthlyEvolution/"


def b3_url(index: str = "IFIX", start: str = "2012-01-01", end: str = "2026-12-31") -> str:
    payload = {"index": index, "language": "pt-br", "dateInitial": start, "dateFinal": end}
    return B3_BASE + base64.b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()


def parse_b3_monthly(payload, *, last_closed_period: str | None = None) -> tuple[pd.Series, dict]:
    """Converte a resposta em série AAAA-MM. Meses depois de ``last_closed_period`` (mês ainda aberto) são descartados e contados."""
    if not isinstance(payload, list) or not payload:
        raise DataValidationError("B3 payload is empty or not a list.")
    values = {}
    for item in payload:
        try:
            period = f"{int(item['year']):04d}-{int(item['month']):02d}"
            value = float(item["indexClosingRate"])
        except (KeyError, TypeError, ValueError) as exc:
            raise DataValidationError(f"Unexpected B3 record: {str(item)[:80]}") from exc
        if period in values:
            raise DataValidationError(f"Duplicate month in B3 payload: {period}")
        if not value > 0:
            raise DataValidationError(f"Non-positive index value in {period}.")
        values[period] = value
    series = pd.Series(values, dtype="float64").sort_index()
    dropped_open = 0
    if last_closed_period is not None:
        keep = series.index <= last_closed_period
        dropped_open = int((~keep).sum())
        series = series[keep]
    if series.empty:
        raise DataValidationError("No closed months left in B3 series.")
    return series, {"records": len(payload), "dropped_open_months": dropped_open,
                    "first_period": series.index[0], "last_period": series.index[-1]}


def previous_month(today: str) -> str:
    """Último mês fechado dado hoje em AAAA-MM-DD."""
    y, m = int(today[:4]), int(today[5:7])
    n = y * 12 + m - 2
    return f"{n // 12}-{n % 12 + 1:02d}"


def fetch_ifix(store: DataStore, *, today: str, start: str = "2012-01-01",
               http_get: Callable[[str, int], bytes] = _http_get) -> tuple[pd.Series, dict]:
    """``today`` é informado pelo chamador (AAAA-MM-DD) para o resultado ser reproduzível: o mês corrente fica de fora."""
    url = b3_url("IFIX", start, f"{today[:4]}-12-31")
    cached = store.get("b3_ifix_monthly", url=url, params={"index": "IFIX", "start": start, "year_end": today[:4]},
                       fetcher=lambda: http_get(url, 90))
    text = cached.path.read_text(encoding="utf-8")
    if text.lstrip().startswith("<"):
        raise DataValidationError("B3 returned a web page instead of data (service changed or blocked).")
    series, summary = parse_b3_monthly(json.loads(text), last_closed_period=previous_month(today))
    meta = {"dataset_id": "b3_ifix_monthly", "institution": "B3", "name": "ifix_total_return", "unit": "pontos (retorno total)",
            "source_url": url, "file_sha256": cached.sha256, "acquisition_date_utc": cached.acquired_at_utc,
            "served_from_cache": cached.from_cache, "today_used": today, **summary}
    return series, meta
