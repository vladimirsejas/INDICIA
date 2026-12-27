"""Auditoria de integração: o que casa exato, o que casa depois de harmonizar e o que não casa."""
import hashlib

import zipfile

import pandas as pd
import pytest

from indicia.data import DataValidationError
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


# ---------------------------------------------------------------- grade município x ano

from indicia.juncao import montar_grade
from indicia.package import build_integration_package


def _csv(pasta, nome, texto):
    caminho = pasta / nome
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def _municipios(pasta):
    return _csv(pasta, "municipios.csv",
                "municipality_code,municipality_name,uf\n3543907,Rio Claro,SP\n"
                "3500105,Adamantina,SP\n5300108,Bras\u00edlia,DF\n")


def _ler(caminho):
    return pd.read_csv(caminho, dtype=str, keep_default_na=False)


def test_grade_perfeita_passa_e_o_pacote_confere(tmp_path):
    fonte = _csv(tmp_path, "a.csv",
                 "municipality_code,municipality_name,reference_year,x\n354390,RIO CLARO,2019,1\n"
                 "350010,ADAMANTINA,2019,0\n5300108,Brasilia,2019,3\n")
    r = montar_grade(_municipios(tmp_path), [fonte], [2019], tmp_path / "p.csv")
    assert r["situacao"] == "PASSOU" and r["linhas"] == 3
    assert r["fontes"][0]["de_6_para_7"] == 2 and r["fontes"][0]["codigos_exatos"] == 1
    pacote = build_integration_package(tmp_path / "p.csv", tmp_path / "zip")
    with zipfile.ZipFile(pacote) as z:
        nomes = set(z.namelist())
        assert {"data/p.csv", "sources/a.csv", "sources/municipios.csv",
                "SHA256SUMS.txt", "CITACAO.md"} <= nomes


def test_grade_nao_descarta_em_silencio_nem_preenche(tmp_path):
    fonte = _csv(tmp_path, "a.csv",
                 "municipality_code,municipality_name,uf,reference_year,x\n"
                 "530000,DISTRITO,DF,2019,5\n999999,NADA,SP,2019,1\n,SEM,SP,2019,1\n"
                 "354399,OUTRO,SP,2019,1\n354390,Rio Verde,MG,2019,7\n354390,RIO CLARO,SP,2010,1\n")
    r = montar_grade(_municipios(tmp_path), [fonte], [2019, 2020], tmp_path / "p.csv")
    f = r["fontes"][0]
    assert f["distrito_federal"] == 1 and f["codigos_invalidos"] == 1
    assert f["codigos_ausentes"] == 1 and f["sem_correspondencia"] == 1
    assert f["fora_do_periodo"] == 1 and f["entraram"] + f["ficaram_de_fora"] == 6
    assert f["uf_divergente"] == 1 and f["nomes_divergentes"] == 2 and r["situacao"] == "AVISO"
    fora = _ler(tmp_path / "p.sem-municipio.csv")
    assert len(fora) == 4 and "c\u00f3digo inv\u00e1lido" in set(fora["_motivo"])
    grade = _ler(tmp_path / "p.csv")
    assert len(grade) == 6
    assert list(grade.x[grade.reference_year == "2020"]) == ["", "", ""]
    assert "FALHOU" not in (tmp_path / "p.auditoria.txt").read_text(encoding="utf-8")


def test_grade_recusa_chave_repetida_e_separa_quando_pedido(tmp_path):
    fonte = _csv(tmp_path, "a.csv",
                 "municipality_code,reference_year,procedimento_codigo,quantidade\n"
                 "354390,2019,01,2\n354390,2019,02,3\n")
    with pytest.raises(DataValidationError, match="se repete"):
        montar_grade(_municipios(tmp_path), [fonte], [2019], tmp_path / "p.csv")
    montar_grade(_municipios(tmp_path), [fonte], [2019], tmp_path / "p.csv",
                 separar="outra,procedimento")
    linha = _ler(tmp_path / "p.csv").set_index("municipality_code").loc["3543907"]
    assert (linha.quantidade_01, linha.quantidade_02) == ("2", "3")


def test_fonte_sem_ano_vale_para_todos_e_colunas_iguais_nao_se_apagam(tmp_path):
    a = _csv(tmp_path, "a.csv", "municipality_code,x\n354390,1\n")
    b = _csv(tmp_path, "b.csv", "municipality_code,x\n354390,2\n")
    montar_grade(_municipios(tmp_path), [a, b], [2019, 2020], tmp_path / "p.csv")
    grade = _ler(tmp_path / "p.csv")
    rio = grade[grade.municipality_code == "3543907"]
    assert list(rio.x) == ["1", "1"] and list(rio.x_2) == ["2", "2"]


def test_pacote_recusa_falhou_e_arquivo_mudado(tmp_path):
    nada = _csv(tmp_path, "a.csv", "municipality_code,x\n999999,1\n")
    r = montar_grade(_municipios(tmp_path), [nada], [2019], tmp_path / "p.csv")
    assert r["situacao"] == "FALHOU"
    with pytest.raises(DataValidationError, match="FALHOU"):
        build_integration_package(tmp_path / "p.csv", tmp_path)
    boa = _csv(tmp_path, "b.csv", "municipality_code,x\n354390,1\n")
    montar_grade(_municipios(tmp_path), [boa], [2019], tmp_path / "q.csv")
    boa.write_text("municipality_code,x\n354390,2\n", encoding="utf-8")
    with pytest.raises(DataValidationError, match="mudou"):
        build_integration_package(tmp_path / "q.csv", tmp_path)


def test_tabela_oficial_errada_e_recusada(tmp_path):
    ruim = _csv(tmp_path, "m.csv", "municipality_code,municipality_name,uf\n354390,x,SP\n")
    fonte = _csv(tmp_path, "a.csv", "municipality_code,x\n354390,1\n")
    with pytest.raises(DataValidationError, match="7 d\u00edgitos"):
        montar_grade(ruim, [fonte], [2019], tmp_path / "p.csv")
