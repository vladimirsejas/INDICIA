import json

import pandas as pd

from indicia import assistente as modulo


def _ibge(url, timeout):
    if "localidades" in url:
        return json.dumps([
            {"municipio-id": 3509502, "municipio-nome": "Campinas", "UF-sigla": "SP"},
        ]).encode("utf-8")
    ano = url.rstrip("/").split("/p/")[1]
    linhas = [
        {"NC": "Nível Territorial (Código)", "V": "Valor", "D1C": "Município (Código)",
         "D1N": "Município", "D2C": "Variável (Código)"},
        {"NC": "6", "V": ano, "D1C": "3509502", "D1N": "Campinas - SP", "D2C": "37"},
    ]
    if "/n6/all/" in url:
        linhas.append({"NC": "6", "V": "7", "D1C": "3543907", "D1N": "Rio Claro - SP", "D2C": "37"})
    return json.dumps(linhas).encode("utf-8")


def _rodar(tmp_path, respostas, http_get):
    fila = iter(respostas)
    saida = []
    modulo.assistente(input_fn=lambda _p: next(fila), output_fn=saida.append,
                      pasta=tmp_path, http_get=http_get)
    return "\n".join(saida)


def test_pib_de_varios_anos_e_cidade_em_um_arquivo_so(tmp_path):
    texto = _rodar(tmp_path, ["pib", "1", "campinas", "s", "2019 2021", "sair"], _ibge)
    cidade = pd.read_csv(tmp_path / "ibge_pib_campinas-sp_2019_2021.csv")
    assert cidade["reference_year"].tolist() == [2019, 2020, 2021]
    assert cidade["pib"].tolist() == [2019, 2020, 2021]
    assert "Campinas - SP em 2019: 2.019 mil reais (PIB)" in texto
    origem = json.loads(
        (tmp_path / "ibge_pib_campinas-sp_2019_2021.origem.json").read_text(encoding="utf-8"))
    assert len(origem["partes"]) == 3


def test_enter_baixa_o_ano_mais_recente_e_ano_errado_pergunta_de_novo(tmp_path):
    texto = _rodar(tmp_path, ["pib", "1", "1", "s", "1990", "", "sair"], _ibge)
    assert "Escreva anos entre 2002 e 2023" in texto
    assert pd.read_csv(tmp_path / "ibge_pib_cidades_2023.csv")["reference_year"].unique().tolist() == [2023]


def test_selic_com_anos_escolhidos(tmp_path):
    pedidos = []

    def bcb(url, timeout):
        pedidos.append(url)
        return json.dumps([{"data": "01/01/2015", "valor": "0.94"}]).encode("utf-8")

    _rodar(tmp_path, ["selic", "1", "s", "2015 2018", "sair"], bcb)
    assert "dataInicial=01/01/2015&dataFinal=31/12/2018" in pedidos[0]
    assert (tmp_path / "selic_mensal_2015_2018.csv").exists()


def test_respostas_de_ano():
    def anos(*respostas):
        fila = iter(respostas)
        return modulo._perguntar_anos("ibge_sidra_gdp_2022", lambda _p: next(fila), lambda _m: None)

    assert anos("todos") == (2002, 2023)
    assert anos("de 2021 até 2010") == (2010, 2021)
    assert anos("2015") == (2015, 2015)
    assert anos("não sei", "voltar") == "voltar"
    assert anos("sair") == "sair"


def _saude(tmp_path, monkeypatch, cidade):
    nomes = tmp_path / "nomes.csv"
    pd.DataFrame({
        "municipality_code": ["3543907"], "municipality_name": ["Rio Claro - SP"],
        "populacao": [200_000],
    }).to_csv(nomes, index=False)

    def baixar(argumentos, _http_get):
        if argumentos[1] == "ibge":
            return {"csv": str(nomes)}, False, None
        ano = int(argumentos[argumentos.index("--ano") + 1])
        if ano == 2010:
            return None, False, "ano não publicado"
        arquivo = tmp_path / f"datasus_sim_SP_{ano}.csv"
        pd.DataFrame({"CODMUNRES": ["354390", "350950"], "SEXO": ["1", "2"]}).to_csv(
            arquivo, index=False)
        return {"csv": str(arquivo), "rows": 2}, False, None

    monkeypatch.setattr(modulo, "_baixar", baixar)
    fila = iter(["1", "1", "SP", "2008 a 2011", "s", "1", cidade])
    entregues, saida = [], []
    modulo.assistente(input_fn=lambda _p: next(fila), output_fn=saida.append,
                      pasta=tmp_path, entregar=entregues.extend)
    return [a.name for a in entregues], "\n".join(saida)


def test_periodo_de_mortes_com_cidade_vira_um_arquivo_e_avisa_ano_que_faltou(tmp_path, monkeypatch):
    nomes, texto = _saude(tmp_path, monkeypatch, "Rio Claro")
    assert nomes[0] == "datasus_sim_SP_2008_2011_rio-claro-sp.csv"
    junto = pd.read_csv(tmp_path / nomes[0])
    assert junto["ano_do_arquivo"].tolist() == [2008, 2009, 2011]
    assert "Ficaram de fora os anos: 2010." in texto


def test_periodo_de_mortes_do_estado_entrega_um_arquivo_por_ano(tmp_path, monkeypatch):
    nomes, _ = _saude(tmp_path, monkeypatch, "")
    assert nomes[0] == "datasus_sim_SP_2008_2011.csv"
    for ano in (2008, 2009, 2011):
        assert f"datasus_sim_SP_{ano}.csv" in nomes


def test_ano_novo_publicado_pelo_ibge_passa_a_ser_oferecido():
    def fonte(url, timeout):
        assert url.endswith("/agregados/5938/periodos")
        return json.dumps([{"id": "2002"}, {"id": "2023"}, {"id": "2024"}]).encode("utf-8")

    faixa = modulo._faixa_de_anos("ibge_sidra_gdp_2022", fonte)
    assert faixa == (2002, 2024, (2024, 2024))
    fila = iter([""])
    assert modulo._perguntar_anos(
        "ibge_sidra_gdp_2022", lambda _p: next(fila), lambda _m: None, faixa) == (2024, 2024)


def test_sem_lista_do_ibge_valem_os_anos_conhecidos():
    def fora_do_ar(url, timeout):
        raise OSError("fora do ar")

    reserva = (2002, 2023, (2023, 2023))
    assert modulo._faixa_de_anos("ibge_sidra_gdp_2022", fora_do_ar) == reserva
    for resposta in (b"<html>", b"[]", b'{"erro": 1}'):
        assert modulo._faixa_de_anos("ibge_sidra_gdp_2022", lambda u, t, r=resposta: r) == reserva
