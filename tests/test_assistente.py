from datetime import datetime, timedelta

import pytest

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
    assert any(record.dataset_id == "datasus_sinasc_uf_ano" and record.theme == "Saúde" and not record.live_tested for record in records)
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



def test_assistente_confirmation_reprompts_and_accepts_nao(tmp_path):
    responses = iter(["3", "PRECOS12_IPCAG12", "1", "maybe", "x", "não", "sair"])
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


def test_assistente_datasus_asks_and_uses_selected_uf_and_year(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import pandas as pd
    import indicia.fluxo as fluxo_module
    from indicia.connectors.datasus import PySUSSimConnector

    calls = []
    frame = pd.DataFrame({"DTOBITO": ["01012021"]})

    class FileBag:
        paths = ["C:/pysus-cache/DOSP2021.parquet"]

    def sim(state, year, *, as_dataframe=False, download=True):
        calls.append((state, year, as_dataframe, download))
        return FileBag() if not as_dataframe else frame.copy()

    fake_pysus = SimpleNamespace(ftp=SimpleNamespace(sim=sim))
    monkeypatch.setattr(
        fluxo_module, "PySUSSimConnector",
        lambda store: PySUSSimConnector(store, pysus_module=fake_pysus),
    )
    monkeypatch.setattr(
        "indicia.connectors.datasus.metadata.version",
        lambda name: "2.12.4",
    )

    responses = iter(["1", "mortalidade", "1", "SP", "2021", "sim", "sair"])
    messages = []
    assistente(
        input_fn=lambda _prompt: next(responses),
        output_fn=messages.append,
        pasta=tmp_path,
    )

    assert calls == [("SP", 2021, False, False), ("SP", 2021, True, True)]
    assert any("Estado: SP | Ano: 2021" in message for message in messages)
    assert any("microdados" in message.lower() for message in messages)
    assert (tmp_path / "datasus_sim_SP_2021.csv").exists()
    assert messages[-1] == "Assistente encerrado."


def test_assistente_datasus_reprompts_invalid_uf_and_year_and_supports_voltar():
    responses = iter(["1", "mortalidade", "1", "XX", "SP", "1900", "2021", "voltar", "sair"])
    messages = []
    assistente(input_fn=lambda _prompt: next(responses), output_fn=messages.append)

    assert any("UF brasileira válida" in message for message in messages)
    assert any("ano válido" in message for message in messages)
    assert any("Voltando à seleção" in message for message in messages)
    assert messages[-1] == "Assistente encerrado."


def test_assistente_sinasc_asks_and_uses_selected_uf_and_year(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import pandas as pd
    import indicia.fluxo as fluxo_module
    from indicia.connectors.datasus import PySUSSinascConnector

    calls = []
    frame = pd.DataFrame({"DTNASC": ["01012020"]})

    class FileBag:
        paths = ["C:/pysus-cache/DNRJ2020.parquet"]

    def sinasc(state, year, *, as_dataframe=False, download=True):
        calls.append((state, year, as_dataframe, download))
        return FileBag() if not as_dataframe else frame.copy()

    fake_pysus = SimpleNamespace(ftp=SimpleNamespace(sinasc=sinasc))
    monkeypatch.setattr(
        fluxo_module, "PySUSSinascConnector",
        lambda store: PySUSSinascConnector(store, pysus_module=fake_pysus),
    )
    monkeypatch.setattr(
        "indicia.connectors.datasus.metadata.version",
        lambda name: "2.12.4",
    )

    responses = iter(["1", "nascidos vivos", "1", "RJ", "2020", "s", "sair"])
    messages = []
    assistente(
        input_fn=lambda _prompt: next(responses),
        output_fn=messages.append,
        pasta=tmp_path,
    )

    assert calls == [("RJ", 2020, False, False), ("RJ", 2020, True, True)]
    assert any("SINASC | Estado: RJ | Ano: 2020" in message for message in messages)
    assert (tmp_path / "datasus_sinasc_RJ_2020.csv").exists()
    assert messages[-1] == "Assistente encerrado."


def test_assistente_lists_theme_options_and_accepts_the_number_directly():
    responses = iter(["1", "7", "2", "sair"])
    saida = []
    assistente(input_fn=lambda _prompt: next(responses), output_fn=saida.append)

    texto = "\n".join(saida)
    assert "1. Mortes (óbitos), por estado e ano (SIM)" in texto
    assert "2. Nascimentos, por estado e ano (SINASC)" in texto
    assert "Não existe essa opção" in texto


def test_assistente_does_not_search_when_s_is_typed_at_theme_menu():
    responses = iter(["s", "sair"])
    saida = []
    assistente(input_fn=lambda _prompt: next(responses), output_fn=saida.append)

    texto = "\n".join(saida)
    assert "Aqui é para escolher o tema" in texto
    assert "Resultados no catálogo inteiro" not in texto


def test_assistente_uses_plain_names_for_every_theme():
    responses = iter(["2", "voltar", "3", "voltar", "sair"])
    saida = []
    assistente(input_fn=lambda _prompt: next(responses), output_fn=saida.append)

    texto = "\n".join(saida)
    assert "Quantas pessoas moram em cada cidade" in texto
    assert "Juros Selic, mês a mês" in texto
    assert "SIDRA" not in texto


def test_assistente_finds_city_by_name_without_code(tmp_path):
    import json

    payload = json.dumps([
        {"NC": "Nível Territorial (Código)", "V": "Valor", "D1C": "Município (Código)",
         "D1N": "Município", "D2C": "Variável (Código)"},
        {"NC": "6", "V": "1139047", "D1C": "3509502", "D1N": "Campinas - SP", "D2C": "93"},
        {"NC": "6", "V": "5000", "D1C": "4204103", "D1N": "Campo Alegre - SC", "D2C": "93"},
        {"NC": "6", "V": "200000", "D1C": "3543907", "D1N": "Rio Claro (SP)", "D2C": "93"},
    ]).encode("utf-8")
    responses = iter(["2", "1", "s", "campinas", "rio claro", "xyz", "", "sair"])
    saida = []
    assistente(
        input_fn=lambda _prompt: next(responses),
        output_fn=saida.append,
        pasta=tmp_path,
        http_get=lambda url, timeout: payload,
    )

    assert "Campinas - SP: 1.139.047 moradores" in saida
    assert "Rio Claro (SP): 200.000 moradores" in saida
    assert any("Não achei essa cidade" in message for message in saida)
    assert any("não precisa" in message for message in saida)


def test_assistente_accepts_state_name_and_every_question_gives_example():
    perguntas = []
    responses = iter(["1", "1", "são paulo", "voltar", "sair"])
    saida = []

    def responder(pergunta):
        perguntas.append(pergunta)
        return next(responses)

    assistente(input_fn=responder, output_fn=saida.append)

    assert any("De qual ano?" in pergunta for pergunta in perguntas)
    assert any("por exemplo SP ou São Paulo" in pergunta for pergunta in perguntas)


def test_assistente_understands_everyday_words_without_network():
    for respostas, esperado in (
        (["mortes", "voltar", "sair"], "datasus"),
        (["saúde", "bebes", "voltar", "sair"], "SINASC"),
        (["quantas pessoas", "voltar", "sair"], "população"),
        (["?", "sair"], "Escreva 1 para Saúde"),
    ):
        fila = iter(respostas)
        saida = []
        assistente(input_fn=lambda _prompt: next(fila), output_fn=saida.append)
        assert esperado.casefold() in "\n".join(saida).casefold(), respostas


def test_assistente_counts_deaths_in_a_city_and_reuses_existing_file(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace
    import pandas as pd
    import indicia.fluxo as fluxo_module
    from indicia.connectors.datasus import PySUSSimConnector

    frame = pd.DataFrame({"CODMUNRES": ["350950", "350950", "354390"]})

    class FileBag:
        paths = ["C:/pysus-cache/DOSP2021.parquet"]

    def sim(state, year, *, as_dataframe=False, download=True):
        return frame.copy() if as_dataframe else FileBag()

    monkeypatch.setattr(
        fluxo_module, "PySUSSimConnector",
        lambda store: PySUSSimConnector(store, pysus_module=SimpleNamespace(
            ftp=SimpleNamespace(sim=sim))),
    )
    monkeypatch.setattr("indicia.connectors.datasus.metadata.version", lambda name: "2.12.4")
    payload = json.dumps([
        {"NC": "Nível", "V": "Valor", "D1C": "Município (Código)", "D1N": "Município",
         "D2C": "Variável (Código)"},
        {"NC": "6", "V": "1139047", "D1C": "3509502", "D1N": "Campinas - SP", "D2C": "93"},
    ]).encode("utf-8")
    fila = iter(["1", "1", "SP", "2021", "s", "n", "campinas", "",
                 "1", "1", "SP", "2021", "s", "n", "", "sair"])
    saida = []
    assistente(input_fn=lambda _prompt: next(fila), output_fn=saida.append,
               pasta=tmp_path, http_get=lambda url, timeout: payload)

    assert "Campinas - SP: 2 mortes de moradores em 2021" in saida
    assert any("já tinha baixado" in message for message in saida)
    assert saida[-1] == "Assistente encerrado."


def test_assistente_accepts_numbers_and_yes_written_like_people_write():
    from indicia.assistente import _numero, _sigla_do_estado

    for escrito in ("um", "1.", "opção 1", "1)"):
        assert _numero(escrito) == "1", escrito
    assert _sigla_do_estado("São Paulo capital") == "SP"
    assert _sigla_do_estado("Mato Grosso do Sul") == "MS"
    assert _sigla_do_estado("Paraíba") == "PB"

    fila = iter(["dois", "um", "não quero", "sair"])
    saida = []
    assistente(input_fn=lambda _prompt: next(fila), output_fn=saida.append)
    assert "Download cancelado." in saida


def test_assistente_entenda_seus_dados_sim_creates_report_and_keeps_csv(tmp_path, monkeypatch):
    import hashlib
    import json
    import indicia.assistente as assistant_module

    csv_path = tmp_path / "datasus_sim_AC_2022.csv"
    csv_path.write_text(
        "DTOBITO,SEXO,RACACOR,IDADE\n01012022,M,1,34\n02012022,X,8,\n",
        encoding="utf-8",
    )
    metadata_path = tmp_path / "datasus_sim_AC_2022.origem.json"
    metadata_path.write_text(json.dumps({
        "institution": "DATASUS SIM",
        "source_url": "https://example.invalid/source",
        "parameters": {"uf": "AC", "ano": 2022},
    }), encoding="utf-8")
    original_hash = hashlib.sha256(csv_path.read_bytes()).hexdigest()

    monkeypatch.setattr(
        assistant_module,
        "_baixar",
        lambda *args, **kwargs: ({
            "csv": str(csv_path), "provenance": str(metadata_path), "rows": 2
        }, False, None),
    )
    responses = iter(["1", "mortalidade", "1", "AC", "2022", "s", "o que é isso?", "não quero sair, quero sim", "n", "sair"])
    messages = []
    assistant_module.assistente(
        input_fn=lambda _prompt: next(responses),
        output_fn=messages.append,
        pasta=tmp_path,
    )

    report = tmp_path / "datasus_sim_AC_2022.entenda.txt"
    assert report.exists()
    assert any("Entenda seus dados do SIM: 2 linhas e 4 colunas" in message for message in messages)
    assert any("Explicação completa salva em texto" in message for message in messages)
    assert hashlib.sha256(csv_path.read_bytes()).hexdigest() == original_hash


@pytest.mark.parametrize(
    "responses, expected",
    [
        (["o que é isso?", "s"], "sim"),
        (["não quero sair, quero sim"], "sim"),
        (["pode ser"], "sim"),
        (["agora não"], "nao"),
        (["sair"], "sair"),
        (["", "n"], "nao"),
        (["não sei", "n"], "nao"),
    ],
)
def test_entenda_sim_interprets_real_world_answers_without_reversing_them(
    responses, expected
):
    from indicia.assistente import _perguntar_entenda_sim

    queue = iter(responses)
    messages = []
    answer = _perguntar_entenda_sim(
        input_fn=lambda _prompt: next(queue),
        output_fn=messages.append,
    )
    assert answer == expected
    if responses[0] in {"o que é isso?", "", "não sei"}:
        assert messages
    if responses[0] == "não sei":
        assert any("Se escrever s" in message and "Se escrever n" in message for message in messages)


def test_explanation_failure_keeps_city_count_flow(tmp_path, monkeypatch):
    import indicia.assistente as assistant_module

    csv_path = tmp_path / "datasus_sim_AC_2022.csv"
    csv_path.write_text("SEXO\n1\n", encoding="utf-8")
    metadata_path = tmp_path / "datasus_sim_AC_2022.origem.json"
    metadata_path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(
        assistant_module, "_baixar",
        lambda *args, **kwargs: ({"csv": str(csv_path), "provenance": str(metadata_path), "rows": 1}, False, None),
    )
    counted = []
    monkeypatch.setattr(
        assistant_module, "_contar_na_cidade",
        lambda *args, **kwargs: counted.append(True),
    )
    monkeypatch.setattr(
        assistant_module, "explain_sim_csv",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("erro simulado")),
    )
    responses = iter(["1", "mortalidade", "1", "AC", "2022", "s", "o que é isso?", "não quero sair, quero sim", "s"])
    messages = []
    delivered = []
    assistant_module.assistente(
        input_fn=lambda _prompt: next(responses),
        output_fn=messages.append,
        pasta=tmp_path,
        entregar=delivered.append,
    )
    assert counted
    assert any("Não consegui explicar esta planilha agora" in message for message in messages)
    assert any("Vou continuar para a contagem por cidade" in message for message in messages)
    assert delivered == [[csv_path, metadata_path, tmp_path / "datasus_sim_AC_2022.perfil.txt",
                          tmp_path / "datasus_sim_AC_2022.csv.historico.json"]]


def test_colab_delivery_includes_plain_text_sim_explanation(tmp_path):
    from indicia.assistente import _levar_para_o_computador

    csv_path = tmp_path / "datasus_sim_AC_2022.csv"
    provenance_path = tmp_path / "datasus_sim_AC_2022.origem.json"
    report_path = tmp_path / "datasus_sim_AC_2022.entenda.txt"
    for path in (csv_path, provenance_path, report_path):
        path.write_text("arquivo", encoding="utf-8")
    delivered = []
    result = _levar_para_o_computador(
        str(csv_path),
        delivered.append,
        input_fn=lambda _prompt: "sim, pode baixar",
        output_fn=lambda _message: None,
    )
    assert result == "entregue"
    assert delivered == [[csv_path, provenance_path, report_path]]


def test_colab_delivery_includes_sim_explanation_report(tmp_path):
    from indicia.assistente import _levar_para_o_computador

    csv_path = tmp_path / "datasus_sim_AC_2022.csv"
    provenance_path = tmp_path / "datasus_sim_AC_2022.origem.json"
    report_path = tmp_path / "datasus_sim_AC_2022.entenda.txt"
    for path in (csv_path, provenance_path, report_path):
        path.write_text("arquivo", encoding="utf-8")
    delivered = []
    result = _levar_para_o_computador(
        str(csv_path),
        delivered.append,
        input_fn=lambda _prompt: "sim, pode baixar",
        output_fn=lambda _message: None,
    )
    assert result == "entregue"
    assert delivered == [[csv_path, provenance_path, report_path]]


def test_assistente_entenda_sim_accepts_sair():
    from indicia.assistente import _perguntar_entenda_sim

    assert _perguntar_entenda_sim(
        input_fn=lambda _prompt: "quero sair",
        output_fn=lambda _message: None,
    ) == "sair"


def test_assistente_entenda_sim_accepts_nao_sei_and_sentence_answers():
    from indicia.assistente import _perguntar_entenda_sim

    responses = iter(["não sei", "não quero"])
    messages = []
    answer = _perguntar_entenda_sim(
        input_fn=lambda _prompt: next(responses),
        output_fn=messages.append,
    )
    assert answer == "nao"
    assert any("Se escrever s" in message and "Se escrever n" in message for message in messages)
