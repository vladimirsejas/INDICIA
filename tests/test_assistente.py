from datetime import datetime, timedelta

from indicia.acquisition import AcquisitionError
from indicia.assistente import assistente
from indicia.catalog import default_catalog, group_catalog_by_theme


def test_ipcag12_is_live_tested_with_563_rows_in_catalog():
    record = next(item for item in default_catalog() if item.dataset_id == "ipea_precos12_ipcag12")
    assert record.live_tested is True
    assert record.acquisition_date == "24/12/2026"
    assert "563 linhas de dados" in record.description


def test_assistente_downloads_selected_ipea_series_without_network(tmp_path):
    responses = iter(["3", "PRECOS12_IPCAG12", "1", "s", "sair"])
    messages = []
    calls = []

    def fake_get(url, timeout):
        calls.append(url)
        if "/Metadados(" in url and "/Valores" not in url:
            payload = b'{"SERCODIGO":"PRECOS12_IPCAG12","SERNOME":"IPCA geral - taxa mensal","UNINOME":"%"}'
        else:
            start = datetime(1980, 1, 1)
            values = [
                {"VALDATA": (start + timedelta(days=index)).isoformat(), "VALVALOR": index / 100}
                for index in range(563)
            ]
            import json
            payload = json.dumps({"value": values}).encode("utf-8")
        return payload

    assistente(
        input_fn=lambda _prompt: next(responses),
        output_fn=messages.append,
        pasta=tmp_path,
        http_get=fake_get,
    )

    saved = tmp_path / "ipeadata_PRECOS12_IPCAG12.csv"
    assert saved.exists()
    assert len(saved.read_text(encoding="utf-8").splitlines()) == 564
    assert len(calls) == 2
    assert any(str(saved.resolve()) in message for message in messages)
    assert "Linhas: 563" in messages
    assert messages[-1] == "Assistente encerrado."


def test_assistente_repeats_invalid_choice_and_respects_negative_confirmation(tmp_path):
    responses = iter(["9", "3", "IPCA", "x", "1", "n", "sair"])
    messages = []
    calls = []

    assistente(
        input_fn=lambda _prompt: next(responses),
        output_fn=messages.append,
        pasta=tmp_path,
        http_get=lambda url, timeout: calls.append(url),
    )

    assert any("Opção inválida" in message for message in messages)
    assert any("Download cancelado" in message for message in messages)
    assert calls == []
    assert not list(tmp_path.glob("*.csv"))


def test_assistente_shows_network_error_without_traceback(tmp_path):
    responses = iter(["3", "PRECOS12_IPCAG12", "1", "s", "sair"])
    messages = []

    def failing_get(url, timeout):
        raise AcquisitionError("Falha de rede simulada.")

    assistente(
        input_fn=lambda _prompt: next(responses),
        output_fn=messages.append,
        pasta=tmp_path,
        http_get=failing_get,
    )

    assert "Falha de rede simulada." in messages
    assert all("Traceback" not in message for message in messages)
    assert not list(tmp_path.glob("*.csv"))



def test_catalog_groups_only_populated_themes_and_excludes_datasus():
    records = default_catalog()
    grouped = group_catalog_by_theme(records)

    assert list(grouped) == ["Saúde", "População", "Economia"]
    assert all(record.theme for record in records)
    assert all(record.theme == "População" for record in grouped["População"])
    assert all(record.theme == "Economia" for record in grouped["Economia"])
    assert any(record.dataset_id == "datasus_sim_uf_ano" and record.theme == "Saúde" and not record.live_tested for record in records)
    assert "Saúde" in grouped


def test_assistente_displays_only_themes_with_catalog_items():
    responses = iter(["sair"])
    messages = []

    assistente(input_fn=lambda _prompt: next(responses), output_fn=messages.append)

    assert "1. Saúde" in messages
    assert "2. População" in messages
    assert "3. Economia" in messages
    assert any("Saúde" in message for message in messages)



def test_assistente_searches_entire_catalog_from_theme_prompt_without_network():
    responses = iter(["selic", "1", "n", "sair"])
    messages = []
    network_calls = []

    assistente(
        input_fn=lambda _prompt: next(responses),
        output_fn=messages.append,
        http_get=lambda url, timeout: network_calls.append(url),
    )

    assert any("no catálogo inteiro" in message for message in messages)
    assert any("Taxa de juros Selic acumulada no mês" in message for message in messages)
    assert any(message.startswith("1. Taxa de juros Selic") for message in messages)
    assert "Download cancelado." in messages
    assert messages[-1] == "Assistente encerrado."
    assert network_calls == []


def test_assistente_retries_global_search_when_no_match_is_found():
    responses = iter(["termo-inexistente-xyz", "selic", "1", "n", "sair"])
    messages = []

    assistente(
        input_fn=lambda _prompt: next(responses),
        output_fn=messages.append,
    )

    assert any("Nenhum resultado encontrado" in message for message in messages)
    assert any("Taxa de juros Selic acumulada no mês" in message for message in messages)



def test_assistente_confirmation_accepts_only_s_or_n_and_reprompts(tmp_path):
    responses = iter(["1", "SIM", "1", "sim", "x", "n", "sair"])
    messages = []

    assistente(
        input_fn=lambda _prompt: next(responses),
        output_fn=messages.append,
        pasta=tmp_path,
    )

    invalid = [message for message in messages if "Resposta inválida" in message]
    assert len(invalid) == 2
    assert "Download cancelado." in messages
    assert messages[-1] == "Assistente encerrado."
    assert not list(tmp_path.glob("*.csv"))
