"""Regressions for the shared acquisition application service."""
import json
import pandas as pd

from indicia.fluxo import acquire_dataset


def test_shared_flow_fetches_ibge_and_saves_csv_with_provenance(tmp_path):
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
