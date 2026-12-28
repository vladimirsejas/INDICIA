"""Testes do comando censo, só com dados inventados."""
import numpy as np
import pandas as pd
import pytest

from indicia import censo
from indicia.cli import main
from indicia.data import DataValidationError


def inventar(pasta, separador=";", codigo="3543907", casas=200):
    estado = pasta / "35"
    estado.mkdir(parents=True)
    pessoas, domicilios = [], []
    for c in range(casas):
        area, casa = f"A{c // 50}", f"{c:06d}"
        domicilios.append([codigo, area, casa, "10,5", 3 if c % 4 == 0 else 1])
        pessoas.append([codigo, area, casa, "10,5", 30, 1 if c % 2 else 2, 3, 3000 if c % 2 else 1000])
        pessoas.append([codigo, area, casa, "10,5", 8, "", "", ""])
    pd.DataFrame(pessoas, columns=censo.PESSOAS).to_csv(
        estado / "Pessoas_35_controlado.csv", sep=separador, index=False)
    pd.DataFrame(domicilios, columns=censo.DOMICILIOS).to_csv(
        estado / "Domicilios_35_controlado.csv", sep=separador, index=False)
    return pasta


@pytest.fixture(autouse=True)
def sem_internet(monkeypatch):
    monkeypatch.setattr(censo, "nomes_dos_municipios", lambda uf: {"3543907": "Rio Claro"})


def rodar(pasta, saida, *extra):
    assert main(["censo", "--pasta", str(pasta), "--uf", "35", "--municipios", "Rio Claro",
                 "--saida", str(saida), *extra]) == 0
    return pd.read_csv(saida, sep=";", decimal=",", encoding="utf-8-sig")


@pytest.mark.parametrize("separador", [";", ","])
def test_valores_ponderados_e_intervalo(tmp_path, separador):
    tabela = rodar(inventar(tmp_path / "c", separador), tmp_path / "r.csv")
    linha = tabela.query("grupo == 'Todos os ocupados' and setor == 'Todos os setores'").iloc[0]
    assert linha.entrevistas == 200 and linha.pessoas_estimadas == 2100
    assert linha.media == 2000 and linha.municipio == "Rio Claro"
    assert linha.media_ic95_min < 2000 < linha.media_ic95_max
    assert linha.populacao_estimada == 4200
    assert linha.alugados_pct == 25
    formal = tabela.query("grupo == 'Formal' and setor == 'Indústrias de transformação'").iloc[0]
    assert formal.media == 3000 and formal.mediana == 3000
    assert (tmp_path / "r_metodo.txt").exists()


def test_grupo_pequeno_nao_e_divulgado(tmp_path):
    tabela = rodar(inventar(tmp_path / "c", casas=60), tmp_path / "r.csv")
    formal = tabela.query("grupo == 'Formal' and setor == 'Todos os setores'").iloc[0]
    assert np.isnan(formal.media) and np.isnan(formal.entrevistas)
    assert "não divulgado" in formal.observacao


def test_codigo_sem_uf_e_leitura_em_blocos(tmp_path, monkeypatch):
    monkeypatch.setattr(censo, "BLOCO", 7)
    pasta = inventar(tmp_path / "c", codigo="43907")
    arquivo = censo.arquivos_do_censo(pasta)["35"]["Pessoas"]
    tabela = censo.ler_em_blocos(arquivo, censo.PESSOAS, "35", ["3543907"], bloco=7)
    assert len(tabela) == 400 and set(tabela.municipio) == {"3543907"}


def test_nao_sobrescreve_e_explica_erros(tmp_path, capsys):
    pasta = inventar(tmp_path / "c")
    saida = tmp_path / "r.csv"
    saida.write_text("meu")
    base = ["censo", "--pasta", str(pasta), "--uf", "35", "--municipios", "", "--saida", str(saida)]
    assert main(base) == 1 and saida.read_text() == "meu"
    assert main(["censo", "--pasta", str(tmp_path), "--uf", "41", "--municipios", ""]) == 1
    assert "Estado não encontrado" in capsys.readouterr().err
    with pytest.raises(DataValidationError, match="Não reconheci"):
        censo.escolher_municipios("Cidade Que Não Há", {})


def test_pergunta_o_que_faltar(tmp_path, capsys):
    pasta = inventar(tmp_path / "c")
    respostas = iter([f'"{pasta}"', "35", ""])
    saida = tmp_path / "r.csv"
    assert main(["censo", "--saida", str(saida)], input_fn=lambda _: next(respostas)) == 0
    assert saida.exists()


def test_peso_sem_virgula_e_recusado(tmp_path):
    pasta = inventar(tmp_path / "c")
    arquivo = censo.arquivos_do_censo(pasta)["35"]["Pessoas"]
    arquivo.write_text(arquivo.read_text().replace("10,5", "1050000"))
    with pytest.raises(DataValidationError, match="pesos"):
        censo.ler_em_blocos(arquivo, censo.PESSOAS, "35", None)


def test_bootstrap_concorda_com_o_erro_teorico():
    gerador = np.random.default_rng(1)
    valores = gerador.normal(1000, 200, 2000)
    area = pd.Series(["a"] * 2000)
    casa = pd.Series([str(i) for i in range(2000)])
    medias = [np.average(valores, weights=f) for f in censo.replicas(area, casa, 800, 3)]
    assert np.std(medias) == pytest.approx(valores.std() / np.sqrt(2000), rel=0.15)
