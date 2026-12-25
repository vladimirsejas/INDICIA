"""Juntar com segurança (Fase 5)."""
import hashlib

import pandas as pd
import pytest

from indicia.assistente import assistente
from indicia.cli import main
from indicia.data import DataValidationError
from indicia.history import load_history
from indicia.juncao import NAO, Chave, diagnosticar, juntar, sugerir, telas_da_juncao


def _arquivos(tmp_path):
    mortes = tmp_path / "mortes.csv"
    cidades = tmp_path / "cidades.csv"
    pd.DataFrame({"CODMUNRES": ["120001", "120001", "120040", "999999", ""],
                  "SERIE": ["007", "008", "009", "010", "011"]}).to_csv(mortes, index=False)
    pd.DataFrame({"municipality_code": ["1200013", "1200401", "1200104"],
                  "SERIE": ["a", "b", "c"]}).to_csv(cidades, index=False)
    return mortes, cidades


def test_seis_e_sete_digitos_sem_multiplicar_e_sem_tocar_no_original(tmp_path):
    mortes, cidades = _arquivos(tmp_path)
    antes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (mortes, cidades)]
    a, b = (pd.read_csv(p, dtype=str, keep_default_na=False) for p in (mortes, cidades))
    d = sugerir(a, b)[0]
    assert d["chave"].municipio6 and d["linhas_com_par"] == 3 and d["linhas_depois"] == 5
    assert d["cardinalidade"] == "muitos para um" and d["colunas_repetidas"] == ["SERIE"]
    assert len(telas_da_juncao(d)) <= 12
    feito = juntar(mortes, cidades, tmp_path / "j.csv", d["chave"])
    junta = pd.read_csv(feito["saida"], dtype=str, keep_default_na=False)
    assert list(junta.columns) == ["CODMUNRES", "SERIE", "SERIE_2"]
    assert list(junta.SERIE) == ["007", "008", "009", "010", "011"]
    assert list(junta.SERIE_2) == ["a", "a", "b", "", ""]
    assert load_history(tmp_path / "j.csv")[-1]["kind"] == "juncao"
    assert antes == [hashlib.sha256(p.read_bytes()).hexdigest() for p in (mortes, cidades)]
    with pytest.raises(DataValidationError, match="já existe"):
        juntar(mortes, cidades, tmp_path / "j.csv", d["chave"])


@pytest.mark.parametrize("segundo,motivo", [
    ({"codigo": ["1", "1"], "v": ["a", "b"]}, "repete códigos"),
    ({"codigo": ["9"], "v": ["a"]}, "nenhum código"),
    ({"codigo": ["1"], "ano": ["1999"]}, "períodos não se cruzam"),
])
def test_explica_quando_nao_juntar_e_recusa(tmp_path, segundo, motivo):
    a = pd.DataFrame({"codigo": ["1", "1"], "ano": ["2021", "2021"]})
    b = pd.DataFrame(segundo)
    d = diagnosticar(a, b, Chave(("codigo",), ("codigo",)))
    assert d["veredito"] == NAO and any(motivo in m for m in d["motivos"])
    a.to_csv(tmp_path / "a.csv", index=False)
    b.to_csv(tmp_path / "b.csv", index=False)
    with pytest.raises(DataValidationError, match="Não juntei"):
        juntar(tmp_path / "a.csv", tmp_path / "b.csv", tmp_path / "s.csv", d["chave"])
    assert not (tmp_path / "s.csv").exists()


def test_comando_so_junta_com_o_sim(tmp_path, capsys):
    mortes, cidades = _arquivos(tmp_path)
    assert main(["juntar", str(mortes), str(cidades)], input_fn=lambda _p: "n") == 1
    assert not (tmp_path / "mortes.junto.csv").exists()
    assert main(["juntar", str(mortes), str(cidades)], input_fn=lambda _p: "s") == 0
    assert (tmp_path / "mortes.junto.csv").exists()


PERSONAS = {
    "erra o caminho": (["juntar", "nao_existe.csv", "{a}", "{b}", "s", "sair"], True),
    "desiste no segundo": (["juntar", "{a}", "voltar", "sair"], False),
    "pergunta na hora do sim": (["juntar", "{a}", "{b}", "o que é isso?", "n", "sair"], False),
    "aperta enter sem nada": (["juntar", "", "{a}", "", "{b}", "sim", "sair"], True),
    "quer sair no meio": (["juntar", "{a}", "{b}", "sair"], False),
}


@pytest.mark.parametrize("persona", PERSONAS)
def test_persona_junta_ou_sai_sem_ficar_presa(tmp_path, persona):
    a, b = _arquivos(tmp_path)
    roteiro, criou = PERSONAS[persona]
    respostas = iter([r.format(a=a, b=b) for r in roteiro])
    mensagens = []
    assistente(input_fn=lambda _p: next(respostas), output_fn=mensagens.append)
    assert mensagens[-1] == "Assistente encerrado." and next(respostas, None) is None
    assert (tmp_path / "mortes.junto.csv").exists() is criou
