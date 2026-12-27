"""Retrato, cidades parecidas e as fontes novas, sem internet."""
import io
import json
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from indicia import parecidas, retrato
from indicia.assistente import assistente
from indicia.connectors.base import ConnectorResult
from indicia.connectors.inep import ler_planilha
from indicia.connectors.ipea import IpeadataConnector
from indicia.connectors.territorio import ler_ods
from indicia.data import DataValidationError
from indicia.presets import montar_pedido

CIDADES = [("3543907", "Rio Claro", "SP"), ("3538709", "Piracicaba", "SP"),
           ("3301900", "Itaboraí", "RJ"), ("3304409", "Rio Claro", "RJ")]


def _gravar(pasta: Path, nome: str, linhas: list[dict]) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(linhas).to_csv(pasta / f"{nome}.csv", index=False)
    (pasta / f"{nome}.origem.json").write_text(
        json.dumps({"institution": f"Fonte {nome}", "source_url": "https://exemplo"}),
        encoding="utf-8")


def _falso(provider, folder, **pedido):
    """Faz o papel do download: cada fonte escreve o mesmo formato que a de verdade."""
    folder = Path(folder)
    definicao = pedido.get("definicao", "")
    anos = pedido.get("anos") or [2021]
    if provider == "territorio" and pedido["tabela"] == "municipios":
        _gravar(folder, "ibge_municipios",
                [{"municipality_code": c, "municipality_name": n, "uf": u} for c, n, u in CIDADES])
    elif provider == "territorio":
        _gravar(folder, "ibge_vizinhos", [{"municipality_code": "3543907",
                                           "vizinho_codigo": "3538709",
                                           "vizinho_nome": "Piracicaba", "fronteira_km": "3"}])
    elif provider == "ibge":
        _gravar(folder, "pib", [{"municipality_code": c, "reference_year": "2021",
                                 "pib_mil_reais": str(1000 * (i + 1))}
                                for i, (c, _, _) in enumerate(CIDADES)])
    elif "popsvs" in definicao:
        _gravar(folder, "pop", [{"municipality_code": c[:6], "reference_year": str(a),
                                 "populacao": str(100 * (i + 1))}
                                for i, (c, _, _) in enumerate(CIDADES) for a in anos])
    elif "leiintbr" in definicao:
        # como a fonte: a cidade sem leito só aparece quando se pedem as linhas zeradas
        linhas = [{"municipality_code": c[:6], "reference_year": str(anos[0]),
                   "leitos": "50", "leitos_fonte": "50"} for c, _, _ in CIDADES[:3]]
        if pedido.get("zeradas"):
            linhas.append({"municipality_code": CIDADES[3][0][:6], "reference_year": str(anos[0]),
                           "leitos": "", "leitos_fonte": "-"})
        _gravar(folder, "leitos", linhas)
    elif "nvbr" in definicao:
        _gravar(folder, "nasc", [{"municipality_code": "354390", "reference_year": str(anos[0]),
                                  "nascidos_vivos": "0"}])
    else:
        raise DataValidationError("fonte fora do ar")
    return {}


@pytest.fixture
def sem_internet(monkeypatch):
    for modulo in (retrato, parecidas):
        monkeypatch.setattr(modulo, "acquire_dataset",
                            lambda provider, folder, http_get=None, avisar=None, **p:
                            _falso(provider, folder, **p))


def test_cidade_so_pelo_nome_oficial():
    tabela = pd.DataFrame(CIDADES, columns=["municipality_code", "municipality_name", "uf"])
    assert retrato.achar_cidade(tabela, "itaborai", "rj")["municipality_code"] == "3301900"
    assert retrato.achar_cidade(tabela, "Rio Claro", "RJ")["municipality_code"] == "3304409"
    with pytest.raises(DataValidationError, match="Você quis dizer: Piracicaba"):
        retrato.achar_cidade(tabela, "Pirassicaba", "SP")
    with pytest.raises(DataValidationError, match="estado"):
        retrato.achar_cidade(tabela, "Rio Claro", "XX")


