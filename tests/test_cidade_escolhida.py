import json

import pandas as pd

from indicia import assistente as modulo


def _tabela(tmp_path):
    csv = tmp_path / "populacao.csv"
    pd.DataFrame({
        "municipality_code": ["3509502", "3543907", "3304409"],
        "municipality_name": ["Campinas - SP", "Rio Claro - SP", "Rio Claro - RJ"],
        "populacao": [1139047, 200000, 17000],
    }).to_csv(csv, index=False)
    (tmp_path / "populacao.origem.json").write_text('{"fonte": "IBGE"}', encoding="utf-8")
    return csv


def _consultar(csv, respostas):
    fila = iter(respostas)
    saida = []
    caminho = modulo._consultar_cidades(str(csv), lambda _p: next(fila), saida.append)
    return caminho, "\n".join(saida)


def test_nome_da_cidade_gera_arquivo_so_dela_com_comprovante(tmp_path):
    csv = _tabela(tmp_path)
    caminho, _ = _consultar(csv, ["campinas"])
    assert pd.read_csv(caminho)["municipality_name"].tolist() == ["Campinas - SP"]
    origem = json.loads(open(caminho[:-4] + ".origem.json", encoding="utf-8").read())
    assert origem["recorte_de"] == "populacao.csv"
    assert origem["origem_do_arquivo_completo"] == {"fonte": "IBGE"}
    assert len(pd.read_csv(csv)) == 3  # o completo não muda


def test_nome_repetido_em_dois_estados_pede_o_numero(tmp_path):
    caminho, texto = _consultar(_tabela(tmp_path), ["rio claro", "9", "2"])
    assert "1. Rio Claro - SP" in texto and "2. Rio Claro - RJ" in texto
    assert pd.read_csv(caminho)["municipality_name"].tolist() == ["Rio Claro - RJ"]
    assert caminho.endswith("populacao_rio-claro-rj.csv")


def test_enter_fica_com_o_brasil_inteiro_e_nome_errado_pergunta_de_novo(tmp_path):
    csv = _tabela(tmp_path)
    assert _consultar(csv, [""])[0] is None
    caminho, texto = _consultar(csv, ["xyz", ""])
    assert caminho is None and "Não achei essa cidade" in texto
    assert _consultar(csv, ["sair"])[0] == "sair"
    assert list(tmp_path.glob("populacao_*")) == []


def test_saude_entrega_so_as_linhas_da_cidade(tmp_path, monkeypatch):
    dados = tmp_path / "sim.csv"
    pd.DataFrame({"CODMUNRES": ["350950", "354390", "350950"], "SEXO": ["1", "2", "2"]}).to_csv(
        dados, index=False)
    nomes = tmp_path / "nomes.csv"
    pd.DataFrame({
        "municipality_code": ["3509502", "3543907"],
        "municipality_name": ["Campinas - SP", "Rio Claro - SP"],
        "populacao": [100, 200],
    }).to_csv(nomes, index=False)
    monkeypatch.setattr(modulo, "_baixar", lambda *_a, **_k: ({"csv": str(nomes)}, False, None))
    fila = iter(["Campinas", "s"])
    caminho = modulo._contar_na_cidade(
        dados, "sim", "SP", 2022, tmp_path, lambda _p: next(fila), lambda _m: None, None)
    recorte = pd.read_csv(caminho, dtype=str)
    assert recorte["CODMUNRES"].tolist() == ["350950", "350950"]
    assert recorte["SEXO"].tolist() == ["1", "2"]
