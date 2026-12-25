import pytest

from indicia.assistente import _pedido_em_frase
from indicia.mudancas import comparar, telas_das_mudancas
from indicia.perfil import perfil_do_arquivo, relatorio_completo, telas


@pytest.mark.parametrize("frase, atalho", [
    ("tenho um excel", "arquivo"), ("tenho uma planilha aqui", "arquivo"),
    ("quero juntar as planilhas", "juntar"), ("comparar meus arquivos", "comparar"),
    ("quero investigar", "investigar"),
])
def test_frase_solta_chega_ao_fluxo(frase, atalho):
    assert _pedido_em_frase(frase) == atalho


@pytest.mark.parametrize("busca", ["dengue", "populacao e pib", "nascimentos", "juros", "1", "sair"])
def test_busca_comum_nao_muda(busca):
    assert _pedido_em_frase(busca) == busca


def test_arquivo_sem_cabecalho_nao_mostra_dado_pessoal(tmp_path):
    arquivo = tmp_path / "s.csv"
    arquivo.write_text("Maria,123.456.789-00\nJoao,987.654.321-00\n", encoding="utf-8")
    perfil = perfil_do_arquivo(arquivo)
    texto = relatorio_completo(perfil) + "\n".join(telas(perfil))
    assert "123.456" not in texto and "Maria" not in texto
    assert "parece ser um dado" in texto
    assert "1 linha e 2 colunas." in texto


def test_arquivos_sem_coluna_em_comum_sao_avisados(tmp_path):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    a.write_text("x,y\n1,2\n", encoding="utf-8")
    b.write_text("w,z\n1,2\n", encoding="utf-8")
    assert any("coisas diferentes" in linha for linha in telas_das_mudancas(comparar(a, b)))