def test_retrato_marca_o_que_falta_e_nunca_vira_zero(tmp_path, sem_internet):
    feito = retrato.montar_retrato("Rio Claro", "SP", [2020, 2021], tmp_path,
                                   blocos=["populacao", "nascidos", "dengue"])
    tabela = pd.read_csv(feito["tabela"], dtype=str, keep_default_na=False).set_index("indicador")
    assert list(tabela.loc["populacao", ["2020", "2021"]]) == ["100", "100"]
    assert list(tabela.loc["nascidos vivos", ["2020", "2021"]]) == ["0", ""]
    assert "sem dado em 2021" in feito["texto"]
    assert "dengue" in feito["faltas"] and "NÃO VEIO" in feito["texto"]
    assert "Cidades vizinhas: Piracicaba." in feito["texto"]
    assert "Fonte pop" in tabela.loc["populacao", "fonte"]
    segunda = retrato.montar_retrato("Rio Claro", "SP", [2020, 2021], tmp_path,
                                     blocos=["populacao"])
    assert segunda["tabela"] != feito["tabela"]  # não sobrescreve


def test_bloco_desconhecido_e_recusado(tmp_path, sem_internet):
    with pytest.raises(DataValidationError, match="Opções"):
        retrato.montar_retrato("Rio Claro", "SP", [2021], tmp_path, blocos=["chuva"])


def test_parecidas_mostra_criterios_e_deixa_mudar(tmp_path, sem_internet):
    feito = parecidas.achar_parecidas("Rio Claro", "SP", tmp_path, criterios=("populacao",),
                                      quantas=2)
    assert [c["municipality_name"] for c in feito["cidades"]] == [
        "Rio Claro", "Piracicaba", "Itaboraí"]
    assert "número de habitantes (1)" in feito["texto"]
    so_sp = parecidas.achar_parecidas("Rio Claro", "SP", tmp_path, mesma="uf",
                                      criterios=("populacao", "pib_por_pessoa"),
                                      pesos={"populacao": 3})
    assert [c["uf"] for c in so_sp["cidades"]] == ["SP", "SP"]
    assert "(3)" in so_sp["texto"]


def test_parecidas_sem_dado_na_cidade_pedida_para(tmp_path):
    quadro = pd.DataFrame({"municipality_code": ["3543907", "3538709"], "uf": ["SP", "SP"],
                           "populacao": [None, 10.0]})
    with pytest.raises(DataValidationError, match="número de habitantes"):
        parecidas.ordenar(quadro, "3543907", ("populacao",))


def _ods(linhas: list[list[str]]) -> bytes:
    espaco = "urn:oasis:names:tc:opendocument:xmlns:"
    corpo = "".join(
        "<table:table-row>" + "".join(
            f"<table:table-cell><text:p>{v}</text:p></table:table-cell>" for v in linha)
        + "</table:table-row>" for linha in linhas)
    xml = (f'<office:document-content xmlns:office="{espaco}office:1.0" '
           f'xmlns:table="{espaco}table:1.0" xmlns:text="{espaco}text:1.0">'
           f"<table:table>{corpo}</table:table></office:document-content>")
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as z:
        z.writestr("content.xml", xml.encode("utf-8"))
    return saida.getvalue()


def test_ler_ods_sem_dependencia_nova():
    dados = _ods([["título"], ["CD_MUN", "CD_LIM"], ["3543907", "3538709"]])
    assert ler_ods(dados, "CD_LIM") == [{"CD_MUN": "3543907", "CD_LIM": "3538709"}]
    with pytest.raises(DataValidationError):
        ler_ods(dados, "OUTRA")


def test_ideb_sem_nota_fica_vazio():
    from openpyxl import Workbook

    livro = Workbook()
    livro.active.append(["Ministério da Educação"])
    livro.active.append(["CO_MUNICIPIO", "REDE", "VL_OBSERVADO_2021", "VL_OBSERVADO_2023"])
    livro.active.append([3543907, "Pública", "6,1", "-"])
    planilha, pacote = io.BytesIO(), io.BytesIO()
    livro.save(planilha)
    with zipfile.ZipFile(pacote, "w") as z:
        z.writestr("ideb.xlsx", planilha.getvalue())
    tabela = ler_planilha(pacote.getvalue(), set())
    assert tabela.ideb.iloc[0] == 6.1 and pd.isna(tabela.ideb.iloc[1])
    assert tabela.ideb_fonte.iloc[1] == "-"


def test_pedido_de_uma_cidade_so():
    _, pedido = montar_pedido("obitos", {"anos": "2023", "municipio": "3543907"})
    assert pedido["filtros"] == {"Município": ["354390"]}
    _, dengue = montar_pedido("dengue", {"anos": "2023", "municipio": "3543907", "mensal": True})
    assert dengue["filtros"] == {"Município de residência": ["354390"]}
    assert dengue["coluna"] == "Mês 1º Sintoma(s)"


