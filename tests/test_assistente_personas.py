"""Jornadas de pessoas sem conhecimento de programação."""

import pytest

from indicia.assistente import (
    _ano_da_resposta,
    _consulta_cidade,
    _procurar,
    _sigla_do_estado,
    assistente,
)
from indicia.catalog import default_catalog


PERSONAS = [
    ("enfermeira", "quantas mortes houve em Rio Claro em 2021", "datasus_sim_uf_ano"),
    ("aposentado", "quero saber dos obitos", "datasus_sim_uf_ano"),
    ("estudante", "morreram quantas pessoas no estado", "datasus_sim_uf_ano"),
    ("vereador", "dados de mortalidade por favor", "datasus_sim_uf_ano"),
    ("agricultor", "mortes na minha cidade", "datasus_sim_uf_ano"),
    ("jornalista", "preciso de números de falecimentos", "datasus_sim_uf_ano"),
    ("professora", "quantos nascidos vivos teve", "datasus_sinasc_uf_ano"),
    ("agente de saúde", "quantos bebes nasceram", "datasus_sinasc_uf_ano"),
    ("gestor", "quero consultar natalidade", "datasus_sinasc_uf_ano"),
    ("estudante de enfermagem", "quantos nacimentos teve", "datasus_sinasc_uf_ano"),
    ("moradora", "quantos habitantes tem Rio Claro", "ibge_sidra_population_2022"),
    ("servidor municipal", "população do município", "ibge_sidra_population_2022"),
    ("comerciante", "quantas pessoas moram na cidade", "ibge_sidra_population_2022"),
    ("pesquisadora", "dados do censo populacional", "ibge_sidra_population_2022"),
    ("contador", "quero o pib do município", "ibge_sidra_gdp_2022"),
    ("vereador iniciante", "riqueza produzida na cidade", "ibge_sidra_gdp_2022"),
    ("economista leigo", "qual a taxa selci", "bcb_sgs_4390_2020_2024"),
    ("pequeno empresário", "quanto estão os juros", "bcb_sgs_4390_2020_2024"),
    ("dona de casa", "preço e índice da inflação", "ipea_precos12_ipca12"),
    ("jornalista local", "inflação mensal em porcentagem", "ipea_precos12_ipcag12"),
]


@pytest.mark.parametrize("persona, frase, dataset_id", PERSONAS)
def test_persona_leiga_encontra_fonte_com_frase_propria(persona, frase, dataset_id):
    catalog = default_catalog()
    encontrados = _procurar(catalog, frase)
    assert any(item.dataset_id == dataset_id for item in encontrados), persona

    respostas = iter([frase, "voltar", "sair"])
    mensagens = []
    assistente(input_fn=lambda _prompt: next(respostas), output_fn=mensagens.append)
    conversa = "\n".join(mensagens)
    registro = next(item for item in catalog if item.dataset_id == dataset_id)
    assert registro.name in conversa, persona
    assert mensagens[-1] == "Assistente encerrado.", persona


def test_estado_pode_ser_informado_no_meio_de_uma_frase():
    assert _sigla_do_estado("sou de Rio Claro, São Paulo") == "SP"
    assert _sigla_do_estado("quero dados do estado de Minas Gerais, por favor") == "MG"
    assert _sigla_do_estado("moro no RJ") == "RJ"


def test_ano_pode_ser_informado_com_palavras_ao_redor():
    assert _ano_da_resposta("quero o ano de 2021, por favor") == "2021"
    assert _ano_da_resposta("2020 mesmo") == "2020"
    assert _ano_da_resposta("não sei") is None


def test_nome_da_cidade_pode_vir_com_estado_e_ano():
    assert _consulta_cidade("a cidade de Rio Claro, São Paulo, em 2021") == "rio claro"
    assert _consulta_cidade("quero ver Campinas - SP, por favor") == "campinas"
    assert _consulta_cidade("em Ribeirão Preto no ano de 2022") == "ribeirao preto"


@pytest.mark.parametrize(
    "pedido",
    [
        "quero mortes por bairro em Rio Claro",
        "me dê o CPF das pessoas",
        "quero prever quantas mortes haverá",
    ],
)
def test_pedidos_fora_do_escopo_recebem_explicacao_e_alternativa(pedido):
    respostas = iter([pedido, "sair"])
    mensagens = []
    assistente(input_fn=lambda _prompt: next(respostas), output_fn=mensagens.append)
    assert any("dados agregados por município" in item for item in mensagens)
    assert any("Exemplo: mortes em Rio Claro em 2021" in item for item in mensagens)
    assert mensagens[-1] == "Assistente encerrado."


def test_nomes_de_cidade_nao_perdem_palavras():
    from indicia.assistente import _consulta_cidade

    for nome in ("São Paulo", "Rio de Janeiro", "Juiz de Fora", "São José do Rio Preto",
                 "Santa Cruz do Sul", "Pará de Minas", "Espírito Santo do Pinhal"):
        esperado = _consulta_cidade(nome)
        assert len(esperado.split()) == len(nome.split()), (nome, esperado)
    assert _consulta_cidade("quero ver a cidade de Rio Claro SP em 2021") == "rio claro"
    assert _consulta_cidade("Campinas - SP, por favor") == "campinas"
