from types import SimpleNamespace
import json

import pandas as pd
import pytest

from indicia.connectors.datasus import (
    PySUSSimConnector,
    PySUSSinascConnector,
)
from indicia.data import DataValidationError
from indicia.sources import DataStore


class FakeFileBag:
    def __init__(self, paths):
        self.paths = paths


def fake_pysus(dataset_frames, calls, paths_override=None):
    def make_fetcher(dataset):
        def fetcher(state, year, *, as_dataframe=False, download=True):
            calls.append((dataset, state, year, as_dataframe, download))
            if not as_dataframe:
                paths = (
                    paths_override
                    if paths_override is not None
                    else [f"C:/pysus-cache/{'DO' if dataset == 'sim' else 'DN'}{state}{year}.parquet"]
                )
                return FakeFileBag(paths)
            return dataset_frames[dataset].copy()
        return fetcher

    return SimpleNamespace(
        ftp=SimpleNamespace(sim=make_fetcher("sim"), sinasc=make_fetcher("sinasc"))
    )


def test_sim_connector_preserves_columns_checks_exact_file_and_caches(tmp_path, monkeypatch):
    original = pd.DataFrame({"DTOBITO": ["01012022"], "CAUSABAS": ["I219"], "CODMUNRES": ["120040"]})
    calls = []
    pysus = fake_pysus({"sim": original, "sinasc": pd.DataFrame()}, calls)
    versions = []
    monkeypatch.setattr(
        "indicia.connectors.datasus.metadata.version",
        lambda name: versions.append(name) or "2.12.4",
    )

    result = PySUSSimConnector(DataStore(tmp_path / ".indicia-cache"), pysus_module=pysus).fetch(
        uf="ac", ano=2022
    )
    assert result.frame.columns.tolist() == ["DTOBITO", "CAUSABAS", "CODMUNRES"]
    assert result.frame.to_dict("records") == original.to_dict("records")
    assert calls == [
        ("sim", "AC", 2022, False, False),
        ("sim", "AC", 2022, True, True),
    ]
    assert versions == ["pysus"]
    assert result.provenance["pysus_version"] == "2.12.4"
    assert result.provenance["live_status"] == "consulta não conferida individualmente"
    assert result.provenance["columns_transformed_by_indicia"] is False
    assert result.provenance["raw_microdata"] is True
    assert "DuckLake" in result.provenance["source_description"]
    assert "ftp.datasus.gov.br" in result.provenance["origin_url"]

    def must_not_import(_name):
        raise AssertionError("PySUS não deve ser importado em um cache hit")

    cached = PySUSSimConnector(
        DataStore(tmp_path / ".indicia-cache"),
        module_loader=must_not_import,
    ).fetch(uf="AC", ano=2022)
    assert cached.provenance["served_from_cache"] is True
    assert cached.frame.to_dict("records") == original.to_dict("records")
    assert len(calls) == 2


def test_sinasc_connector_uses_exact_dn_file_and_records_provenance(tmp_path, monkeypatch):
    original = pd.DataFrame({"DTNASC": ["01012022"], "SEXO": ["1"]})
    calls = []
    pysus = fake_pysus({"sim": pd.DataFrame(), "sinasc": original}, calls)
    monkeypatch.setattr(
        "indicia.connectors.datasus.metadata.version",
        lambda name: "2.12.4",
    )

    result = PySUSSinascConnector(DataStore(tmp_path), pysus_module=pysus).fetch(
        uf="SP", ano=2022
    )
    assert result.dataset_id == "datasus_sinasc_SP_2022"
    assert result.frame.columns.tolist() == ["DTNASC", "SEXO"]
    assert calls == [
        ("sinasc", "SP", 2022, False, False),
        ("sinasc", "SP", 2022, True, True),
    ]
    assert result.provenance["accepted_pysus_file"] == "DNSP2022.parquet"
    assert result.provenance["live_status"] == "consulta não conferida individualmente"


