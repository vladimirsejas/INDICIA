import pytest

from indicia.assistente import assistente


def _conversar(falas):
    respostas = iter(falas)
    perguntas, telas = [], []

    def perguntar(texto):
        perguntas.append(texto)
        return next(respostas, "sair")

    assistente(input_fn=perguntar, output_fn=telas.append)
    return perguntas, telas


@pytest.mark.parametrize("resposta", ["", "sim", "1", "sp", "2022", "blz"])
def test_unica_opcao_nao_prende_a_pessoa(resposta):
    perguntas, _ = _conversar(["mortes", resposta, "sair"])
    assert "estado" in perguntas[2]


@pytest.mark.parametrize("resposta", ["voltar", "não"])
def test_unica_opcao_permite_voltar(resposta):
    perguntas, _ = _conversar(["mortes", resposta, "sair"])
    assert "assunto" in perguntas[2]


def test_doenca_no_menu_indica_o_arquivo_de_mortes():
    _, telas = _conversar(["dengue", "sair"])
    assert any("não casos de dengue" in str(t) for t in telas)
    assert any("Óbitos do Sistema" in str(t) for t in telas)
