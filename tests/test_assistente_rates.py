"""Resident-based mortality and birth rates use the 2022 IBGE population."""
import pandas as pd
import pytest

import indicia.assistente as assistant_module


def _write_population(path, *, missing_campinas=False):
    pd.DataFrame({
        "municipality_code": ["3509502", "3543907", "3304557"],
        "municipality_name": ["Campinas - SP", "Rio Claro - SP", "Rio de Janeiro - RJ"],
        "populacao": [None if missing_campinas else 1_000_000, 200_000, 6_000_000],
    }).to_csv(path, index=False)


@pytest.mark.parametrize(
    ("system", "expected_city", "expected_state"),
    [
        ("sim", "4 mortes de moradores em 2021", "6 mortes de residentes"),
        ("sinasc", "4 nascimentos de moradores em 2021", "6 nascimentos de residentes"),
    ],
)
def test_resident_city_and_state_rates_use_codmunres_and_census_population(
    tmp_path, monkeypatch, system, expected_city, expected_state
):
    data = tmp_path / "microdados.csv"
    pd.DataFrame({
        "CODMUNRES": ["350950", "350950", "350950", "350950", "354390", "354390",
                      "330455", "330455", "330455", "330455", "330455"],
        "CODMUNOCOR": ["330455"] * 11,
    }).to_csv(data, index=False)
    population = tmp_path / "population.csv"
    _write_population(population)

    monkeypatch.setattr(
        assistant_module,
        "_baixar",
        lambda *_args, **_kwargs: ({"csv": str(population)}, False, None),
    )
    answers = iter(["Campinas", ""])
    messages = []
    assistant_module._contar_na_cidade(
        data, system, "SP", 2021, tmp_path,
        lambda _prompt: next(answers), messages.append, None,
    )

    text = "\n".join(messages)
    assert expected_city in text
    assert expected_state in text
    indicador = "mortes" if system == "sim" else "nascimentos"
    assert f"0,0 {indicador} a cada 1.000 habitantes." in text
    assert f"No estado de São Paulo, são 0,0 {indicador} a cada 1.000 habitantes." in text
    assert "Censo 2022" in text
    if system == "sim":
        assert "mais idosos tendem a ter mais mortes" in text
        assert "não mostra onde o atendimento de saúde é melhor" in text


def test_missing_city_population_keeps_count_and_explains_absent_rate(tmp_path, monkeypatch):
    data = tmp_path / "microdados.csv"
    pd.DataFrame({"CODMUNRES": ["350950", "350950", "350950"]}).to_csv(data, index=False)
    population = tmp_path / "population.csv"
    _write_population(population, missing_campinas=True)
    monkeypatch.setattr(
        assistant_module,
        "_baixar",
        lambda *_args, **_kwargs: ({"csv": str(population)}, False, None),
    )
    answers = iter(["Campinas", ""])
    messages = []
    assistant_module._contar_na_cidade(
        data, "sim", "SP", 2021, tmp_path,
        lambda _prompt: next(answers), messages.append, None,
    )
    text = "\n".join(messages)
    assert "3 mortes de moradores em 2021" in text
    assert "Não há taxa municipal porque a população de 2022" in text
    assert "Não há taxa estadual porque falta população de 2022" in text


def test_missing_codmunres_does_not_substitute_occurrence_municipality(tmp_path):
    data = tmp_path / "microdados.csv"
    pd.DataFrame({"CODMUNOCOR": ["350950", "350950"]}).to_csv(data, index=False)
    messages = []
    result = assistant_module._contar_na_cidade(
        data, "sim", "SP", 2021, tmp_path,
        lambda _prompt: "Campinas", messages.append, None,
    )
    assert result is None
    assert any("CODMUNRES" in item for item in messages)



def test_rates_are_one_decimal_and_written_as_plain_sentences(tmp_path, monkeypatch):
    data = tmp_path / "microdados.csv"
    pd.DataFrame({"CODMUNRES": ["350950"] * 55}).to_csv(data, index=False)
    population = tmp_path / "population.csv"
    pd.DataFrame({
        "municipality_code": ["3509502", "3543907"],
        "municipality_name": ["Campinas - SP", "Rio Claro - SP"],
        "populacao": [10_000, 200_000],
    }).to_csv(population, index=False)
    monkeypatch.setattr(
        assistant_module, "_baixar",
        lambda *_args, **_kwargs: ({"csv": str(population)}, False, None),
    )
    answers = iter(["Campinas", ""])
    messages = []
    assistant_module._contar_na_cidade(
        data, "sim", "SP", 2022, tmp_path,
        lambda _prompt: next(answers), messages.append, None,
    )
    text = "\\n".join(messages)
    assert "5,5 mortes a cada 1.000 habitantes" in text
    assert "0,3 mortes a cada 1.000 habitantes" in text
    assert "5,500000" not in text
    assert "pode ser de ano diferente" not in text


def test_year_mismatch_warning_only_appears_when_data_year_is_not_2022(tmp_path, monkeypatch):
    data = tmp_path / "microdados.csv"
    pd.DataFrame({"CODMUNRES": ["350950"] * 10}).to_csv(data, index=False)
    population = tmp_path / "population.csv"
    pd.DataFrame({
        "municipality_code": ["3509502", "3543907"],
        "municipality_name": ["Campinas - SP", "Rio Claro - SP"],
        "populacao": [100_000, 200_000],
    }).to_csv(population, index=False)
    monkeypatch.setattr(
        assistant_module, "_baixar",
        lambda *_args, **_kwargs: ({"csv": str(population)}, False, None),
    )
    for year, should_warn in [(2021, True), (2022, False), (2023, True)]:
        answers = iter(["Campinas", ""])
        messages = []
        assistant_module._contar_na_cidade(
            data, "sim", "SP", year, tmp_path,
            lambda _prompt: next(answers), messages.append, None,
        )
        joined = "\\n".join(messages)
        assert ("pode ser de ano diferente" in joined) is should_warn


def test_state_preposition_is_correct_for_all_27_federative_units():
    expected = {
        "AC": "do Acre", "AL": "de Alagoas", "AP": "do Amapá", "AM": "do Amazonas",
        "BA": "da Bahia", "CE": "do Ceará", "DF": "do Distrito Federal",
        "ES": "do Espírito Santo", "GO": "de Goiás", "MA": "do Maranhão",
        "MT": "de Mato Grosso", "MS": "de Mato Grosso do Sul", "MG": "de Minas Gerais",
        "PA": "do Pará", "PB": "da Paraíba", "PR": "do Paraná", "PE": "de Pernambuco",
        "PI": "do Piauí", "RJ": "do Rio de Janeiro", "RN": "do Rio Grande do Norte",
        "RS": "do Rio Grande do Sul", "RO": "de Rondônia", "RR": "de Roraima",
        "SC": "de Santa Catarina", "SP": "de São Paulo", "SE": "de Sergipe",
        "TO": "do Tocantins",
    }
    assert assistant_module._preposicao_estado("AC") == expected["AC"]
    assert {uf: assistant_module._preposicao_estado(uf) for uf in expected} == expected