@pytest.mark.parametrize(
    ("connector_type", "dataset", "bad_name"),
    [
        (PySUSSimConnector, "sim", "DO22OPEN.parquet"),
        (PySUSSinascConnector, "sinasc", "DN22OPEN.parquet"),
    ],
)
def test_wrong_pysus_file_is_rejected_before_dataframe_or_indicia_cache(
    tmp_path, connector_type, dataset, bad_name
):
    calls = []
    pysus = fake_pysus(
        {"sim": pd.DataFrame({"x": [1]}), "sinasc": pd.DataFrame({"x": [1]})},
        calls,
        paths_override=[f"C:/pysus-cache/{bad_name}"],
    )
    connector = connector_type(DataStore(tmp_path / ".indicia-cache"), pysus_module=pysus)
    with pytest.raises(DataValidationError, match="Arquivo recusado"):
        connector.fetch(uf="AC", ano=2022)
    assert calls == [(dataset, "AC", 2022, False, False)]
    assert not (tmp_path / ".indicia-cache" / "manifest.json").exists()


def test_multiple_pysus_files_are_rejected(tmp_path):
    calls = []
    pysus = fake_pysus(
        {"sim": pd.DataFrame({"x": [1]}), "sinasc": pd.DataFrame()},
        calls,
        paths_override=[
            "C:/pysus-cache/DOAC2022.parquet",
            "C:/pysus-cache/DO22OPEN.parquet",
        ],
    )
    with pytest.raises(DataValidationError, match="era esperado somente"):
        PySUSSimConnector(DataStore(tmp_path), pysus_module=pysus).fetch(uf="AC", ano=2022)
    assert calls == [("sim", "AC", 2022, False, False)]


def test_pysus_is_imported_lazily_and_missing_dependency_is_explained(tmp_path):
    calls = []

    def missing(name):
        calls.append(name)
        raise ModuleNotFoundError(name)

    connector = PySUSSimConnector(DataStore(tmp_path), module_loader=missing)
    with pytest.raises(DataValidationError, match=r"indicia\[datasus\]"):
        connector.fetch(uf="AC", ano=2022)
    assert calls == ["pysus"]


@pytest.mark.parametrize("uf", ["", "XX", "BRA"])
def test_sim_connector_rejects_invalid_uf(tmp_path, uf):
    connector = PySUSSimConnector(
        DataStore(tmp_path),
        pysus_module=fake_pysus({"sim": pd.DataFrame({"a": [1]}), "sinasc": pd.DataFrame()}, []),
    )
    with pytest.raises(DataValidationError, match="UF brasileira"):
        connector.fetch(uf=uf, ano=2022)


@pytest.mark.parametrize(
    ("connector_type", "minimum"),
    [(PySUSSimConnector, 1979), (PySUSSinascConnector, 1994)],
)
def test_connectors_reject_invalid_years(tmp_path, connector_type, minimum):
    connector = connector_type(DataStore(tmp_path), pysus_module=SimpleNamespace())
    with pytest.raises(DataValidationError, match="ano válido"):
        connector.fetch(uf="AC", ano=minimum - 1)
    with pytest.raises(DataValidationError, match="ano válido"):
        connector.fetch(uf="AC", ano=2999)


def test_sim_cli_writes_csv_provenance_and_refuses_overwrite(tmp_path, capsys, monkeypatch):
    from indicia.cli import main
    import indicia.fluxo as fluxo_module

    calls = []
    frame = pd.DataFrame({"DTOBITO": ["01012022"], "CAUSABAS": ["I219"]})
    pysus = fake_pysus({"sim": frame, "sinasc": pd.DataFrame()}, calls)
    monkeypatch.setattr(
        fluxo_module, "PySUSSimConnector",
        lambda store: PySUSSimConnector(store, pysus_module=pysus),
    )
    monkeypatch.setattr("indicia.connectors.datasus.metadata.version", lambda name: "2.12.4")
    args = ["baixar", "datasus", "sim", "--uf", "AC", "--ano", "2022", "--pasta", str(tmp_path)]
    assert main(args, input_fn=lambda _prompt: "sim") == 0
    captured = capsys.readouterr()
    assert "microdados" in captured.out.lower()
    csv_path = tmp_path / "datasus_sim_AC_2022.csv"
    metadata_path = tmp_path / "datasus_sim_AC_2022.origem.json"
    assert csv_path.exists() and metadata_path.exists()
    saved = pd.read_csv(csv_path, dtype=str)
    assert saved.columns.tolist() == ["DTOBITO", "CAUSABAS"]
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["raw_microdata"] is True
    assert metadata["columns_transformed_by_indicia"] is False
    assert metadata["pysus_version"] == "2.12.4"
    assert "DuckLake" in metadata["source_description"]
    assert main(args, input_fn=lambda _prompt: "s") == 1
    assert "Já existe arquivo de saída" in capsys.readouterr().err
    assert len(calls) == 2


