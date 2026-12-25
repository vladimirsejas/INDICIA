import hashlib
import json
from pathlib import Path

import pandas as pd

from indicia.assistente import _procurar, assistente
from indicia.catalog import default_catalog
from indicia.fluxo import build_city_population_gdp_2022


def _fontes_sinteticas(tmp_path):
    population = tmp_path / "ibge_sidra_4709_93_2022.csv"
    gdp = tmp_path / "ibge_sidra_5938_37_2022.csv"
    pd.DataFrame({
        "municipality_code": ["0012345", "0000002"],
        "municipality_name": ["Rio Claro", "Cidade sem PIB"],
        "populacao": [100, 50],
    }).to_csv(population, index=False)
    pd.DataFrame({
        "municipality_code": ["0012345", "0000003"],
        "municipality_name": ["Rio Claro", "Cidade sem população"],
        "pib": [2000, 3000],
    }).to_csv(gdp, index=False)
    for path, table, variable in ((population, "4709", "93"), (gdp, "5938", "37")):
        sidecar = path.with_name(f"{path.stem}.origem.json")
        sidecar.write_text(json.dumps({
            "dataset_id": f"ibge_sidra_{table}_{variable}_2022",
            "institution": "IBGE",
            "source_url": f"https://example.org/sidra/{table}",
            "table": table,
            "variable": variable,
            "parameters": {"period": "2022"},
            "file_sha256": "a" * 64,
            "csv_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }), encoding="utf-8")
    return population, gdp


def test_merge_outer_preserva_codigos_textuais_e_calcula_pib_por_pessoa(tmp_path):
    population, gdp = _fontes_sinteticas(tmp_path)
    receipt = build_city_population_gdp_2022(population, gdp, tmp_path)

    result = pd.read_csv(receipt["csv"], dtype={"municipality_code": str})
    assert len(result) == 3
    assert "0012345" in result["municipality_code"].tolist()
    rio = result.loc[result["municipality_code"] == "0012345"].iloc[0]
    assert rio["populacao"] == 100
    assert rio["pib"] == 2000
    assert rio["pib_por_pessoa_reais"] == 20000

    sem_pib = result.loc[result["municipality_code"] == "0000002"].iloc[0]
    sem_populacao = result.loc[result["municipality_code"] == "0000003"].iloc[0]
    assert pd.isna(sem_pib["pib"])
    assert pd.isna(sem_pib["pib_por_pessoa_reais"])
    assert pd.isna(sem_populacao["populacao"])
    assert pd.isna(sem_populacao["pib_por_pessoa_reais"])
    assert receipt["unmatched_municipalities"] == {
        "sem_pib": 1, "sem_populacao": 1, "total_sem_par": 2,
    }


def test_sidecar_registra_duas_fontes_formula_e_hash_do_csv(tmp_path):
    population, gdp = _fontes_sinteticas(tmp_path)
    receipt = build_city_population_gdp_2022(population, gdp, tmp_path)
    metadata = json.loads(Path(receipt["provenance"]).read_text(encoding="utf-8"))

    assert metadata["csv_sha256"] == hashlib.sha256(Path(receipt["csv"]).read_bytes()).hexdigest()
    assert [source["table"] for source in metadata["sources"]] == ["4709", "5938"]
    assert metadata["pib_por_pessoa_formula"] == "pib * 1000 / populacao"
    assert metadata["units"]["pib"] == "mil reais correntes"
    assert metadata["merge_transformation"]["details"]["how"] == "outer"
    assert receipt["unmatched_municipalities"]["total_sem_par"] == 2


def test_reuso_de_saida_existente_nao_sobrescreve_arquivos(tmp_path):
    population, gdp = _fontes_sinteticas(tmp_path)
    first = build_city_population_gdp_2022(population, gdp, tmp_path)
    original = Path(first["csv"]).read_bytes()
    second = build_city_population_gdp_2022(population, gdp, tmp_path)

    assert second["already_exists"] is True
    assert Path(second["csv"]).read_bytes() == original


def test_pesquisa_leiga_encontra_opcao_por_populacao_pib_e_pib_por_pessoa():
    catalog = default_catalog()
    for phrase in ("população e pib", "pib por pessoa"):
        results = _procurar(catalog, phrase)
        assert any(item.dataset_id == "ibge_sidra_population_gdp_2022" for item in results)


def test_assistente_combina_fontes_consulta_cidade_e_entrega_csv_com_comprovante(
    tmp_path, monkeypatch
):
    import indicia.assistente as modulo

    population, gdp = _fontes_sinteticas(tmp_path)
    calls = []

    def fake_download(arguments, _http_get):
        calls.append(arguments)
        path = population if "--tabela" in arguments and arguments[arguments.index("--tabela") + 1] == "4709" else gdp
        return {"csv": str(path), "provenance": str(path.with_name(f"{path.stem}.origem.json")),
                "rows": 2}, False, None

    monkeypatch.setattr(modulo, "_baixar", fake_download)
    responses = iter(["população e pib", "1", "sim", "não sei", "Rio Claro", "voltar", "pode mandar"])
    delivered = []
    messages = []
    assistente(
        input_fn=lambda _prompt: next(responses),
        output_fn=messages.append,
        pasta=tmp_path,
        entregar=delivered.extend,
    )

    text = "\n".join(messages)
    assert len(calls) == 2
    assert "Municípios sem par: 2" in text
    assert "Escreva o nome de uma cidade" in text
    assert "Rio Claro: população 100 moradores; PIB 2.000,0 mil reais; PIB por pessoa 20.000,00 reais." in text
    assert [path.name for path in delivered] == [
        "ibge_sidra_population_gdp_2022.csv",
        "ibge_sidra_population_gdp_2022.origem.json",
        "ibge_sidra_population_gdp_2022.perfil.txt",
        "ibge_sidra_population_gdp_2022.csv.historico.json",
    ]
