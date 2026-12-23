import base64
import json

import pytest

from indicia.data import DataValidationError
from indicia.real_estate import fetch_ifix, parse_b3_monthly
from indicia.real_estate.b3 import b3_url, previous_month
from indicia.sources import DataStore, OfflineCacheMiss

DATA = [{"month": m, "year": 2026, "indexClosingRate": 3000 + m} for m in range(1, 13)]


def test_url_payload_matches_site_format():
    payload = json.loads(base64.b64decode(b3_url("IFIX", "2012-01-01", "2026-12-31").rsplit("/", 1)[1]))
    assert payload == {"index": "IFIX", "language": "pt-br", "dateInitial": "2012-01-01", "dateFinal": "2026-12-31"}


def test_open_month_is_dropped_and_counted():
    s, info = parse_b3_monthly(DATA, last_closed_period=previous_month("2026-12-23"))
    assert s.index[-1] == "2026-11" and info["dropped_open_months"] == 1
    assert previous_month("2026-01-05") == "2025-12"


def test_rejects_duplicates_bad_records_and_non_positive():
    with pytest.raises(DataValidationError, match="Duplicate"):
        parse_b3_monthly(DATA + [DATA[0]])
    with pytest.raises(DataValidationError, match="Unexpected"):
        parse_b3_monthly([{"month": 1}])
    with pytest.raises(DataValidationError, match="Non-positive"):
        parse_b3_monthly([{"month": 1, "year": 2026, "indexClosingRate": 0}])


def test_fetch_caches_offline_and_detects_html(tmp_path):
    calls = []
    def get(url, timeout):
        calls.append(url); return json.dumps(DATA).encode()
    store = DataStore(tmp_path)
    fetch_ifix(store, today="2026-12-23", http_get=get)
    s, meta = fetch_ifix(DataStore(tmp_path, offline=True), today="2026-12-23", http_get=get)
    assert len(calls) == 1 and meta["served_from_cache"] and s.index[-1] == "2026-11"
    with pytest.raises(OfflineCacheMiss):
        fetch_ifix(DataStore(tmp_path / "vazio", offline=True), today="2026-12-23", http_get=get)
    with pytest.raises(DataValidationError, match="web page"):
        fetch_ifix(DataStore(tmp_path / "x"), today="2026-12-23", http_get=lambda u, t: b"<html>erro</html>")
