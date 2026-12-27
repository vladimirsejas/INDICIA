"""Fontes por município (TabNet, CNES, e-Gestor): respostas sintéticas, sem internet.

Sintético não valida a fonte real; a validação ao vivo está no README.
"""
import json

import pandas as pd
import pytest

from indicia.assistente import assistente
from indicia.catalog import default_catalog, group_catalog_by_theme
from indicia.cli import main
from indicia.connectors.cnes import ler_pagina
from indicia.connectors.tabnet import ler_prn
from indicia.data import DataValidationError
from indicia.dictionaries import column_definition, dictionaries_for
from indicia.fluxo import acquire_dataset
from indicia.history import load_history
from indicia.perfil import salvar_perfil
from indicia.presets import anos_de, montar_pedido


def _formulario(colunas=("Ano atendimento", "Tipo de Estabelecimento")):
    opcoes = "".join(f'<OPTION VALUE="{c.replace(" ", "_")}">{c}\n' for c in colunas)
    return f'''<FORM ACTION="/cgi/tabcgi.exe?x.def" METHOD=POST>
<SELECT NAME="Linha"><OPTION VALUE="Munic&iacute;pio" SELECTED>Munic&iacute;pio
<OPTION VALUE="Regi&atilde;o">Regi&atilde;o</SELECT>
<SELECT NAME="Coluna"><OPTION VALUE="--N&atilde;o-Ativa--">N&atilde;o ativa
{opcoes}</SELECT>
<SELECT NAME="Incremento"><OPTION VALUE="Qtd">Qtd.aprovada</SELECT>
<SELECT NAME="Arquivos"><OPTION VALUE="a1801.dbf">Jan/2018
<OPTION VALUE="a1712.dbf">Dez/2017
<OPTION VALUE="a1701.dbf">Jan/2017
<OPTION VALUE="a1612.dbf">Dez/2016</SELECT>
<SELECT name="listahidden1"><OPTION VALUE="x">x</SELECT>
<SELECT NAME="SProcedimento"><OPTION VALUE="TODAS_AS_CATEGORIAS__">Todas as categorias
<OPTION VALUE="1">0301060096 ATENDIMENTO EM UPA
<OPTION VALUE="2">0301060100 ATENDIMENTO ORTOPEDICO
<OPTION VALUE="3">0404030106 OUTRA COISA</SELECT>
</FORM>'''.encode("latin-1")


def _resposta(cabecalho, linhas, procedimento=""):
    tabela = [";".join(f'"{c}"' for c in cabecalho)] + [
        f'"{nome}";' + ";".join(valores) for nome, valores in linhas]
    return (f"<HTML>{procedimento}<PRE>\n" + "\n".join(tabela) + "\n&\n</PRE>").encode("latin-1")


class Fonte:
    """TabNet de mentira: GET devolve o formulário, POST devolve a tabela do procedimento."""

    def __init__(self, formulario=None):
        self.formulario = formulario or _formulario()
        self.envios = []

    def __call__(self, url, timeout, data=None):
        if data is None:
            return self.formulario
        corpo = data.decode("ascii")
        self.envios.append(corpo)
        codigo = "0301060096" if "SProcedimento=1" in corpo else "0301060100"
        return _resposta(
            ["Munic&iacute;pio", "2016", "2017", "2018", "Total"],
            [("350010 ADAMANTINA", ["5", "10", "-", "15"]),
             ("354390 RIO CLARO", ["-", "1.234", "7", "1.241"]),
             ("MUNICIPIO IGNORADO - SP", ["-", "1", "-", "1"]),
             ("Total", ["5", "1245", "7", "1257"])], codigo)


def _ler(caminho):
    return pd.read_csv(caminho, dtype=str, keep_default_na=False)


def _sia(pasta, fonte, **extra):
    _, pedido = montar_pedido("sia", {"uf": "SP", "anos": "2017-2018", "procedimento": "030106"})
    return acquire_dataset("tabnet", pasta, http_get=fonte, **{**pedido, **extra})


def test_cada_procedimento_separado_sem_preencher_o_travessao(tmp_path):
    fonte = Fonte()
    recibo = _sia(tmp_path, fonte)
    tabela = _ler(recibo["csv"])
    # só os que começam pelo código pedido; 0404030106 contém mas não começa
    assert sorted(set(tabela.procedimento_codigo)) == ["0301060096", "0301060100"]
    assert len(fonte.envios) == 2
    assert "Arquivos=a1801.dbf" in fonte.envios[0] and "a1612.dbf" not in fonte.envios[0]
    assert sorted(set(tabela.reference_year)) == ["2017", "2018"]
    rio = tabela[(tabela.municipality_code == "354390") & (tabela.reference_year == "2017")]
    assert list(rio.quantidade) == ["1234", "1234"]
    vazio = tabela[(tabela.municipality_code == "350010") & (tabela.reference_year == "2018")]
    assert set(vazio.quantidade) == {""} and set(vazio.quantidade_fonte) == {"-"}
    assert "MUNICIPIO IGNORADO - SP" in set(tabela.municipality_name[tabela.municipality_code == ""])
    origem = json.loads(open(recibo["provenance"], encoding="utf-8").read())
    assert origem["celulas_com_travessao"] == 4 and "legenda" in origem["travessao"]
    assert origem["colunas_fora_do_periodo"] == {"2016": 10.0}
    assert len(origem["respostas"]) == 2 and origem["parameters"]["filtros"]
    assert load_history(recibo["csv"])[-1]["kind"] == "download"
    brutas = list((tmp_path / ".indicia-cache" / "raw").rglob("*.html"))
    assert len(brutas) == 3  # o formulário e as duas respostas, como vieram


