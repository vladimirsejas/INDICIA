"""Uma resposta estragada da fonte não pode ficar no cache."""
import json

import pytest

from indicia.connectors.bcb import BcbSgsConnector
from indicia.connectors.ipea import IpeadataConnector
from indicia.data import DataValidationError
from indicia.sources import DataStore, SidraQuery, fetch_sidra

QUERY = SidraQuery(table="4709", variable="93", period="2022")
SIDRA_BOA = json.dumps([
    {"NC": "Nível", "D1C": "Município (Código)", "D2C": "Variável (Código)", "V": "Valor"},
    {"NC": "6", "D1C": "3543907", "D2C": "93", "V": "10"},
]).encode()
RUINS = [b"<html>manutencao</html>", b"[]"]


def _fonte(*respostas):
    fila = list(respostas)
    return lambda url, timeout: fila.pop(0)


@pytest.mark.parametrize("ruim", RUINS)
def test_sidra_tenta_de_novo_depois_de_resposta_ruim(tmp_path, ruim):
    http = _fonte(ruim, SIDRA_BOA)
    with pytest.raises(DataValidationError, match="Nada foi guardado"):
        fetch_sidra(QUERY, DataStore(tmp_path), value_column="populacao", http_get=http)
    frame, _ = fetch_sidra(QUERY, DataStore(tmp_path), value_column="populacao", http_get=http)
    assert len(frame) == 1


def test_cache_estragado_por_versao_antiga_e_baixado_de_novo(tmp_path):
    store = DataStore(tmp_path)
    store.get("sidra_4709_93", url=QUERY.url, params=QUERY.params(), fetcher=lambda: b"<html>")
    frame, meta = fetch_sidra(QUERY, store, value_column="populacao", http_get=_fonte(SIDRA_BOA))
    assert len(frame) == 1
    assert meta["served_from_cache"] is False


@pytest.mark.parametrize("ruim", RUINS)
def test_banco_central_tenta_de_novo(tmp_path, ruim):
    boa = json.dumps([{"data": "01/01/2024", "valor": "0.9"}]).encode()
    conector = BcbSgsConnector(DataStore(tmp_path), http_get=_fonte(ruim, boa))
    with pytest.raises(DataValidationError, match="Nada foi guardado"):
        conector.fetch(code=4390, start="01/01/2024", end="31/12/2024")
    assert len(conector.fetch(code=4390, start="01/01/2024", end="31/12/2024").frame) == 1


def test_ipea_tenta_de_novo_quando_os_metadados_vem_vazios(tmp_path):
    meta = json.dumps({"value": [{"SERCODIGO": "X", "SERNOME": "IPCA"}]}).encode()
    valores = json.dumps({"value": [{"VALDATA": "2024-01-01T00:00:00-03:00", "VALVALOR": 1}]}).encode()
    conector = IpeadataConnector(DataStore(tmp_path), http_get=_fonte(b'{"value": []}', meta, valores))
    with pytest.raises(DataValidationError, match="Nada foi guardado"):
        conector.fetch(series_code="X")
    assert len(conector.fetch(series_code="X").frame) == 1
