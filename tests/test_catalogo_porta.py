"""Catálogo como porta de entrada (Fase 7)."""
import pytest

from indicia.assistente import assistente
from indicia.catalog import (NAO_VERIFICADO, aviso_da_busca, default_catalog, ficha,
                             search_catalog)
from indicia.cli import main


@pytest.mark.parametrize("frase,esperado", [
    ("dengue", "datasus_sim_uf_ano"), ("Câncer", "datasus_sim_uf_ano"),
    ("casos de dengue?", "datasus_sim_uf_ano"), ("população", "ibge_sidra_population_2022"),
    ("inflação", "ipea_precos12_ipcag12"),
])
def test_palavra_comum_leva_a_base_certa(frase, esperado):
    assert search_catalog(default_catalog(), frase)[0].dataset_id == esperado


def test_o_que_nao_foi_lido_fica_nao_verificado():
    registros = {r.dataset_id: r for r in default_catalog()}
    assert set(ficha(registros["datasus_sim_uf_ano"]).values()) == {NAO_VERIFICADO}
    assert ficha(registros["ibge_sidra_gdp_2022"])["periodo"] == "2002 a 2023"
    assert ficha(registros["ipea_precos12_ipca12"])["periodo"] == NAO_VERIFICADO
    assert "não casos" in aviso_da_busca("dengue")


def test_comando_ficha(capsys):
    assert main(["catalogo", "--buscar", "inflação", "--ficha"]) == 0
    assert "Periodicidade: mensal" in capsys.readouterr().out


PERSONAS = {
    "pergunta da dengue": ["dengue", "", "voltar", "sair"],
    "desiste da inflação": ["inflação", "voltar", "sair"],
    "fora de hora": ["sim", "cancer", "voltar", "sair"],
    "erra o número": ["população", "9", "1", "n", "sair"],
    "sai na hora": ["dengue", "sair"],
}


@pytest.mark.parametrize("persona", PERSONAS)
def test_persona_nao_fica_presa(persona):
    respostas = iter(PERSONAS[persona])
    mensagens = []
    assistente(input_fn=lambda _p: next(respostas), output_fn=mensagens.append)
    assert mensagens[-1] == "Assistente encerrado."
