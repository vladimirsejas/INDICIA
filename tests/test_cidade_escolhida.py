import gzip
import json

import pandas as pd

from indicia import assistente as modulo


LISTA = json.dumps([
    {"municipio-id": 3509502, "municipio-nome": "Campinas", "UF-sigla": "SP"},
    {"municipio-id": 3543907, "municipio-nome": "Rio Claro", "UF-sigla": "SP"},
    {"municipio-id": 3304409, "municipio-nome": "Rio Claro", "UF-sigla": "RJ"},
]).encode("utf-8")


def _perguntar(tmp_path, respostas, http_get=lambda _u, _t: LISTA):
    fila = iter(respostas)
    saida = []
    cidade = modulo._perguntar_cidade(tmp_path, lambda _p: next(fila), saida.append, http_get)
    return cidade, "\n".join(saida)


def test_nome_vira_codigo_sem_a_pessoa_saber(tmp_path):
    assert _perguntar(tmp_path, ["campinas"])[0] == ("Campinas - SP", "3509502")


def test_nome_repetido_em_dois_estados_pede_o_numero(tmp_path):
    cidade, texto = _perguntar(tmp_path, ["rio claro", "9", "2"])
    assert "1. Rio Claro - SP" in texto and "2. Rio Claro - RJ" in texto
    assert cidade == ("Rio Claro - RJ", "3304409")


def test_enter_e_brasil_nome_errado_pergunta_de_novo_e_falha_nao_prende(tmp_path):
    assert _perguntar(tmp_path, ["brasil"])[0] is None
    assert _perguntar(tmp_path, [""])[0] == "voltar"
    cidade, texto = _perguntar(tmp_path, ["xyz", "sair"])
    assert cidade == "sair" and "Não achei essa cidade" in texto

    def sem_internet(_url, _timeout):
        raise OSError("sem rede")

    cidade, texto = _perguntar(tmp_path / "outra", ["campinas", "brasil"], sem_internet)
    assert cidade is None and "Não consegui buscar os nomes" in texto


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


def test_lista_de_cidades_compactada_tambem_e_lida(tmp_path):
    cidade, _ = _perguntar(tmp_path, ["campinas"], lambda _u, _t: gzip.compress(LISTA))
    assert cidade == ("Campinas - SP", "3509502")


def test_pergunta_brasil_ou_cidade(tmp_path):
    def escolher(*respostas):
        fila = iter(respostas)
        saida = []
        valor = modulo._perguntar_brasil_ou_cidade(
            tmp_path, lambda _p: next(fila), saida.append, lambda _u, _t: LISTA)
        return valor, "\n".join(saida)

    campinas = ("Campinas - SP", "3509502")
    for brasil in ("1", "um", "1.", "opção 1", "brasil", "Brasil inteiro", "tudo"):
        assert escolher(brasil)[0] is None
    assert escolher("2", "campinas")[0] == campinas
    assert escolher("dois", "campinas")[0] == campinas
    assert escolher("não")[0] == "voltar"
    assert escolher("campinas")[0] == campinas
    assert escolher("2", "voltar", "1")[0] is None
    valor, texto = escolher("", "não sei", "sair")
    assert valor == "sair" and "Escreva 1 ou 2" in texto
