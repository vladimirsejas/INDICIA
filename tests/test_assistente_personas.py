from pathlib import Path
"""Jornadas completas de pessoas sem conhecimento de programação."""

import pytest

from indicia.assistente import (
    PRIVACY_NOTICE,
    _ano_da_resposta,
    _consulta_cidade,
    _procurar,
    _sigla_do_estado,
    assistente,
)
from indicia.catalog import default_catalog


PERSONAS = [
    ("enfermeira", "quantas mortes houve em Rio Claro em 2021", "datasus_sim_uf_ano"),
    ("aposentado", "quero saber dos obitos", "datasus_sim_uf_ano"),
    ("estudante", "morreram quantas pessoas no estado", "datasus_sim_uf_ano"),
    ("vereador", "dados de mortalidade por favor", "datasus_sim_uf_ano"),
    ("agricultor", "mortes na minha cidade", "datasus_sim_uf_ano"),
    ("jornalista", "preciso de números de falecimentos", "datasus_sim_uf_ano"),
    ("professora", "quantos nascidos vivos teve", "datasus_sinasc_uf_ano"),
    ("agente de saúde", "quantos bebes nasceram", "datasus_sinasc_uf_ano"),
    ("gestor", "quero consultar natalidade", "datasus_sinasc_uf_ano"),
    ("estudante de enfermagem", "quantos nacimentos teve", "datasus_sinasc_uf_ano"),
    ("moradora", "quantos habitantes tem Rio Claro", "ibge_sidra_population_2022"),
    ("servidor municipal", "população do município", "ibge_sidra_population_2022"),
    ("comerciante", "quantas pessoas moram na cidade", "ibge_sidra_population_2022"),
    ("pesquisadora", "dados do censo populacional", "ibge_sidra_population_2022"),
    ("contador", "quero o pib do município", "ibge_sidra_gdp_2022"),
    ("vereador iniciante", "riqueza produzida na cidade", "ibge_sidra_gdp_2022"),
    ("economista leigo", "qual a taxa selci", "bcb_sgs_4390_2020_2024"),
    ("pequeno empresário", "quanto estão os juros", "bcb_sgs_4390_2020_2024"),
    ("dona de casa", "preço e índice da inflação", "ipea_precos12_ipca12"),
    ("jornalista local", "inflação mensal em porcentagem", "ipea_precos12_ipcag12"),
]


@pytest.mark.parametrize("persona, frase, dataset_id", PERSONAS)
def test_persona_leiga_encontra_fonte_e_consegue_voltar_ao_menu(persona, frase, dataset_id):
    catalog = default_catalog()
    encontrados = _procurar(catalog, frase)
    assert any(item.dataset_id == dataset_id for item in encontrados), persona

    respostas = iter([frase, "voltar", "sair"])
    mensagens = []
    assistente(input_fn=lambda _prompt: next(respostas), output_fn=mensagens.append)
    conversa = "\n".join(mensagens)
    registro = next(item for item in catalog if item.dataset_id == dataset_id)
    assert registro.name in conversa, persona
    assert mensagens[-1] == "Assistente encerrado.", persona


def test_microdados_explicam_registro_individual_e_preservam_alerta():
    assert "uma linha por registro individual, sem nome" in PRIVACY_NOTICE
    assert "Não tente identificar pessoas" in PRIVACY_NOTICE
    assert "reidentificar registros" in PRIVACY_NOTICE


def test_estado_pode_ser_informado_pelo_nome_ou_no_meio_de_uma_frase():
    assert _sigla_do_estado("São Paulo") == "SP"
    assert _sigla_do_estado("sou de Rio Claro, São Paulo") == "SP"
    assert _sigla_do_estado("quero dados do estado de Minas Gerais, por favor") == "MG"
    assert _sigla_do_estado("moro no RJ") == "RJ"


def test_ano_pode_ser_informado_com_palavras_ao_redor():
    assert _ano_da_resposta("quero o ano de 2021, por favor") == "2021"
    assert _ano_da_resposta("2020 mesmo") == "2020"
    assert _ano_da_resposta("não sei") is None


