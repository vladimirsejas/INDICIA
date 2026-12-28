"""Testes do perfil do trabalho, só com dados inventados."""
import pandas as pd
import pytest

from indicia import censo
from indicia.cli import main

COLUNAS = ["P0080", "P0090", "P0100", "P0111", "P0060", "P0181", "P0160", "P0770", "P0930",
           "P0940", "P0950", "P1020", "P1030", "P1040", "P1080"]


def inventar(pasta, colunas=COLUNAS):
    estado = pasta / "35"
    estado.mkdir(parents=True)
    linhas = []
    for c in range(200):
        base = ["3543907", f"A{c // 50}", f"{c:06d}", "10", 350033]
        # 3 ocupados (operador na indústria, formal), 1 desocupado, 1 fora da força, 1 criança
        for idade in (30, 40, 50):
            linhas.append(base + [idade, 1, 4 if idade == 50 else 3, 1, 1, 1, 1, 3, 8, idade * 100])
        linhas.append(base + [20, 2, 3, 1, "", 0, "", "", "", ""])
        linhas.append(base + [70, 2, 1, 0, "", "", "", "", "", ""])
        linhas.append(base + [8, 2, 1, "", "", "", "", "", "", ""])
    tabela = pd.DataFrame(linhas, columns=COLUNAS)[list(colunas)]
    tabela.to_csv(estado / "Pessoas_35_controlado.csv", sep=";", index=False)
    return pasta


@pytest.fixture(autouse=True)
def sem_internet(monkeypatch):
    monkeypatch.setattr(censo, "nomes_dos_municipios", lambda uf: {"3543907": "Rio Claro"})


def rodar(pasta, destino, municipios=""):
    return main(["censo", "--perfil", "--pasta", str(pasta), "--uf", "todos",
                 "--municipios", municipios, "--saida", str(destino), "--repeticoes", "20"])


def test_desemprego_idade_e_ocupacao(tmp_path):
    assert rodar(inventar(tmp_path / "c"), tmp_path / "s") == 0
    t = pd.read_csv(tmp_path / "s" / "perfil_35.csv", sep=";", decimal=",", encoding="utf-8-sig")
    assert set(t.nivel) == {"município", "região imediata"}
    cidade = t[t.nivel == "município"]
    total = cidade.query("recorte == 'força de trabalho' and categoria == 'Todos'").iloc[0]
    assert total.pessoas_estimadas == 10000 and total.forca_de_trabalho == 8000
    assert total.desocupados == 2000 and total.desocupacao_pct == 25
    assert total.participacao_pct == 80
    assert total.desocupacao_ic95_min <= 25 <= total.desocupacao_ic95_max
    jovens = cidade.query("categoria == '18 a 24 anos'").iloc[0]
    assert jovens.desocupacao_pct == 100
    formal = cidade.query("recorte == 'setor' and vinculo == 'Formal' "
                          "and setor == 'Indústrias de transformação'").iloc[0]
    assert formal.idade_media == 40 and formal.renda_media == 4000
    assert formal.previdencia_pct == 100 and formal.ocup_8_pct == 100
    assert formal.superior_pct == pytest.approx(33.33)


def test_cidade_escolhida_e_continua_de_onde_parou(tmp_path, capsys):
    pasta = inventar(tmp_path / "c")
    assert rodar(pasta, tmp_path / "s", "Rio Claro") == 0
    t = pd.read_csv(tmp_path / "s" / "perfil_35.csv", sep=";", encoding="utf-8-sig")
    assert set(t.nivel) == {"município"}
    assert rodar(pasta, tmp_path / "s", "Rio Claro") == 0
    assert "já existe, pulei" in capsys.readouterr().out


def test_coluna_que_falta_avisa_antes_de_ler(tmp_path, capsys):
    assert rodar(inventar(tmp_path / "c", COLUNAS[:-3]), tmp_path / "s") == 1
    assert "não tem as colunas" in capsys.readouterr().err
    assert not (tmp_path / "s").exists()
