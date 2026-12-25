"""Jornadas simuladas de vinte pessoas sem conhecimento de programação."""

import pytest

from indicia.assistente import (
    _ano_da_resposta,
    _consulta_cidade,
    _sigla_do_estado,
    assistente,
)


PERSONAS = [
    ("enfermeira", "quantas mortes houve em Rio Claro em 2021", "mortes"),
    ("aposentado", "quero saber dos obitos", "mortes"),
    ("cuidadora", "quantos obtos teve", "mortes"),
    ("estudante", "morreram quantas pessoas no estado", "mortes"),
    ("vereador", "dados de mortalidade por favor", "mortes"),
    ("agricultora", "mortes na minha cidade", "mortes"),
    ("jornalista", "preciso de números de falecimentos", "mortes"),
    ("professora", "quantos nascidos vivos teve", "nascimentos"),
    ("agente de saúde", "quantos bebes nasceram", "nascimentos"),
    ("mãe", "quantos nacimentos teve", "nascimentos"),
    ("gestor", "quero consultar natalidade", "nascimentos"),
    ("estudante de enfermagem", "nascimentos por estado", "nascimentos"),
    ("moradora", "quantos habitantes tem Rio Claro", "moradores"),
    ("aposentada", "qual a populacoa da cidade", "moradores"),
    ("servidor municipal", "população do município", "moradores"),
    ("comerciante", "quantas pessoas moram na cidade", "moradores"),
    ("pesquisadora", "dados do censo populacional", "moradores"),
    ("contador", "quero o pib do município", "PIB"),
    ("vereador iniciante", "riqueza produzida na cidade", "PIB"),
    ("economista leigo", "qual a taxa selci", "Selic"),
    ("pequeno empresário", "quanto estão os juros", "juros"),
    ("dona de casa", "preço e índice da inflação", "IPCA"),
    ("jornalista local", "inflação mensal em porcentagem", "inflação"),
]


@pytest.mark.parametrize("persona, frase, esperado", PERSONAS)
def test_vinte_personas_conseguem_encontrar_uma_fonte_sem_programar(
    persona, frase, esperado
):
    """A primeira resposta pode ser uma frase, não precisa ser um código ou menu."""
    respostas = iter(
        [frase, "1", "SP", "2021", "não", "sair"]
        if esperado in {"mortes", "nascimentos"}
        else [frase, "1", "não", "sair"]
    )
    mensagens = []
    perguntas = []

    def responder(pergunta):
        perguntas.append(pergunta)
        return next(respostas)

    assistente(input_fn=responder, output_fn=mensagens.append)

    conversa = "\n".join(mensagens)
    assert esperado.casefold() in conversa.casefold(), persona
    assert "Download cancelado." in mensagens, persona
    assert perguntas, persona


def test_persona_pode_responder_estado_com_frase_inteira():
    assert _sigla_do_estado("sou de Rio Claro, São Paulo") == "SP"
    assert _sigla_do_estado("quero dados do estado de Minas Gerais, por favor") == "MG"
    assert _sigla_do_estado("moro no RJ") == "RJ"


def test_persona_pode_informar_ano_no_meio_da_frase():
    assert _ano_da_resposta("quero o ano de 2021, por favor") == "2021"
    assert _ano_da_resposta("2020 mesmo") == "2020"
    assert _ano_da_resposta("não sei") is None


def test_persona_pode_informar_cidade_com_ano_e_estado():
    assert _consulta_cidade("a cidade de Rio Claro, São Paulo, em 2021") == "rio claro"
    assert _consulta_cidade("quero ver Campinas - SP, por favor") == "campinas"
    assert _consulta_cidade("em Ribeirão Preto no ano de 2022") == "ribeirao preto"