def test_nome_da_cidade_preserva_palavras_e_remove_estado_e_ano_separados():
    nomes = {
        "São Paulo": "sao paulo",
        "Rio de Janeiro": "rio de janeiro",
        "Juiz de Fora": "juiz de fora",
        "São José do Rio Preto": "sao jose do rio preto",
        "Santa Cruz do Sul": "santa cruz do sul",
        "Rio Claro": "rio claro",
    }
    for nome, esperado in nomes.items():
        assert _consulta_cidade(nome) == esperado, nome
    assert _consulta_cidade("a cidade de Rio Claro, São Paulo, em 2021") == "rio claro"
    assert _consulta_cidade("quero ver Campinas - SP, por favor") == "campinas"
    assert _consulta_cidade("em Ribeirão Preto no ano de 2022") == "ribeirao preto"


@pytest.mark.parametrize(
    "pedido",
    [
        "quero mortes por bairro em Rio Claro",
        "me dê o CPF das pessoas",
        "quero prever quantas mortes haverá",
    ],
)
def test_pedidos_fora_do_escopo_nao_prendem_e_oferecem_alternativa(pedido):
    respostas = iter([pedido, "sair"])
    mensagens = []
    assistente(input_fn=lambda _prompt: next(respostas), output_fn=mensagens.append)
    assert any("dados agregados por município" in item for item in mensagens)
    assert any("Exemplo: mortes em Rio Claro em 2021" in item for item in mensagens)
    assert mensagens[-1] == "Assistente encerrado."


@pytest.fixture
def arquivo_populacao(tmp_path, monkeypatch):
    import pandas as pd
    import indicia.assistente as modulo

    caminho = tmp_path / "ibge_sidra_population_2022.csv"
    pd.DataFrame(
        {
            "municipality_code": ["3550308", "3304557", "3136702", "3549805",
                                  "4316808", "3543907"],
            "municipality_name": [
                "São Paulo - SP", "Rio de Janeiro - RJ", "Juiz de Fora - MG",
                "São José do Rio Preto - SP", "Santa Cruz do Sul - RS", "Rio Claro (SP)",
            ],
            "populacao": [11400000, 6200000, 540000, 480000, 133000, 201000],
        }
    ).to_csv(caminho, index=False)

    import json

    tabela = pd.read_csv(caminho, dtype=str)
    lista = json.dumps([
        {"municipio-id": linha.municipality_code,
         "municipio-nome": linha.municipality_name.replace(" (SP)", "").split(" - ")[0],
         "UF-sigla": linha.municipality_name[-3:-1] if linha.municipality_name.endswith(")")
         else linha.municipality_name[-2:]}
        for linha in tabela.itertuples()
    ]).encode("utf-8")
    monkeypatch.setattr(modulo, "_http_get", lambda _url, _timeout: lista)

    def fake_download(argumentos, _http_get):
        if "--territorio" not in argumentos:
            return {"csv": str(caminho), "rows": 6,
                    "provenance": str(tmp_path / "origem.json")}, False, None
        codigo = argumentos[argumentos.index("--territorio") + 1]
        pasta = Path(argumentos[argumentos.index("--pasta") + 1])
        pasta.mkdir(parents=True, exist_ok=True)
        recorte = pasta / "cidade.csv"
        tabela[tabela["municipality_code"] == codigo].to_csv(recorte, index=False)
        origem = pasta / "cidade.origem.json"
        origem.write_text("{}", encoding="utf-8")
        return {"csv": str(recorte), "rows": 1, "provenance": str(origem)}, False, None

    monkeypatch.setattr(modulo, "_baixar", fake_download)
    return caminho


@pytest.mark.parametrize(
    "cidade, trecho",
    [
        ("São Paulo", "São Paulo - SP: 11.400.000 moradores"),
        ("Rio de Janeiro", "Rio de Janeiro - RJ: 6.200.000 moradores"),
        ("Juiz de Fora", "Juiz de Fora - MG: 540.000 moradores"),
        ("São José do Rio Preto", "São José do Rio Preto - SP: 480.000 moradores"),
        ("Santa Cruz do Sul", "Santa Cruz do Sul - RS: 133.000 moradores"),
        ("Rio Claro", "Rio Claro (SP): 201.000 moradores"),
    ],
)
def test_jornada_completa_pessoa_leiga_escolhe_e_localiza_cidade(
    cidade, trecho, arquivo_populacao, tmp_path
):
    respostas = iter(["2", "1", "2", cidade, "sim", "voltar", "sair"])
    mensagens = []
    assistente(
        input_fn=lambda _prompt: next(respostas),
        output_fn=mensagens.append,
        pasta=tmp_path,
    )
    assert any("Arquivo salvo em:" in item for item in mensagens)
    assert any(trecho in item for item in mensagens), cidade
    assert mensagens[-1] == "Assistente encerrado."
    assert arquivo_populacao.exists()


