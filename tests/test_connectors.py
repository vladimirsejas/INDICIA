import json
import pytest
from indicia.sources import DataStore
from indicia.connectors import BcbSgsConnector, IpeadataConnector, SidraConnector
from indicia.data import DataValidationError

def sidra_payload():
    return [
        {"NC": "Nível Territorial (Código)", "D1C": "Município (Código)", "D1N": "Município",
         "D2C": "Variável (Código)", "V": "Valor"},
        {"NC": "6", "D1C": "3550308", "D1N": "São Paulo", "D2C": "93", "V": "100"},
    ]

def test_sidra_connector_cache(tmp_path):
    calls, payload = [], sidra_payload()
    def fake_get(url, timeout):
        calls.append((url, timeout))
        return json.dumps(payload, ensure_ascii=False).encode("utf-8")
    connector = SidraConnector(DataStore(tmp_path), http_get=fake_get)
    first = connector.fetch(table="4709", variable="93", period="2022", value_column="population")
    second = connector.fetch(table="4709", variable="93", period="2022", value_column="population")
    assert first.institution == "IBGE" and first.frame.iloc[0]["population"] == 100
    assert first.provenance["served_from_cache"] is False
    assert second.provenance["served_from_cache"] is True
    assert len(calls) == 1

def test_bcb_connector_cache_and_duplicate_validation(tmp_path):
    payload = [{"data": "01/01/2020", "valor": "4,5"}, {"data": "01/02/2020", "valor": "4,6"}]
    calls = []
    def get(url, timeout):
        calls.append(url); return json.dumps(payload).encode()
    connector = BcbSgsConnector(DataStore(tmp_path), get)
    result = connector.fetch(code=4390, start="01/01/2020", end="31/12/2020", unit="% ao mês")
    assert list(result.frame.value) == [4.5, 4.6]
    connector.fetch(code=4390, start="01/01/2020", end="31/12/2020")
    assert len(calls) == 1
    bad = BcbSgsConnector(DataStore(tmp_path / "bad"), lambda u, t: json.dumps(payload + [payload[0]]).encode())
    with pytest.raises(DataValidationError, match="duplicadas"):
        bad.fetch(code=4390, start="01/01/2020", end="31/12/2020")

def test_bcb_rejects_invalid_code(tmp_path):
    with pytest.raises(DataValidationError, match="positivo"):
        BcbSgsConnector(DataStore(tmp_path)).fetch(code=0, start="01/01/2020", end="31/12/2020")

def test_ipeadata_connector_uses_documented_odata_and_cache(tmp_path):
    calls = []
    metadata = {"SERCODIGO": "PRECOS12_IPCA12", "SERNOME": "IPCA", "UNINOME": "%",
                "BASNOME": "Macroeconômico"}
    values = {"value": [{"SERCODIGO": "PRECOS12_IPCA12", "VALDATA": "2020-01-01T00:00:00",
                          "VALVALOR": 4.31, "NIVNOME": "", "TERCODIGO": ""}]}
    def fake_get(url, timeout):
        calls.append(url)
        return json.dumps(metadata if "/Metadados(" in url and "/Valores" not in url else values).encode()
    connector = IpeadataConnector(DataStore(tmp_path), fake_get)
    first = connector.fetch(series_code="PRECOS12_IPCA12")
    second = connector.fetch(series_code="PRECOS12_IPCA12")
    assert first.frame.iloc[0]["value"] == 4.31 and first.provenance["name"] == "IPCA"
    assert first.provenance["served_from_cache"] is False
    assert second.provenance["served_from_cache"] is True
    assert len(calls) == 2
    assert calls[0].startswith("http://www.ipeadata.gov.br/api/odata4/Metadados(")
    assert calls[1].endswith("/Valores?$format=json")

def test_ipeadata_follows_official_odata_next_link(tmp_path):
    calls = []
    metadata = {"SERCODIGO": "X123", "SERNOME": "Série paginada"}
    first_page = {"value": [{"VALDATA": "2020-01-01T00:00:00", "VALVALOR": 1}],
                  "@odata.nextLink": "http://www.ipeadata.gov.br/api/odata4/page2"}
    second_page = {"value": [{"VALDATA": "2020-02-01T00:00:00", "VALVALOR": 2}]}
    def fake_get(url, timeout):
        calls.append(url)
        if "/Metadados(" in url and "/Valores" not in url: payload = metadata
        elif url.endswith("/Valores?$format=json"): payload = first_page
        else: payload = second_page
        return json.dumps(payload).encode()
    result = IpeadataConnector(DataStore(tmp_path), fake_get).fetch(series_code="X123")
    assert list(result.frame.value) == [1, 2]
    assert calls[-1].endswith("/page2")

def test_ipeadata_rejects_duplicate_observations(tmp_path):
    metadata = {"SERCODIGO": "X", "SERNOME": "IPCA"}
    values = {"value": [{"VALDATA": "2020-01-01T00:00:00", "VALVALOR": 1},
                         {"VALDATA": "2020-01-01T00:00:00", "VALVALOR": 2}]}
    def fake_get(url, timeout):
        return json.dumps(metadata if "/Metadados(" in url and "/Valores" not in url else values).encode()
    with pytest.raises(DataValidationError, match="duplicadas"):
        IpeadataConnector(DataStore(tmp_path), fake_get).fetch(series_code="X")

def test_ipeadata_rejects_unsafe_code(tmp_path):
    with pytest.raises(DataValidationError, match="seguros"):
        IpeadataConnector(DataStore(tmp_path)).fetch(series_code="../unsafe")
