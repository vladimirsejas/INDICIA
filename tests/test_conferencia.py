import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd

from indicia.cli import main
from indicia.conferencia import conferir, explicar
from indicia.connectors.base import ConnectorResult
from indicia.fluxo import save_connector_result


def _baixado(pasta: Path):
    resultado = ConnectorResult(
        "exemplo_sintetico", "Teste", "https://example.invalid", {},
        pd.DataFrame({"municipality_code": ["0012345"], "valor": [1]}), {},
    )
    recibo = save_connector_result(resultado, pasta)
    return Path(recibo["csv"]), Path(recibo["provenance"])


def _zip(destino: Path, *arquivos: Path):
    with ZipFile(destino, "w") as pacote:
        for arquivo in arquivos:
            pacote.write(arquivo, arcname=arquivo.name)
    return destino


def _situacoes(caminho):
    return [r.situacao for r in conferir(caminho)]


def test_download_intacto_e_igual_no_csv_e_no_zip(tmp_path):
    csv, origem = _baixado(tmp_path)
    assert _situacoes(csv) == ["igual"]
    assert _situacoes(_zip(tmp_path / "d.zip", csv, origem)) == ["igual"]


def test_um_byte_alterado_e_percebido(tmp_path):
    csv, origem = _baixado(tmp_path)
    csv.write_bytes(csv.read_bytes().replace(b"0012345", b"0012346"))
    assert _situacoes(csv) == ["alterado"]
    assert _situacoes(_zip(tmp_path / "d.zip", csv, origem)) == ["alterado"]


def test_partes_ausentes_ou_estragadas(tmp_path):
    csv, origem = _baixado(tmp_path)
    assert _situacoes(_zip(tmp_path / "a.zip", csv)) == ["sem_comprovante"]
    assert _situacoes(_zip(tmp_path / "b.zip", origem)) == ["sem_tabela"]
    for ruim in ["nao e json", "[]", json.dumps({"csv_sha256": 5})]:
        origem.write_text(ruim, encoding="utf-8")
        assert _situacoes(csv) == ["comprovante_invalido"]
    origem.unlink()
    assert _situacoes(csv) == ["sem_comprovante"]
    falso = tmp_path / "falso.zip"
    falso.write_bytes(b"nada")
    assert _situacoes(falso) == ["ilegivel"]
    assert _situacoes(tmp_path / "sumiu.csv") == ["ilegivel"]
    assert "Nenhum arquivo" in explicar([])


def test_enviar_tabela_e_comprovante_juntos_responde_uma_vez(tmp_path):
    csv, origem = _baixado(tmp_path)
    assert explicar([csv, origem]).count("está igual") == 1


def test_comando_conferir(tmp_path, capsys):
    csv, _ = _baixado(tmp_path)
    assert main(["conferir", str(csv)]) == 0
    csv.write_text("x\n", encoding="utf-8")
    assert main(["conferir", str(csv)]) == 1
    assert "foi alterado" in capsys.readouterr().out
