"""Jornadas simuladas de vinte pessoas sem conhecimento de programação."""

import pytest

from indicia.assistente import (
    _ano_da_resposta,
    _consulta_cidade,
    _sigla_do_estado,
    assistente,
)


PERSONAS = [
    ("enfermeira", "quantas mortes houve em Rio Claro em 2021", "óbitos"),
    ("aposentado", "quero saber dos obitos", "óbitos"),
    ("cuidadora", "quantos obtos teve", "óbitos"),
    ("jornalista", "preciso de números de falecimentos", "óbitos"),
    ("professora", "quantos nascidos vivos teve", "nascidos vivos"),
    ("agente de saúde", "quantos bebes nasceram", "nascidos vivos"),
    ("mãe", "quantos nacimentos teve", "nascidos vivos"),
    ("gestor", "quero consultar natalidade", "nascidos vivos"),
    ("estudante de enfermagem", "nascimentos por estado", "nascidos vivos"),
    ("moradora", "quantos habitantes tem Rio Claro", "população"),
    ("aposentada", "qual a populacoa da cidade", "população"),
    ("servidor municipal", "população do município", "população"),
    ("comerciante", "quantas pessoas moram na cidade", "população"),
    ("pesquisadora", "dados do censo populacional", "população"),
    ("contador", "quero o pib do município", "Produto Interno Bruto"),
    ("vereador iniciante", "riqueza produzida na cidade", "Produto Interno Bruto"),
    ("economista leigo", "qual a taxa selci", "Selic"),
    ("pequeno empresário", "quanto estão os juros", "Taxa de juros Selic"),
    ("dona de casa", "preço e índice da inflação", "IPCA"),
    ("jornalista local", "inflação mensal em porcentagem", "taxa de variação mensal"),
]


@pytest.mark.parametrize("persona, frase, esperado", PERSONAS)
def test_vinte_personas_conseguem_encontrar_uma_fonte_sem_programar(
    persona, frase, esperado
):
    """A primeira resposta pode ser uma frase, não precisa ser um código ou menu."""
    respostas = iter(
        [frase, "1", "SP", "2021", "não", "sair"]
        if esperado in {"óbitos", "nascidos vivos"}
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


def test_pedido_de_dados_por_bairro_recebe_limite_claro_sem_iniciar_download():
    respostas = iter(["quantas mortes por bairro em Rio Claro?", "sair"])
    mensagens = []
    assistente(input_fn=lambda _prompt: next(respostas), output_fn=mensagens.append)

    assert any("não faço consultas por bairro" in mensagem for mensagem in mensagens)
    assert not any(mensagem.startswith("Resultados") for mensagem in mensagens)


def test_pedido_de_identificacao_pessoal_e_recusado_com_alternativa_agregada():
    respostas = iter(["quero nomes e cpf das pessoas que morreram", "sair"])
    mensagens = []
    assistente(input_fn=lambda _prompt: next(respostas), output_fn=mensagens.append)

    assert any("não forneço nomes, CPF" in mensagem for mensagem in mensagens)
    assert any("contagens por município" in mensagem for mensagem in mensagens)

# As vinte jornadas são simuladas com respostas livres, sem acesso às fontes externas.
