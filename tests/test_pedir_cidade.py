"""O leigo na pergunta da cidade: assunto, nome sem acento e nome errado."""
from pathlib import Path

import pandas as pd
import pytest

from indicia import assistente as modulo
from indicia import retrato

CIDADES = [("3543907", "Rio Claro", "SP"), ("3304409", "Rio Claro", "RJ"),
           ("3538709", "Piracicaba", "SP"), ("3548906", "São Carlos", "SP"),
           ("2930006", "Saúde", "BA")]
TABELA = pd.DataFrame(CIDADES, columns=["municipality_code", "municipality_name", "uf"])


def conversar(monkeypatch, tmp_path, respostas):
    """Roda o retrato pelo assistente; devolve a conversa e o que foi baixado."""
    telas: list[str] = []
    baixados: list[tuple] = []
    fila = iter(respostas)

    def perguntar(pergunta):
        resposta = next(fila)
        telas.append(f"{pergunta}{resposta}")
        return resposta

    def montar(nome, uf, anos, destino, **_):
        baixados.append((nome, uf, anos))
        return {"texto": "RETRATO", "tabela": "t.csv", "resumo": "r.txt", "auditoria": "a.txt"}

    monkeypatch.setattr(modulo, "tabela_de_municipios", lambda *_: TABELA)
    monkeypatch.setattr(modulo, "montar_retrato", montar)
    modulo.assistente(input_fn=perguntar, output_fn=telas.append, pasta=tmp_path)
    return "\n".join(telas), baixados


def test_explica_antes_de_perguntar(monkeypatch, tmp_path):
    tela, _ = conversar(monkeypatch, tmp_path, ["retrato", "sair"])
    assert tela.index("todos os assuntos vêm juntos") < tela.index("Nome da cidade")
    assert "Rio Claro" in tela


@pytest.mark.parametrize("assunto", ["ESCOLAS", "saúde", "Economia", "emprego", "população",
                                     "as contas públicas"])
def test_assunto_e_explicado_e_a_pergunta_se_repete(monkeypatch, tmp_path, assunto):
    respostas = ["retrato", assunto]
    if assunto == "saúde":  # também é uma cidade: só se descobre depois do estado
        respostas.append("SP")
        respostas += ["Rio Claro"]
    else:
        respostas += ["Rio Claro", "SP"]
    tela, baixados = conversar(monkeypatch, tmp_path, respostas + ["2021", "s", "sair"])
    assert f'"{assunto}" é um assunto' in tela
    assert baixados == [("Rio Claro", "SP", [2021])]


def test_cidade_chamada_saude_continua_valendo(monkeypatch, tmp_path):
    _, baixados = conversar(monkeypatch, tmp_path,
                            ["retrato", "saude", "BA", "2021", "s", "sair"])
    assert baixados[0][:2] == ("Saúde", "BA")


def test_nome_sem_acento_e_em_maiusculas(monkeypatch, tmp_path):
    _, baixados = conversar(monkeypatch, tmp_path,
                            ["retrato", "SAO CARLOS", "são paulo", "2021", "s", "sair"])
    assert baixados[0][:2] == ("São Carlos", "SP")


def test_erro_de_digitacao_vira_lista_numerada(monkeypatch, tmp_path):
    tela, baixados = conversar(monkeypatch, tmp_path,
                               ["retrato", "Pirassicaba", "SP", "1", "2021", "s", "sair"])
    assert "1. Piracicaba (SP)" in tela
    assert tela.index("1. Piracicaba") < tela.index("Quais anos")
    assert baixados[0][:2] == ("Piracicaba", "SP")


def test_na_lista_da_para_escrever_outra_cidade(monkeypatch, tmp_path):
    _, baixados = conversar(monkeypatch, tmp_path,
                            ["retrato", "Pirassicaba", "SP", "Rio Claro", "2021", "s", "sair"])
    assert baixados[0][:2] == ("Rio Claro", "SP")


def test_estado_errado_oferece_o_estado_certo(monkeypatch, tmp_path):
    tela, baixados = conversar(monkeypatch, tmp_path,
                               ["retrato", "Piracicaba", "RJ", "1", "2021", "s", "sair"])
    assert "1. Piracicaba (SP)" in tela and baixados[0][:2] == ("Piracicaba", "SP")


def test_nome_sem_nada_parecido_pergunta_de_novo_sem_ir_ao_menu(monkeypatch, tmp_path):
    tela, baixados = conversar(monkeypatch, tmp_path,
                               ["retrato", "xyzw", "SP", "Rio Claro", "2021", "s", "sair"])
    assert "Escreva outro nome" in tela and baixados[0][:2] == ("Rio Claro", "SP")
    assert tela.count("Temas disponíveis") == 2  # o do início e o de depois do retrato


def test_nada_e_baixado_se_desistir_na_cidade(monkeypatch, tmp_path):
    _, baixados = conversar(monkeypatch, tmp_path, ["retrato", "Pirassicaba", "SP", "sair"])
    assert baixados == []


def test_cidades_parecidas_usa_a_mesma_pergunta(monkeypatch, tmp_path):
    tela, _ = conversar(monkeypatch, tmp_path,
                        ["parecidas", "ESCOLAS", "Pirassicaba", "SP", "sair"])
    assert '"ESCOLAS" é um assunto' in tela and "1. Piracicaba (SP)" in tela


@pytest.mark.parametrize("pergunta", ["_perguntar_cidade", "_cidade_do_estado"])
def test_os_outros_fluxos_tambem(monkeypatch, tmp_path: Path, pergunta):
    lista = pd.DataFrame({"municipality_code": [c for c, _, _ in CIDADES],
                          "municipality_name": [f"{n} - {u}" for _, n, u in CIDADES]})
    telas: list[str] = []
    fila = iter(["ESCOLAS", "Pirassicaba", "1"])
    if pergunta == "_perguntar_cidade":
        monkeypatch.setattr(modulo, "_ler_lista_de_cidades",
                            lambda _: lista.to_dict("records"))
        achou = modulo._perguntar_cidade(tmp_path, lambda _: next(fila), telas.append,
                                         lambda *_: b"x")
        assert achou == ("Piracicaba - SP", "3538709")
    else:
        csv = tmp_path / "ibge.csv"
        lista[lista.municipality_name.str.endswith("SP")].to_csv(csv, index=False)
        monkeypatch.setattr(modulo, "_baixar", lambda *_: ({"csv": str(csv)}, False, None))
        achou = modulo._cidade_do_estado("SP", tmp_path, lambda _: next(fila), telas.append, None)
        assert achou == ("Piracicaba - SP", "353870")
    assert any("é um assunto" in t for t in telas)
    assert "1. Piracicaba - SP" in telas


def test_linha_de_comando_tambem_explica():
    with pytest.raises(retrato.DataValidationError, match="é um assunto"):
        retrato.achar_cidade(TABELA, "ESCOLAS", "SP")
