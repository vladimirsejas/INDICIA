"""Regressions for the shared acquisition application service."""
import hashlib
import json

import pandas as pd


def test_shared_flow_fetches_ibge_and_saves_csv_with_provenance(tmp_path):
    from indicia.fluxo import acquire_dataset

    payload = [
        {"NC": "Nível Territorial (Código)", "D1C": "Município (Código)",
         "D1N": "Município", "D2C": "Variável (Código)", "V": "Valor"},
        {"NC": "6", "D1C": "3550308", "D1N": "São Paulo", "D2C": "93", "V": "100"},
    ]
    receipt = acquire_dataset(
        "ibge", tmp_path,
        http_get=lambda _url, _timeout: json.dumps(payload, ensure_ascii=False).encode(),
        table="4709", variable="93", period="2022", value_column="populacao",
    )
    assert receipt["rows"] == 1
    frame = pd.read_csv(receipt["csv"], dtype={"municipality_code": str})
    assert frame.loc[0, "municipality_code"] == "3550308"
    with open(receipt["provenance"], encoding="utf-8") as stream:
        metadata = json.load(stream)
    assert metadata["csv_sha256"] == receipt["csv_sha256"]
    assert metadata["source_id"] == "ibge_sidra_4709_93_2022"


def test_assistant_uses_flow_without_calling_cli_main(tmp_path, monkeypatch):
    import indicia.cli as cli_module
    import indicia.assistente as assistant_module

    called = {}

    def fake_acquire(provider, folder, **parameters):
        called.update(provider=provider, folder=folder, parameters=parameters)
        return {
            "csv": str(tmp_path / "sample.csv"),
            "provenance": str(tmp_path / "sample.origem.json"),
            "csv_sha256": "a" * 64,
            "rows": 1,
        }

    monkeypatch.setattr(assistant_module, "acquire_dataset", fake_acquire)
    monkeypatch.setattr(cli_module, "main", lambda *_args, **_kwargs: (_ for _ in ()).throw(
        AssertionError("assistant must not call cli.main")
    ))
    receipt, already, error = assistant_module._baixar(
        ["baixar", "ibge", "--tabela", "4709", "--variavel", "93",
         "--periodo", "2022", "--coluna", "populacao", "--pasta", str(tmp_path)],
        None,
    )
    assert receipt["rows"] == 1 and not already and error is None
    assert called["provider"] == "ibge"
    assert called["parameters"]["table"] == "4709"


def _sample_result():
    from types import SimpleNamespace

    return SimpleNamespace(
        dataset_id="sample_dataset",
        institution="Fonte de teste",
        source_url="https://example.org/data.csv",
        parameters={"year": 2022},
        frame=pd.DataFrame({"value": [1, 2]}),
        provenance={"acquisition_date_utc": "2026-12-25T00:00:00+00:00"},
    )


def test_save_connector_result_rolls_back_csv_when_provenance_publish_fails(
    tmp_path, monkeypatch
):
    import pytest
    import indicia.fluxo as fluxo
    from indicia.acquisition import AcquisitionError

    original_publish = fluxo._publish_no_replace
    calls = 0

    def fail_second_publish(source, destination):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("simulated provenance publication failure")
        return original_publish(source, destination)

    monkeypatch.setattr(fluxo, "_publish_no_replace", fail_second_publish)
    with pytest.raises(AcquisitionError, match="publicar o CSV"):
        fluxo.save_connector_result(_sample_result(), tmp_path)

    assert not (tmp_path / "sample_dataset.csv").exists()
    assert not (tmp_path / "sample_dataset.origem.json").exists()
    assert not list(tmp_path.glob("*.part"))
    assert not list(tmp_path.glob(".*.part"))


def test_save_connector_result_refuses_racing_existing_destination(tmp_path, monkeypatch):
    import pytest
    import indicia.fluxo as fluxo
    from indicia.acquisition import AcquisitionError
    from pathlib import Path

    def create_conflict(source, destination):
        Path(destination).write_text("created by another process", encoding="utf-8")
        raise FileExistsError(str(destination))

    monkeypatch.setattr(fluxo.os, "link", create_conflict)
    with pytest.raises(AcquisitionError, match="Já existe arquivo de saída"):
        fluxo.save_connector_result(_sample_result(), tmp_path)

    assert (tmp_path / "sample_dataset.csv").read_text(encoding="utf-8") == (
        "created by another process"
    )
    assert not (tmp_path / "sample_dataset.origem.json").exists()
    assert not list(tmp_path.glob(".*.part"))


def test_save_connector_result_falls_back_when_hard_links_are_unsupported(
    tmp_path, monkeypatch
):
    import indicia.fluxo as fluxo

    def unsupported_link(_source, _destination):
        raise OSError("Operation not supported")

    monkeypatch.setattr(fluxo.os, "link", unsupported_link)
    receipt = fluxo.save_connector_result(_sample_result(), tmp_path)

    csv_path = tmp_path / "sample_dataset.csv"
    metadata_path = tmp_path / "sample_dataset.origem.json"
    assert csv_path.exists()
    assert metadata_path.exists()
    assert pd.read_csv(csv_path)["value"].tolist() == [1, 2]
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["csv_sha256"] == hashlib.sha256(csv_path.read_bytes()).hexdigest()
    assert receipt["csv_sha256"] == metadata["csv_sha256"]
    assert not list(tmp_path.glob(".*.part"))
