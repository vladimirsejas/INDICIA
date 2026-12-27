"""Auditoria de integração: o que casa exato, o que casa depois de harmonizar e o que não casa."""
import hashlib

import pandas as pd
import pytest

from indicia.assistente import assistente
from indicia.cli import main
from indicia.history import load_history
from indicia.juncao import NAO, Chave, auditar, juntar, sugerir

CHAVE = Chave(("municipality_code",), ("municipality_code",), True)


def _gravar(pasta, nome, **colunas):
    caminho = pasta / f"{nome}.csv"
    pd.DataFrame(colunas).to_csv(caminho, index=False)
    return caminho


def test_integracao_perfeita(tmp_path):
    a = _gravar(tmp_path, "a", municipality_code=["354390", "350010"], municipality_name=["RIO CLARO", "ADAMANTINA"])
    b = _gravar(tmp_path, "b", municipality_code=["350010", "354390"], pop=["1", "2"])
    r = auditar(a, b, Chave(("municipality_code",), ("municipality_code",)))
    assert r["linhas_exatas"] == r["linhas_harmonizadas"] == 2
    assert not r["passam_a_casar"] and not r["linhas_sem_correspondencia"]
    assert r["primeiro"]["codigos_invalidos"] == r["primeiro"]["chaves_vazias"] == 0
    assert r["primeiro"]["linhas_alteradas_na_harmonizacao"] == 0
    assert r["cobertura"] == {"SP": [2, 2]}
    assert r["primeiro"]["sha256"] == hashlib.sha256(a.read_bytes()).hexdigest()


def test_formatos_invalidos_ausentes_duplicados_nomes_e_uf(tmp_path):
    a = _gravar(tmp_path, "a",
                municipality_code=["354390", "350010", "", "999999", "354390.0", "355030", "120040"],
                municipality_name=["RIO CLARO", "ADAMANTINA", "IGNORADO", "X", "Rio Claro", "SAO PAULO", "RIO BRANCO"],
                uf=["SP", "RJ", "SP", "", "SP", "SP", "AC"])
    b = _gravar(tmp_path, "b",
                municipality_code=["3543907", "3500105", "3304557"],
                municipality_name=["Rio Claro - SP", "Nome Outro - SP", "Rio de Janeiro - RJ"],
                pop=["1", "2", "3"])
    antes = a.read_bytes()
    r = auditar(a, b, CHAVE)
    assert a.read_bytes() == antes
    primeiro = r["primeiro"]
    assert primeiro["codigos_ausentes"] == 1 and primeiro["codigos_invalidos"] == 2
    assert set(primeiro["exemplos_invalidos"]) == {"999999", "354390.0"}
    assert primeiro["exemplos_sem_correspondencia"] == ["120040", "355030"]
    assert r["segundo"]["exemplos_sem_correspondencia"] == ["330455"]
    assert r["linhas_exatas"] == 0 and r["linhas_harmonizadas"] == 3 == r["passam_a_casar"] + 0
    assert r["segundo"]["linhas_alteradas_na_harmonizacao"] == 3
    assert r["codigos_escritos_diferente"] >= 2
    assert r["nomes_com_grafia_diferente"] == 2 and r["nomes_divergentes"] == 1
    assert primeiro["uf_diferente_do_codigo"] == 1
    assert r["cobertura"]["AC"] == [0, 1]


def test_registro_que_deixa_de_casar_depois_de_harmonizar(tmp_path):
    a = _gravar(tmp_path, "a", municipality_code=["3543907"])
    b = _gravar(tmp_path, "b", municipality_code=["3543907", "3543908", "350010"], v=["1", "2", "3"])
    r = auditar(a, b, CHAVE)
    assert r["linhas_exatas"] == 1 and r["linhas_harmonizadas"] == 0
    assert r["deixam_de_casar"] == 1 and r["linhas_ambiguas"] == 1 and r["veredito"] == NAO
    assert r["segundo"]["chaves_repetidas"] == 1


def test_municipio_e_ano_sem_multiplicar(tmp_path):
    a = _gravar(tmp_path, "atend", municipality_code=["354390"] * 4 + ["350010"],
                reference_year=["2017", "2017", "2018", "2024", "2017"],
                procedimento_codigo=["0301060096", "0301060100", "0301060096", "0301060096", "0301060096"])
    b = _gravar(tmp_path, "pib", municipality_code=["3543907", "3543907", "3500105"],
                reference_year=["2017", "2018", "2017"], pib=["10", "11", "12"])
    a_, b_ = (pd.read_csv(p, dtype=str) for p in (a, b))
    melhor = sugerir(a_, b_)[0]
    assert melhor["chave"].primeiro == ("municipality_code", "reference_year")
    feito = juntar(a, b, tmp_path / "j.csv", melhor["chave"])
    junta = pd.read_csv(feito["saida"], dtype=str, keep_default_na=False)
    assert len(junta) == 5 and list(junta.pib) == ["10", "10", "11", "", "12"]
    r = auditar(a, b, melhor["chave"])
    assert r["anos_so_no_primeiro"] == ["2024"] and r["linhas_sem_correspondencia"] == 1
    assert r["primeiro"]["granularidade"] == "várias linhas por município e ano"
    assert r["segundo"]["granularidade"] == "uma linha por município e ano"


@pytest.mark.parametrize("porta", ["comando", "assistente"])
def test_o_diagnostico_fica_salvo(tmp_path, capsys, porta):
    a = _gravar(tmp_path, "a", municipality_code=["354390"])
    b = _gravar(tmp_path, "b", municipality_code=["354390"], v=["1"])
    if porta == "comando":
        assert main(["juntar", str(a), str(b)], input_fn=lambda _p: "n") == 1
    else:
        respostas = iter(["juntar", str(a), str(b), "n", "sair"])
        assistente(input_fn=lambda _p: next(respostas), output_fn=lambda _t: None)
    texto = (tmp_path / "a.auditoria.txt").read_text(encoding="utf-8")
    assert "AUDITORIA DE INTEGRAÇÃO" in texto and "SHA-256:" in texto and "REGRAS" in texto
    assert load_history(tmp_path / "a.auditoria.txt")[-1]["kind"] == "auditoria"
