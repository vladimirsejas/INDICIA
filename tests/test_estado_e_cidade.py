import pandas as pd
import pytest

from indicia.assistente import _achar_cidades, _no_estado, _sem_acento, _sigla_do_estado


@pytest.mark.parametrize("resposta, uf", [
    ("to no Acre", "AC"), ("se for no Acre, pode ser", "AC"), ("pe de serra na Bahia", "BA"),
    ("ce pode ser Goiás", "GO"), ("se possivel Rio Branco no Acre", "AC"),
    ("para SP", "SP"), ("sou do Pará", "PA"), ("para", "PA"), ("no para", "PA"),
    ("Mato Grosso do Sul", "MS"), ("mato grosso", "MT"), ("Paraíba", "PB"),
    ("se", "SE"), ("TO", "TO"), ("moro em SE", "SE"), ("sp", "SP"), ("moro em Rio Claro SP", "SP"),
])
def test_estado_em_frase(resposta, uf):
    assert _sigla_do_estado(resposta) == uf


@pytest.mark.parametrize("resposta", [
    "Acre ou Amazonas", "SP ou RJ", "nao sei", "se for possível", "to em duvida",
])
def test_na_duvida_nao_escolhe(resposta):
    assert _sigla_do_estado(resposta) == resposta


def test_preposicao():
    assert [_no_estado(uf) for uf in ("AC", "BA", "SP")] == [
        "no Acre", "na Bahia", "em São Paulo"]


CIDADES = pd.Series([_sem_acento(n) for n in
                     ["Rio Claro", "Campinas", "São Paulo", "Claro", "Santa Rita"]])


@pytest.mark.parametrize("procurado, esperado", [
    ("campinas sao paulo", ["campinas"]),
    ("sao paulo capital", ["sao paulo"]),
    ("quantos moradores tem campinas", ["campinas"]),
    ("quanto morreu em rio claro", ["rio claro"]),
    ("santa rita do nada", []),
    ("sampa", []),
])
def test_cidade_como_se_fala(procurado, esperado):
    assert list(CIDADES[_achar_cidades(CIDADES, CIDADES, procurado)]) == esperado