def test_sinasc_cli_command_saves_expected_dataset(tmp_path, capsys, monkeypatch):
    from indicia.cli import main
    import indicia.fluxo as fluxo_module

    calls = []
    frame = pd.DataFrame({"DTNASC": ["01012022"]})
    pysus = fake_pysus({"sim": pd.DataFrame(), "sinasc": frame}, calls)
    monkeypatch.setattr(
        fluxo_module, "PySUSSinascConnector",
        lambda store: PySUSSinascConnector(store, pysus_module=pysus),
    )
    monkeypatch.setattr("indicia.connectors.datasus.metadata.version", lambda name: "2.12.4")
    args = ["baixar", "datasus", "sinasc", "--uf", "AC", "--ano", "2022", "--pasta", str(tmp_path)]
    assert main(args, input_fn=lambda _prompt: "s") == 0
    capsys.readouterr()
    assert (tmp_path / "datasus_sinasc_AC_2022.csv").exists()
    assert (tmp_path / "datasus_sinasc_AC_2022.origem.json").exists()
    assert calls == [("sinasc", "AC", 2022, False, False), ("sinasc", "AC", 2022, True, True)]


@pytest.mark.parametrize("answer", ["n", "não", "nao", "sair"])
def test_datasus_cli_cancel_aliases_do_not_import_pysus(tmp_path, capsys, answer):
    from indicia.cli import main

    args = ["baixar", "datasus", "sim", "--uf", "AC", "--ano", "2022", "--pasta", str(tmp_path)]
    assert main(args, input_fn=lambda _prompt: answer) == 1
    assert "Operação" in capsys.readouterr().out
    assert not (tmp_path / ".indicia-cache").exists()


def test_datasus_cli_reprompts_invalid_confirmation(tmp_path, capsys):
    from indicia.cli import main

    answers = iter(["maybe", "x", "não"])
    args = ["baixar", "datasus", "sim", "--uf", "AC", "--ano", "2022", "--pasta", str(tmp_path)]
    assert main(args, input_fn=lambda _prompt: next(answers)) == 1
    assert "Resposta inválida" in capsys.readouterr().out
    assert not (tmp_path / ".indicia-cache").exists()


def test_generic_cli_confirmation_accepts_aliases_and_sair(tmp_path, capsys):
    from indicia.cli import main

    calls = []
    args = ["baixar", "bcb", "--codigo", "4390", "--inicio", "01/01/2020",
            "--fim", "31/12/2020", "--pasta", str(tmp_path)]
    answers = iter(["x", "sair"])
    assert main(args, http_get=lambda url, timeout: calls.append(url),
                input_fn=lambda _prompt: next(answers)) == 1
    assert "Resposta inválida" in capsys.readouterr().out
    assert calls == []


@pytest.mark.parametrize("answer", ["n", "não", "nao", "sair"])
def test_generic_cli_confirmation_accepts_all_negative_aliases(tmp_path, capsys, answer):
    from indicia.cli import main

    calls = []
    args = ["baixar", "bcb", "--codigo", "4390", "--inicio", "01/01/2020",
            "--fim", "31/12/2020", "--pasta", str(tmp_path)]
    assert main(args, http_get=lambda url, timeout: calls.append(url),
                input_fn=lambda _prompt: answer) == 1
    assert calls == []
    assert "Operação" in capsys.readouterr().out