def test_assistente_leva_um_leigo_ao_retrato(tmp_path, sem_internet, monkeypatch):
    monkeypatch.setattr(retrato, "BLOCOS", retrato.BLOCOS[:1])
    respostas = iter(["retrato", "Rio Claro", "SP", "2021", "s", "sair"])
    telas: list[str] = []
    assistente(input_fn=lambda _: next(respostas), output_fn=telas.append, pasta=tmp_path)
    assert any("RETRATO DE RIO CLARO (SP)" in t for t in telas)


@pytest.mark.parametrize("pedido", ["retrato", "parecidas", "grade", "pacote"])
def test_assistente_aceita_voltar_e_sair_nas_telas(tmp_path, pedido):
    respostas = iter([pedido, "voltar", pedido, "sair"])
    telas: list[str] = []
    assistente(input_fn=lambda _: next(respostas), output_fn=telas.append, pasta=tmp_path)
    assert telas[-1] == "Assistente encerrado."


def test_assistente_monta_grade_e_pacote(tmp_path, sem_internet):
    fonte = tmp_path / "pop.csv"
    fonte.write_text("municipality_code,reference_year,populacao\n3543907,2021,100\n",
                     encoding="utf-8")
    grade = tmp_path / "grade1.csv"
    respostas = iter(["grade", str(fonte), "n", "SP", "2021", "pacote", str(grade), "sair"])
    telas: list[str] = []
    assistente(input_fn=lambda _: next(respostas), output_fn=telas.append, pasta=tmp_path)
    assert grade.is_file()
    assert list(tmp_path.glob("*.zip")), telas


def test_bolsa_familia_so_os_municipios_e_anos_pedidos(tmp_path, monkeypatch):
    def serie(self, *, series_code, name=None):
        frame = pd.DataFrame({
            "date": ["2019-01-01T00:00:00-02:00", "2020-01-01T00:00:00-03:00"] * 2,
            "value": [1.0, 2.0, 3.0, 4.0], "territory_level": ["Municípios"] * 3 + ["Estados"],
            "territory_code": ["3543907", "3543907", "3538709", "35"]})
        return ConnectorResult(series_code, "IPEA", "u", {}, frame, {
            "file_sha256": "a", "file_size_bytes": 1, "served_from_cache": False,
            "acquisition_date_utc": "2026-12-27"})

    monkeypatch.setattr(IpeadataConnector, "fetch", serie)
    tabela = IpeadataConnector(None).fetch_municipal(anos=[2020], municipios=["3543907"]).frame
    assert tabela.to_dict("records") == [{"municipality_code": "3543907", "reference_year": 2020,
                                          "beneficios_dezembro": 2.0,
                                          "valor_dezembro_mil_reais": 2.0}]


def test_colunas_por_categoria_deixam_vazio_o_que_falta():
    linhas = pd.DataFrame({"municipality_code": ["3543907"] * 3,
                           "reference_year": ["2019", "2019", "2023"],
                           "rede": ["Municipal", "Estadual", "Municipal"],
                           "ideb": ["6,0".replace(",", "."), "7.0", "6.2"]})
    aberta = retrato._por_categoria(linhas, "rede", "ideb", "IDEB").set_index("reference_year")
    assert aberta.loc["2019", "IDEB: Estadual"] == 7.0
    assert pd.isna(aberta.loc["2023", "IDEB: Estadual"])


def test_cidade_sem_leito_entra_como_zero_declarado_pela_fonte(tmp_path, sem_internet):
    feito = parecidas.achar_parecidas("Rio Claro", "RJ", tmp_path,
                                      criterios=("leitos_por_mil",))
    assert len(feito["cidades"]) == 4
    assert "fora da comparação: 0." in feito["texto"] and "entra como zero" in feito["texto"]
    retrato_ = retrato.montar_retrato("Rio Claro", "RJ", [2021], tmp_path, blocos=["leitos"])
    tabela = pd.read_csv(retrato_["tabela"], dtype=str).set_index("indicador")
    assert tabela.loc["leitos de internacao", "2021"] == "0"


def test_so_o_travessao_vira_zero():
    df = pd.DataFrame({"leitos": ["", "", "3"], "leitos_fonte": ["-", "...", "3"]})
    assert list(retrato.zeros_declarados(df, "leitos").leitos) == ["0", "", "3"]