def test_resposta_guardada_e_reaproveitada(tmp_path):
    fonte = Fonte()
    primeiro = _sia(tmp_path, fonte)
    open(primeiro["provenance"], "rb").close()
    for chave in ("csv", "provenance"):
        __import__("os").remove(primeiro[chave])
    _sia(tmp_path, fonte)
    assert len(fonte.envios) == 2


@pytest.mark.parametrize("resposta,erro", [
    (b"<HTML>pagina de erro</HTML>", "n\u00e3o s\u00e3o os dados"),
    (_resposta(["Munic&iacute;pio", "2017", "Total"],
               [("354390 RIO CLARO", ["3", "3"]), ("Total", ["9", "9"])], "0301060096"),
     "n\u00e3o confere com o total"),
])
def test_resposta_ruim_nao_vira_tabela(tmp_path, resposta, erro):
    def fonte(url, timeout, data=None):
        return _formulario() if data is None else resposta

    with pytest.raises(DataValidationError, match=erro):
        _sia(tmp_path, fonte, filtros={"Procedimento": ["0301060096"]})
    assert not list(tmp_path.glob("*.csv"))


def test_entidade_html_e_desfeita_antes_de_separar():
    cabecalho, linhas = ler_prn(_resposta(["Munic&iacute;pio", "2017"], [("a", ["1"])]))
    assert cabecalho == ["Munic\u00edpio", "2017"] and linhas == [["a", "1"]]
    assert ler_prn(b"<HTML>Nenhum registro selecionado</HTML>") is None


def test_comando_pede_confirmacao_e_recusa_opcao_que_nao_existe(tmp_path, capsys):
    fonte = Fonte()
    argumentos = ["baixar", "sia", "--uf", "SP", "--anos", "2017", "--procedimento", "030106",
                  "--pasta", str(tmp_path)]
    assert main(argumentos, http_get=fonte, input_fn=lambda _p: "n") == 1
    assert not fonte.envios
    assert main(argumentos, http_get=fonte, input_fn=lambda _p: "s") == 0
    capsys.readouterr()
    argumentos[argumentos.index("030106")] = "999999"
    assert main(argumentos, http_get=fonte, input_fn=lambda _p: "s") == 1
    assert "N\u00e3o h\u00e1 '999999'" in capsys.readouterr().err


def test_anos():
    assert anos_de("2019, 2021-2022") == [2019, 2021, 2022]
    for ruim in ("19", "2022-2021", "dois mil"):
        with pytest.raises(DataValidationError):
            anos_de(ruim)


def test_cada_base_nova_tem_dicionario_e_o_resto_fica_sem_definicao(tmp_path):
    recibo = _sia(tmp_path, Fonte())
    texto = open(salvar_perfil(recibo["csv"])["relatorio"], encoding="utf-8").read()
    assert "quantidade: Qtd.aprovada no município de atendimento." in texto
    assert "local de atendimento" in texto
    for conjunto in ("tabnet_sia", "tabnet_populacao", "tabnet_cnes", "tabnet_regiao",
                     "tabnet_planos", "cnes_habilitacoes", "egestor_ab", "egestor_aps"):
        assert dictionaries_for(f"{conjunto}_0123abcd") == [conjunto]
    assert column_definition("egestor_aps_0123abcd", "qtCobertura") is None
    assert dictionaries_for("tabnet_0123abcd") == []


# ---------------------------------------------------------------- habilitações

def _pagina(codigo, unidades):
    linhas = "".join(
        f"<tr bgcolor='#ccc'><td>SP</td><td>{cnes}</td><td>"
        f"<a href=\"x.asp?VCo_Unidade={municipio}{cnes}&VListar=1\">UPA {cnes}</a>"
        "<!--<a href='velho'>velho</a>--></td><td>05/2019</td><td>12/2027</td><td></td>"
        "<td></td><td>00955107000193</td></tr>" for municipio, cnes in unidades)
    return (f"<font>Incentivos  - {codigo}- UPA DE TESTE</font><br><table>"
            f"<tr><td>UF</td></tr>{linhas}</table>").encode("latin-1")


