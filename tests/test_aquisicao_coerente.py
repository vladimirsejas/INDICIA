"""Formato único de proveniência, capacidades e cache com execuções simultâneas (Fase 4)."""
import threading
import time

from indicia.acquisition import DownloadReceipt
from indicia.connectors import (BcbSgsConnector, ConnectorResult, IpeadataConnector,
                                SidraConnector)
from indicia.connectors.base import PROVENANCE_FIELDS
from indicia.connectors.datasus import PySUSSimConnector
from indicia.sources import DataStore


def test_conector_e_download_generico_tem_o_mesmo_formato():
    conector = ConnectorResult("d", "IBGE", "u", {}, None, {"file_sha256": "x"}).standard()
    generico = DownloadReceipt("d", "u", "a", 1, "x", "2026-12-25", None).standard()
    assert set(conector) == set(generico) == set(PROVENANCE_FIELDS)
    assert conector["file_sha256"] == generico["file_sha256"] == "x"


def test_cada_conector_declara_o_que_faz():
    for conector in (SidraConnector, BcbSgsConnector, IpeadataConnector, PySUSSimConnector):
        assert conector.capabilities.provider and conector.capabilities.parameters


def test_duas_consultas_iguais_ao_mesmo_tempo_baixam_uma_vez(tmp_path):
    chamadas, resultados = [], []

    def baixar():
        chamadas.append(1)
        time.sleep(0.3)
        return b"[1]"

    def pedir():
        resultados.append(DataStore(tmp_path).get("s", url="u", params={}, fetcher=baixar))

    linhas = [threading.Thread(target=pedir) for _ in range(4)]
    for linha in linhas:
        linha.start()
    for linha in linhas:
        linha.join(10)
    assert len(chamadas) == 1 and len(resultados) == 4
    assert {r.sha256 for r in resultados} == {resultados[0].sha256}


def test_falha_no_download_libera_a_trava(tmp_path):
    loja = DataStore(tmp_path)

    def quebrar():
        raise OSError("sem rede")

    for _ in range(2):
        try:
            loja.get("s", url="u", params={}, fetcher=quebrar)
        except OSError:
            pass
    assert loja.get("s", url="u", params={}, fetcher=lambda: b"[1]").from_cache is False
