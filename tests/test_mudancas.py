"""O que mudou (Fase 6)."""
import pandas as pd
import pytest

from indicia.assistente import assistente
from indicia.cli import main
from indicia.mudancas import comparar, telas_das_mudancas


def _versoes(tmp_path):
    a, b, c = tmp_path / "v1.csv", tmp_path / "v2.csv", tmp_path / "v1b.parquet"
    pd.DataFrame({"id": ["007", "008"], "valor": ["1", "2"], "velha": ["x", "y"]}).to_csv(a, index=False)
    pd.DataFrame({"id": ["008", "009"], "valor": ["2", "muito"], "nova": ["1", "1"]}).to_csv(b, index=False)
    pd.DataFrame({"velha": ["y", "x"], "valor": [2.0, 1.0], "id": ["008", "007"]}).to_parquet(c)
    return a, b, c


def test_ordem_e_formato_nao_contam(tmp_path):
    a, _b, c = _versoes(tmp_path)
    assert comparar(a, c)["igual"]


def test_conta_o_que_entrou_e_saiu(tmp_path):
    a, b, _c = _versoes(tmp_path)
    r = comparar(a, b)
    assert (r["colunas_entraram"], r["colunas_sairam"]) == (["nova"], ["velha"])
    assert (r["linhas_entraram"], r["linhas_sairam"]) == (1, 1)
    assert r["tipos_mudaram"] == [("valor", "número inteiro", "texto")]
    assert len(telas_das_mudancas(r)) <= 12 and "muito" not in "\n".join(telas_das_mudancas(r))


def test_comando(tmp_path, capsys):
    a, b, _c = _versoes(tmp_path)
    assert main(["comparar", str(a), str(b)]) == 0
    assert "Colunas que entraram: nova." in capsys.readouterr().out
    assert (tmp_path / "v2.mudancas.txt").exists()


PERSONAS = {
    "erra o caminho": ["comparar", "nada.csv", "{a}", "{b}", "sair"],
    "desiste": ["o que mudou", "voltar", "sair"],
    "pede ajuda": ["comparar", "ajuda", "{a}", "{b}", "sair"],
    "manda o mesmo duas vezes": ["comparar", "{a}", "{a}", "sair"],
    "sai no meio": ["comparar", "{a}", "sair"],
}


@pytest.mark.parametrize("persona", PERSONAS)
def test_persona_compara_ou_sai_sem_ficar_presa(tmp_path, persona):
    a, b, _c = _versoes(tmp_path)
    respostas = iter([r.format(a=a, b=b) for r in PERSONAS[persona]])
    mensagens = []
    assistente(input_fn=lambda _p: next(respostas), output_fn=mensagens.append)
    assert mensagens[-1] == "Assistente encerrado." and next(respostas, None) is None