def _cnes(url, timeout, data=None):
    if "VTipo=8201" in url:
        return _pagina("8201", [("354390", "0000001"), ("354390", "0000002")])
    if "VTipo=8204" in url:
        return _pagina("8204", [("354390", "0000001"), ("350010", "0000003")])
    numero = int(url.rsplit("/", 1)[1])
    return json.dumps({"codigo_municipio": {1: 354390, 2: 350010, 3: 350010}[numero]}).encode()


def test_habilitacoes_com_municipio_e_divergencia_registrada(tmp_path):
    recibo = acquire_dataset("habilitacoes", tmp_path, http_get=_cnes, codigos=["8204", "8201"])
    tabela = _ler(recibo["csv"])
    assert len(tabela) == 4 and set(tabela.cnes) == {"0000001", "0000002", "0000003"}
    assert set(tabela.competencia_inicial) == {"05/2019"}
    origem = json.loads(open(recibo["provenance"], encoding="utf-8").read())
    assert origem["estabelecimentos_distintos"] == 3
    assert origem["cnes_com_municipio_diferente_da_ficha"] == ["0000002"]
    assert "n\u00e3o data de inaugura\u00e7\u00e3o" in origem["cuidado"]


def test_pagina_de_outro_codigo_e_recusada():
    with pytest.raises(DataValidationError, match="t\u00edtulo"):
        ler_pagina(_pagina("8201", []), "8202")


# ---------------------------------------------------------------- atenção primária e SIDRA

def test_metodologias_da_atencao_primaria_nao_se_emendam(tmp_path):
    def egestor(url, timeout, data=None):
        vazio = "202012" in url
        return json.dumps([] if vazio else [{"coMunicipioIbge": "354390", "qtEsf": 1}]).encode()

    recibo = acquire_dataset("aps", tmp_path, http_get=egestor, serie="aps", anos=[2020, 2023])
    tabela = _ler(recibo["csv"])
    assert list(tabela.metodologia) == ["aps"] and list(tabela.reference_year) == ["2023"]
    origem = json.loads(open(recibo["provenance"], encoding="utf-8").read())
    assert origem["competencias_sem_registro"] == ["202012"]


def test_sidra_com_varios_anos_tem_uma_linha_por_municipio_e_ano(tmp_path):
    dados = [{"NC": "c", "D1C": "Munic\u00edpio (C\u00f3digo)", "D2C": "Vari\u00e1vel (C\u00f3digo)",
              "D3C": "Ano (C\u00f3digo)", "V": "Valor"}] + [
        {"NC": "6", "D1C": "3543907", "D1N": "Rio Claro", "D2C": "37", "D3C": ano, "V": "1"}
        for ano in ("2022", "2023")]
    recibo = acquire_dataset(
        "ibge", tmp_path, http_get=lambda u, t: json.dumps(dados).encode(), table="5938",
        variable="37", period="2022-2023", value_column="pib")
    assert list(_ler(recibo["csv"]).reference_year) == ["2022", "2023"]


# ---------------------------------------------------------------- telas

def test_menu_numerado_nao_mudou_e_cidades_entra_por_palavra():
    assert list(group_catalog_by_theme(default_catalog())) == ["Sa\u00fade", "Popula\u00e7\u00e3o", "Economia"]
    assert "Por munic\u00edpio" in group_catalog_by_theme(default_catalog(), por_municipio=True)


PERSONAS = {
    "secret\u00e1ria que aceita o sugerido": (
        ["cidades", "1", "SP", "", "", "s", "sair"], True),
    "erra o estado": (["cidades", "1", "XX", "2017", "", "voltar", "sair"], False),
    "desiste na pergunta": (["cidades", "1", "voltar", "sair"], False),
    "n\u00e3o quer baixar": (["cidades", "1", "SP", "2017", "", "n", "sair"], False),
    "quer sair no meio": (["cidades", "1", "SP", "sair"], False),
    "aperta enter sem estado": (["cidades", "1", "", "SP", "2017", "", "sim", "sair"], True),
    "volta da lista": (["cidades", "voltar", "sair"], False),
}


@pytest.mark.parametrize("persona", PERSONAS)
def test_persona_nas_telas_por_municipio(tmp_path, persona):
    roteiro, baixou = PERSONAS[persona]
    respostas = iter(roteiro)
    mensagens = []
    assistente(input_fn=lambda _p: next(respostas), output_fn=mensagens.append,
               pasta=tmp_path, http_get=Fonte())
    assert mensagens[-1] == "Assistente encerrado." and next(respostas, None) is None
    assert bool(list(tmp_path.glob("tabnet_sia_*.csv"))) is baixou


def test_o_exemplo_das_upas_usa_os_codigos_pedidos():
    import runpy
    from pathlib import Path

    exemplo = runpy.run_path(str(Path(__file__).parents[1] / "examples" / "upa" / "roteiro.py"))
    assert len(exemplo["QUALIFICADAS"].split(",")) == 13
    assert len(exemplo["HABILITADAS"].split(",")) == 8
    assert not set(exemplo["QUALIFICADAS"].split(",")) & set(exemplo["HABILITADAS"].split(","))
