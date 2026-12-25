from types import SimpleNamespace
import json

import pandas as pd
import pytest

from indicia.connectors.datasus import PySUSSimConnector
from indicia.data import DataValidationError
from indicia.sources import DataStore


def fake_pysus(frame, calls):
    def sim(**kwargs):
        calls.append(kwargs)
        return frame.copy()
    return SimpleNamespace(ftp=SimpleNamespace(sim=sim), __version__="2.12.4")


def test_sim_connector_preserves_columns_and_uses_cache(tmp_path):
    original = pd.DataFrame({"DTOBITO": ["01012022"], "CAUSABAS": ["I219"], "CODMUNRES": ["120040"]})
    calls = []
    result = PySUSSimConnector(DataStore(tmp_path / ".indicia-cache"),
                              pysus_module=fake_pysus(original, calls)).fetch(uf="ac", ano=2022)
    assert result.frame.columns.tolist() == ["DTOBITO", "CAUSABAS", "CODMUNRES"]
    assert result.frame.to_dict("records") == original.to_dict("records")
    assert calls == [{"state": "AC", "year": 2022, "source": "origin",
                      "as_dataframe": True, "show_progress": False}]
    assert result.provenance["live_status"] == "não testado ao vivo"
    assert result.provenance["columns_transformed_by_indicia"] is False
    assert result.provenance["raw_microdata"] is True
    cached = PySUSSimConnector(DataStore(tmp_path / ".indicia-cache"),
                               pysus_module=fake_pysus(pd.DataFrame(), calls)).fetch(uf="AC", ano=2022)
    assert cached.provenance["served_from_cache"] is True
    assert len(calls) == 1


def test_pysus_is_imported_lazily_and_missing_dependency_is_explained(tmp_path):
    calls = []
    def missing(name):
        calls.append(name)
        raise ModuleNotFoundError(name)
    connector = PySUSSimConnector(DataStore(tmp_path), module_loader=missing)
    with pytest.raises(DataValidationError, match=r"indicia\\[datasus\\]"):
        connector.fetch(uf="AC", ano=2022)
    assert calls == ["pysus"]


@pytest.mark.parametrize("uf", ["", "XX", "BRA"])
def test_sim_connector_rejects_invalid_uf(tmp_path, uf):
    connector = PySUSSimConnector(DataStore(tmp_path), pysus_module=fake_pysus(pd.DataFrame({"a": [1]}), []))
    with pytest.raises(DataValidationError, match="UF brasileira"):
        connector.fetch(uf=uf, ano=2022)


def test_sim_connector_rejects_future_year_and_empty_result(tmp_path):
    connector = PySUSSimConnector(DataStore(tmp_path), pysus_module=fake_pysus(pd.DataFrame(), []))
    with pytest.raises(DataValidationError, match="ano válido"):
        connector.fetch(uf="AC", ano=2999)
    with pytest.raises(DataValidationError, match="não retornou registros"):
        connector.fetch(uf="AC", ano=2022)


def test_sim_cli_writes_csv_and_provenance_and_does_not_overwrite(tmp_path, capsys, monkeypatch):
    from indicia.cli import main
    import indicia.cli as cli_module
    calls = []
    frame = pd.DataFrame({"DTOBITO": ["01012022"], "CAUSABAS": ["I219"]})
    monkeypatch.setattr(cli_module, "PySUSSimConnector",
                        lambda store: PySUSSimConnector(store, pysus_module=fake_pysus(frame, calls)))
    args = ["baixar", "datasus", "sim", "--uf", "AC", "--ano", "2022", "--pasta", str(tmp_path)]
    assert main(args, input_fn=lambda _prompt: "s") == 0
    output = json.loads(capsys.readouterr().out)
    csv_path = tmp_path / "datasus_sim_AC_2022.csv"
    metadata_path = tmp_path / "datasus_sim_AC_2022.origem.json"
    assert csv_path.exists() and metadata_path.exists()
    saved = pd.read_csv(csv_path, dtype=str)
    assert saved.columns.tolist() == ["DTOBITO", "CAUSABAS"]
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["raw_microdata"] is True
    assert metadata["columns_transformed_by_indicia"] is False
    assert output["rows"] == 1
    assert main(args, input_fn=lambda _prompt: "s") == 1
    assert "Já existe arquivo de saída" in capsys.readouterr().err
    assert len(calls) == 1


def test_sim_cli_cancellation_does_not_import_pysus(tmp_path, capsys):
    from indicia.cli import main
    args = ["baixar", "datasus", "sim", "--uf", "AC", "--ano", "2022", "--pasta", str(tmp_path)]
    assert main(args, input_fn=lambda _prompt: "n") == 1
    assert "Download cancelado" in capsys.readouterr().out
    assert not (tmp_path / ".indicia-cache").exists()


def test_sim_cli_confirmation_repeats_until_only_s_or_n(tmp_path, capsys, monkeypatch):
    from indicia.cli import main
    import indicia.cli as cli_module
    calls = []
    frame = pd.DataFrame({"DTOBITO": ["01012022"]})
    monkeypatch.setattr(cli_module, "PySUSSimConnector",
                        lambda store: PySUSSimConnector(store, pysus_module=fake_pysus(frame, calls)))
    responses = iter(["sim", "x", "n"])
    args = ["baixar", "datasus", "sim", "--uf", "AC", "--ano", "2022", "--pasta", str(tmp_path)]
    assert main(args, input_fn=lambda _prompt: next(responses)) == 1
    assert "Download cancelado" in capsys.readouterr().out
    assert calls == []