def test_jornada_completa_cidade_inexistente_permite_voltar_sem_travar(
    arquivo_populacao, tmp_path
):
    respostas = iter(["2", "1", "2", "Cidade que não existe", "voltar", "voltar", "sair"])
    mensagens = []
    assistente(
        input_fn=lambda _prompt: next(respostas),
        output_fn=mensagens.append,
        pasta=tmp_path,
    )
    assert any("Não achei essa cidade" in item for item in mensagens)
    assert any("Voltando à seleção do catálogo." in item for item in mensagens)
    assert mensagens[-1] == "Assistente encerrado."


def test_jornada_datasus_aceita_estado_por_nome_e_recupera_ano_errado():
    respostas = iter(["1", "1", "São Paulo", "ano 1890", "2021", "voltar", "sair"])
    mensagens = []
    assistente(input_fn=lambda _prompt: next(respostas), output_fn=mensagens.append)
    texto = "\n".join(mensagens)
    assert "UF brasileira válida" not in texto
    assert "ano válido" in texto
    assert "Voltando à seleção do catálogo." in texto
    assert mensagens[-1] == "Assistente encerrado."


def test_jornada_datasus_arquivo_ja_baixado_nao_prende_e_pode_sair(
    tmp_path, monkeypatch
):
    import pandas as pd
    import indicia.fluxo as fluxo_module
    from types import SimpleNamespace
    from indicia.connectors.datasus import PySUSSimConnector

    frame = pd.DataFrame({"DTOBITO": ["01012021"]})

    class FileBag:
        paths = ["C:/pysus-cache/DOSP2021.parquet"]

    def sim(state, year, *, as_dataframe=False, download=True):
        return frame.copy() if as_dataframe else FileBag()

    monkeypatch.setattr(
        fluxo_module,
        "PySUSSimConnector",
        lambda store: PySUSSimConnector(
            store, pysus_module=SimpleNamespace(ftp=SimpleNamespace(sim=sim))
        ),
    )
    monkeypatch.setattr("indicia.connectors.datasus.metadata.version", lambda _name: "2.12.4")

    respostas = iter(["1", "1", "São Paulo", "2021", "sim", "voltar",
                      "1", "1", "SP", "2021", "sim", "sair"])
    mensagens = []
    assistente(
        input_fn=lambda _prompt: next(respostas),
        output_fn=mensagens.append,
        pasta=tmp_path,
    )
    assert any("Você já tinha baixado este arquivo" in item for item in mensagens)
    assert mensagens[-1] == "Assistente encerrado."


def test_jornada_datasus_permite_voltar_na_escolha_de_estado_e_sair():
    respostas = iter(["1", "1", "voltar", "sair"])
    mensagens = []
    assistente(input_fn=lambda _prompt: next(respostas), output_fn=mensagens.append)
    assert any("Voltando à seleção do catálogo." in item for item in mensagens)
    assert mensagens[-1] == "Assistente encerrado."


def test_jornada_comando_sair_no_menu_e_em_busca_encerra_sem_excecao():
    for respostas in (["sair"], ["2", "sair"], ["2", "1", "sair"]):
        fila = iter(respostas)
        mensagens = []
        assistente(input_fn=lambda _prompt: next(fila), output_fn=mensagens.append)
        assert mensagens[-1] == "Assistente encerrado."


def test_nome_de_cidade_com_de_no_meio_nao_e_apagado():
    assert _consulta_cidade("Rio de Janeiro") == "rio de janeiro"
    assert _consulta_cidade("Juiz de Fora") == "juiz de fora"
    assert _consulta_cidade("São José do Rio Preto") == "sao jose do rio preto"
