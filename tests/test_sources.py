import json

import pandas as pd
import pytest

from indicia.data import DataValidationError
from indicia.sources import (CacheIntegrityError, DataStore, OfflineCacheMiss, SidraQuery, fetch_sidra,
                             parse_sidra_payload, read_local_source)

QUERY = SidraQuery("4709", "93", "2022")


def payload(rows=None):
    header = {"NC": "Nível Territorial (Código)", "V": "Valor", "D1C": "Município (Código)",
              "D1N": "Município", "D2C": "Variável (Código)", "D3C": "Ano (Código)"}
    rows = rows or [("3550308", "100"), ("3509502", "50"), ("3543402", "-")]
    return [header] + [{"NC": "6", "V": v, "D1C": c, "D1N": f"M{c}", "D2C": "93", "D3C": "2022"} for c, v in rows]


def fake_get(calls):
    def get(url, timeout):
        calls.append(url)
        return json.dumps(payload()).encode("utf-8")
    return get


def test_parse_counts_suppressed_values_and_checks_header():
    frame, summary = parse_sidra_payload(payload(), QUERY, value_column="population")
    assert list(frame["municipality_code"]) == ["3550308", "3509502"]
    assert summary["records_dropped_by_symbol"] == {"-": 1} and summary["records_received"] == 3


def test_parse_rejects_other_variable_duplicates_and_bad_values():
    other = payload()
    other[1]["D2C"] = "37"
    with pytest.raises(DataValidationError, match="another variable"):
        parse_sidra_payload(other, QUERY, value_column="v")
    with pytest.raises(DataValidationError, match="Duplicate"):
        parse_sidra_payload(payload([("3550308", "1"), ("3550308", "2")]), QUERY, value_column="v")
    with pytest.raises(DataValidationError, match="Unexpected"):
        parse_sidra_payload(payload([("3550308", "abc")]), QUERY, value_column="v")
    with pytest.raises(DataValidationError, match="header"):
        parse_sidra_payload([{"x": 1}, {"V": "1"}], QUERY, value_column="v")


def test_fetch_uses_cache_second_time_and_offline_mode(tmp_path):
    calls = []
    store = DataStore(tmp_path / "cache")
    frame, meta = fetch_sidra(QUERY, store, value_column="population", http_get=fake_get(calls))
    assert len(calls) == 1 and meta["served_from_cache"] is False
    frame2, meta2 = fetch_sidra(QUERY, store, value_column="population", http_get=fake_get(calls))
    assert len(calls) == 1 and meta2["served_from_cache"] is True
    assert meta2["file_sha256"] == meta["file_sha256"] and frame.equals(frame2)
    offline = DataStore(tmp_path / "cache", offline=True)
    assert fetch_sidra(QUERY, offline, value_column="population")[1]["served_from_cache"] is True
    with pytest.raises(OfflineCacheMiss):
        fetch_sidra(SidraQuery("5938", "37", "2022"), offline, value_column="gdp")


def test_tampered_cache_file_is_rejected(tmp_path):
    store = DataStore(tmp_path)
    fetch_sidra(QUERY, store, value_column="population", http_get=fake_get([]))
    next((tmp_path / "raw").rglob("*.json")).write_text("[]")
    with pytest.raises(CacheIntegrityError):
        fetch_sidra(QUERY, store, value_column="population", http_get=fake_get([]))


def test_local_source_records_hash_without_copying(tmp_path):
    path = tmp_path / "x.csv"
    pd.DataFrame({"a": [1, 2]}).to_csv(path, index=False)
    frame, meta = read_local_source(path, source_id="local_x", description="teste")
    assert len(frame) == 2 and len(meta["file_sha256"]) == 64
    assert [p.name for p in tmp_path.iterdir()] == ["x.csv"]
    with pytest.raises(DataValidationError):
        read_local_source(tmp_path / "nao_existe.csv", source_id="y", description="")


def test_datastore_publishes_cache_and_manifest_without_partial_files(tmp_path):
    store = DataStore(tmp_path / "cache")
    result = store.get(
        "source",
        url="https://example.org/data.json",
        params={"year": 2022},
        fetcher=lambda: b'{"ok": true}',
    )
    assert result.path.read_bytes() == b'{"ok": true}'
    assert (tmp_path / "cache" / "manifest.json").is_file()
    assert not list((tmp_path / "cache").rglob("*.part"))



def test_datastore_cache_identity_includes_endpoint_url(tmp_path):
    store = DataStore(tmp_path / "cache")
    first = store.get(
        "source", url="https://one.example/data.json", params={"year": 2022},
        fetcher=lambda: b"first",
    )
    second = store.get(
        "source", url="https://two.example/data.json", params={"year": 2022},
        fetcher=lambda: b"second",
    )
    assert first.path != second.path
    assert first.path.read_bytes() == b"first"
    assert second.path.read_bytes() == b"second"


def test_datastore_reuses_legacy_cache_only_for_the_same_url(tmp_path):
    store = DataStore(tmp_path / "cache")
    params = {"year": 2022}
    legacy_key = store.cache_key("source", params)
    legacy_path = store.root / "raw" / "source" / f"{legacy_key}.json"
    legacy_path.parent.mkdir(parents=True)
    legacy_path.write_bytes(b"legacy")
    import hashlib
    manifest = {
        legacy_key: {
            "source_id": "source",
            "url": "https://one.example/data.json",
            "params": params,
            "sha256": hashlib.sha256(b"legacy").hexdigest(),
            "size_bytes": 6,
            "acquired_at_utc": "2026-12-25T00:00:00+00:00",
        }
    }
    (store.root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    cached = store.get(
        "source", url="https://one.example/data.json", params=params,
        fetcher=lambda: b"must-not-fetch",
    )
    assert cached.from_cache is True
    assert cached.path == legacy_path

    fresh = store.get(
        "source", url="https://two.example/data.json", params=params,
        fetcher=lambda: b"new-endpoint",
    )
    assert fresh.from_cache is False
    assert fresh.path.read_bytes() == b"new-endpoint"


@pytest.mark.parametrize("suffix", ["../escape", "/absolute", "\\\\escape", ""])
def test_datastore_rejects_unsafe_cache_suffix(tmp_path, suffix):
    store = DataStore(tmp_path / "cache")
    with pytest.raises(DataValidationError, match="suffix"):
        store.get(
            "source", url="https://example.org/data", params={},
            fetcher=lambda: b"data", suffix=suffix,
        )
