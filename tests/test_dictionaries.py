"""Dicionários versionados (Fase 2)."""
import json

import pandas as pd

from indicia.dictionaries import (VERIFICACAO, available_dictionaries, column_definition,
                                  dictionaries_for, load_dictionary)
from indicia.perfil import salvar_perfil


def test_todo_dicionario_tem_fonte_data_e_verificacao():
    assert {"sim", "sinasc", "ibge_sidra_4709_93", "bcb_sgs_4390"} <= set(available_dictionaries())
    for ident in available_dictionaries():
        d = load_dictionary(ident)
        assert d["version"] and d["document"]["official_url"] and d["document"]["consulted_on"]
        for campo in d["fields"].values():
            assert campo["meaning"] and campo["verification"] in VERIFICACAO


def test_o_sim_nao_perdeu_nada():
    campos = load_dictionary("sim")["fields"]
    assert len(campos) == 9 and campos["LOCOCOR"]["accepted_codes"]["1"] == "Hospital"
    assert campos["DTOBITO"]["verification"] == "esquema_pysus"


def test_definicao_vem_do_conjunto_e_nunca_do_nome():
    assert column_definition("datasus_sinasc_AC_2022", "peso")["meaning"] == "Peso ao nascer em gramas."
    assert column_definition("datasus_sinasc_AC_2022", "INVENTADA") is None
    assert column_definition("arquivo_qualquer", "PESO") is None
    assert column_definition("ibge_sidra_4709_93_2022", "populacao")["name_pt"] == "População residente"
    assert column_definition("ibge_sidra_population_gdp_2022", "pib")
    assert column_definition("ibge_sidra_population_gdp_2022", "pib_por_pessoa_reais") is None
    assert dictionaries_for("ipeadata_OUTRA") == []


def test_perfil_explica_colunas_do_arquivo_baixado(tmp_path):
    caminho = tmp_path / "datasus_sinasc_AC_2022.csv"
    pd.DataFrame({"PESO": ["3000"], "XYZ": ["1"]}).to_csv(caminho, index=False)
    (tmp_path / "datasus_sinasc_AC_2022.origem.json").write_text(
        json.dumps({"source_id": "datasus_sinasc_AC_2022"}), encoding="utf-8")
    texto = open(salvar_perfil(caminho)["relatorio"], encoding="utf-8").read()
    assert "PESO: Peso ao nascer em gramas." in texto and "Sem definição: XYZ." in texto
