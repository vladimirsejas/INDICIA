"""Catálogo curado de fontes estatísticas públicas e comandos de aquisição."""
from dataclasses import asdict, dataclass

from .presets import fichas as _fichas_tabnet
import shlex
import json
from pathlib import Path
import unicodedata


@dataclass(frozen=True)
class DatasetRecord:
    dataset_id: str
    institution: str
    name: str
    description: str
    source_url: str
    temporal_coverage: str
    territorial_coverage: str
    observation_unit: str
    acquisition_date: str
    version: str
    file_identifier: str
    known_limitations: tuple[str, ...]
    access_conditions: str
    code: str = ""
    download_command: str = ""
    live_tested: bool = False
    official_url: str = ""
    theme: str = ""
    source: str = ""
    parameters: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        """Gera o comando legado a partir dos campos estruturados da fonte."""
        if not self.source:
            return
        tokens = ["indicia", "baixar", *self.source.split()]
        for name, value in self.parameters:
            tokens.extend([f"--{name}", str(value)])
        object.__setattr__(self, "download_command", shlex.join(tokens))


# "Por município" não recebe número no assistente (mudaria os que as pessoas já usam): entra por palavra
POR_MUNICIPIO = "Por município"
THEME_ORDER = ("Saúde", "População", "Economia")


def group_catalog_by_theme(records: list[DatasetRecord], *,
                          por_municipio: bool = False) -> dict[str, list[DatasetRecord]]:
    """Group catalog records in the canonical theme order, omitting empty themes."""
    return {
        theme: [record for record in records if record.theme == theme]
        for theme in (*THEME_ORDER, *((POR_MUNICIPIO,) if por_municipio else ()))
        if any(record.theme == theme for record in records)
    }


def _normalize_search(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(character for character in decomposed if not unicodedata.combining(character))


NAO_VERIFICADO = "não verificado"
_METADADOS_SIDRA = "https://servicodados.ibge.gov.br/api/v3/agregados/{}/metadados"
_METADADOS_IPEA = "http://www.ipeadata.gov.br/api/odata4/Metadados('{}')"

# Só entra aqui o que foi lido na própria fonte, na data indicada.
CONFIRMADO: dict[str, dict[str, str]] = {
    "datasus_sim_uf_ano": {
        "responsavel": "Ministério da Saúde — DATASUS", "periodicidade": "anual",
        "periodo": "o programa aceita anos a partir de 1979; varia por estado",
        "territorio": "Brasil, um estado (UF) por vez",
        "verificado_em": "25/12/2026",
        "fonte": "https://github.com/AlertaDengue/PySUS/blob/main/docs/source/guides/ducklake.rst"},
    "datasus_sinasc_uf_ano": {
        "responsavel": "Ministério da Saúde — DATASUS", "periodicidade": "anual",
        "periodo": "o programa aceita anos a partir de 1994; varia por estado",
        "territorio": "Brasil, um estado (UF) por vez",
        "verificado_em": "25/12/2026",
        "fonte": "https://github.com/AlertaDengue/PySUS/blob/main/docs/source/guides/ducklake.rst"},
    "ibge_sidra_population_2022": {
        "responsavel": "IBGE", "periodicidade": "anual", "periodo": "2022",
        "territorio": "Brasil, grandes regiões, estados e municípios",
        "verificado_em": "25/12/2026", "fonte": _METADADOS_SIDRA.format("4709")},
    "ibge_sidra_gdp_2022": {
        "responsavel": "IBGE", "periodicidade": "anual", "periodo": "2002 a 2023",
        "territorio": "Brasil, grandes regiões, estados, municípios e outros recortes (N8, N9)",
        "verificado_em": "25/12/2026", "fonte": _METADADOS_SIDRA.format("5938")},
    "ibge_sidra_population_gdp_2022": {
        "responsavel": "IBGE", "periodicidade": "anual", "periodo": "2022",
        "territorio": "Brasil, grandes regiões, estados e municípios",
        "verificado_em": "25/12/2026",
        "fonte": f"{_METADADOS_SIDRA.format('4709')} e {_METADADOS_SIDRA.format('5938')}"},
    "bcb_sgs_4390_2020_2024": {
        "responsavel": "Banco Central do Brasil/Demab", "periodicidade": "mensal",
        "periodo": "desde 31/07/1986", "territorio": "Brasil (taxa nacional)",
        "verificado_em": "25/12/2026",
        "fonte": "https://dadosabertos.bcb.gov.br/dataset/4390-taxa-de-juros---selic-acumulada-no-mes"},
    "ipea_precos12_ipca12": {
        "responsavel": "IPEA (fonte primária: IBGE/SNIPC)", "periodicidade": "mensal",
        "verificado_em": "25/12/2026", "fonte": _METADADOS_IPEA.format("PRECOS12_IPCA12")},
    "ipea_precos12_ipcag12": {
        "responsavel": "IPEA (fonte primária: IBGE/SNIPC)", "periodicidade": "mensal",
        "verificado_em": "25/12/2026", "fonte": _METADADOS_IPEA.format("PRECOS12_IPCAG12")},
}


def ficha(record: DatasetRecord) -> dict[str, str]:
    """Responsável, periodicidade, período, território e data da verificação de uma base."""
    campos = ("responsavel", "periodicidade", "periodo", "territorio", "verificado_em", "fonte")
    conhecido = CONFIRMADO.get(record.dataset_id, {})
    return {campo: conhecido.get(campo, NAO_VERIFICADO) for campo in campos}


def linhas_da_ficha(record: DatasetRecord) -> list[str]:
    f = ficha(record)
    return [f"Responsável: {f['responsavel']} | Periodicidade: {f['periodicidade']}",
            f"Período: {f['periodo']} | Território: {f['territorio']}",
            f"Limitação: {record.known_limitations[0] if record.known_limitations else NAO_VERIFICADO}",
            f"Verificado na fonte em: {f['verificado_em']}"]


_SIM, _AVISO = "datasus_sim_uf_ano", ("Aqui há mortes, não casos de {}: a causa de cada morte "
                                      "vem na coluna CAUSABAS.")
# palavra comum -> (bases, aviso do que a base NÃO tem)
PALAVRAS_COMUNS: dict[str, tuple[tuple[str, ...], str]] = {
    "dengue": ((_SIM,), _AVISO.format("dengue")),
    "cancer": ((_SIM,), _AVISO.format("câncer")),
    "populacao": (("ibge_sidra_population_2022", "ibge_sidra_population_gdp_2022"), ""),
    "inflacao": (("ipea_precos12_ipcag12", "ipea_precos12_ipca12"), ""),
}


_RECHEIO = {"a", "o", "de", "da", "do", "das", "dos", "em", "por", "para", "casos", "caso", "mortes",
            "dados", "sobre", "quero", "saber", "ver", "qual", "quantos", "quantas", "tem"}


def _palavras(query: str) -> list[str]:
    return _normalize_search(query).replace("?", " ").replace(",", " ").split()


def aviso_da_busca(query: str) -> str:
    return " ".join(PALAVRAS_COMUNS[p][1] for p in _palavras(query)
                    if p in PALAVRAS_COMUNS and PALAVRAS_COMUNS[p][1])


def search_catalog(records: list[DatasetRecord], query: str) -> list[DatasetRecord]:
    """Search catalog words without case or diacritic sensitivity."""
    terms = _normalize_search(query).split()
    if not terms:
        return []
    # o atalho só vale quando a pergunta é sobre aquela palavra ("população e PIB" não é)
    assunto = [p for p in _palavras(query) if p not in _RECHEIO]
    for palavra in assunto if len(assunto) == 1 else []:
        if palavra in PALAVRAS_COMUNS:
            rota = PALAVRAS_COMUNS[palavra][0]
            achados = sorted((r for r in records if r.dataset_id in rota),
                             key=lambda r: rota.index(r.dataset_id))
            if achados:
                return achados
    matches = []
    for record in records:
        searchable = _normalize_search(" ".join((
            record.dataset_id, record.institution, record.name, record.description,
            record.code, record.file_identifier, record.theme,
        )))
        if all(term in searchable for term in terms):
            matches.append(record)
    return matches


def default_catalog() -> list[DatasetRecord]:
    """Return explicit source metadata; live-tested flags apply only to exact queries."""
    return [
        DatasetRecord(
            "datasus_sim_uf_ano", "Ministério da Saúde — DATASUS",
            "Óbitos do Sistema de Informações sobre Mortalidade (SIM) por UF e ano",
            "Microdados públicos de mortalidade do SIM, consultados por UF e ano via PySUS. As colunas são preservadas como retornadas pelo PySUS; o INDICIA não decodifica, renomeia, recodifica ou transforma variáveis. São microdados: não tente identificar pessoas nem cruzar informações para reidentificação.",
            "https://github.com/AlertaDengue/PySUS/blob/main/docs/source/guides/ducklake.rst",
            "A partir de 1979; disponibilidade depende da UF e do ano; espelho em nuvem S3 via PySUS DuckLake",
            "Brasil; uma UF por consulta", "registro individual de óbito (microdado)",
            "25/12/2026", "PySUS >= 2.12.4; API pysus.ftp.sim; espelho DuckLake/S3",
            "SIM:DO:UF:ANO; arquivo esperado DO{UF}{ANO}.parquet",
            ("Testado ao vivo só em alguns estados e anos; a disponibilidade e a completude variam.",
             "Microdados potencialmente sensíveis; não tente identificar pessoas.",
             "O CSV preserva os nomes e valores das colunas retornadas pelo PySUS."),
            "Dados públicos do DATASUS. Respeitar a finalidade estatística, a privacidade e as regras aplicáveis; não tentar identificar pessoas.",
            code="SIM — óbitos por UF e ano",
            source="datasus sim",
            parameters=(("uf", "AC"), ("ano", "2022"), ("pasta", "./dados")),
            live_tested=True,
            official_url="https://datasus.saude.gov.br/mortalidade-desde-1996-pela-cid-10",
            theme="Saúde",
        ),
        DatasetRecord(
            "datasus_sinasc_uf_ano", "Ministério da Saúde — DATASUS",
            "Nascidos vivos do Sistema de Informações sobre Nascidos Vivos (SINASC) por UF e ano",
            "Microdados públicos de nascidos vivos do SINASC, consultados por UF e ano via PySUS DuckLake (espelho em nuvem S3). As colunas são preservadas como retornadas pelo PySUS; o INDICIA não decodifica, renomeia, recodifica ou transforma variáveis. São microdados: não tente identificar pessoas nem cruzar informações para reidentificação.",
            "https://github.com/AlertaDengue/PySUS/blob/main/docs/source/guides/ducklake.rst",
            "A partir de 1994; disponibilidade depende da UF e do ano; espelho em nuvem S3 via PySUS DuckLake",
            "Brasil; uma UF por consulta", "registro individual de nascido vivo (microdado)",
            "25/12/2026", "PySUS >= 2.12.4; API pysus.ftp.sinasc; espelho DuckLake/S3",
            "SINASC:DN:UF:ANO; arquivo esperado DN{UF}{ANO}.parquet",
            ("Testado ao vivo só em alguns estados e anos; a disponibilidade e a completude variam.",
             "Microdados potencialmente sensíveis; não tente identificar pessoas.",
             "O CSV preserva os nomes e valores das colunas retornadas pelo PySUS."),
            "Dados públicos do DATASUS. Respeitar a finalidade estatística, a privacidade e as regras aplicáveis; não tentar identificar pessoas.",
            code="SINASC — nascidos vivos por UF e ano",
            source="datasus sinasc",
            parameters=(("uf", "AC"), ("ano", "2022"), ("pasta", "./dados")),
            live_tested=True,
            official_url="https://datasus.saude.gov.br/nascidos-vivos-desde-1994",
            theme="Saúde",
        ),
        DatasetRecord(
            "ibge_sidra_population_2022", "IBGE",
            "Censo Demográfico 2022 — população residente por município",
            "População residente total, SIDRA tabela 4709, variável 93.",
            "https://apisidra.ibge.gov.br/values/t/4709/n6/all/v/93/p/2022",
            "2022", "Brasil; municípios", "município", "24/12/2026",
            "SIDRA tabela 4709 / variável 93 / período 2022", "SIDRA:4709:93:2022",
            ("Contagem censitária; não equivale às estimativas anuais.",),
            "Consulta pública; citar IBGE e a tabela SIDRA utilizada.",
            code="SIDRA tabela 4709 / variável 93 / 2022",
            source="ibge",
            parameters=(("tabela", "4709"), ("variavel", "93"), ("periodo", "2022"),
                        ("coluna", "populacao"), ("pasta", "./dados")),
            live_tested=True,
            official_url="https://sidra.ibge.gov.br/tabela/4709",
            theme="População",
        ),
        DatasetRecord(
            "ibge_sidra_gdp_2022", "IBGE",
            "Produto Interno Bruto dos Municípios",
            "PIB municipal a preços correntes, SIDRA tabela 5938, variável 37 (mil reais).",
            "https://apisidra.ibge.gov.br/values/t/5938/n6/all/v/37/p/2022",
            "2022", "Brasil; municípios", "município", "25/12/2026",
            "SIDRA tabela 5938 / variável 37 / período 2022", "SIDRA:5938:37:2022",
            ("Valores a preços correntes; não isolam variação de preços.",
             "PIB municipal não é medida direta de renda domiciliar ou bem-estar."),
            "Consulta pública; citar IBGE e a tabela SIDRA utilizada.",
            code="SIDRA tabela 5938 / variável 37 / 2022",
            source="ibge",
            parameters=(("tabela", "5938"), ("variavel", "37"), ("periodo", "2022"),
                        ("coluna", "pib"), ("pasta", "./dados")),
            live_tested=True,
            official_url="https://sidra.ibge.gov.br/tabela/5938",
            theme="Economia",
        ),
        DatasetRecord(
            "ibge_sidra_population_gdp_2022", "IBGE",
            "População e PIB de cada cidade, juntos (2022)",
            "Tabela integrada com população do Censo 2022 e PIB por pessoa; combina as tabelas SIDRA 4709 e 5938 e preserva cidades sem correspondência com campos vazios.",
            "https://apisidra.ibge.gov.br/values/t/4709/n6/all/v/93/p/2022; https://apisidra.ibge.gov.br/values/t/5938/n6/all/v/37/p/2022",
            "2022", "Brasil; municípios", "município", "25/12/2026",
            "SIDRA 4709/93 e 5938/37; período 2022", "SIDRA:POPULACAO:PIB:2022",
            ("PIB municipal em mil reais correntes; PIB por pessoa é uma razão descritiva, não renda individual.",),
            "Consulta pública; citar IBGE e as duas tabelas SIDRA utilizadas.",
            code="SIDRA 4709/93 + 5938/37 / 2022",
            live_tested=True,
            official_url="https://sidra.ibge.gov.br/",
            theme="População",
        ),
        DatasetRecord(
            "ipea_data_portal", "Instituto de Pesquisa Econômica Aplicada (IPEA)",
            "IPEAData",
            "Portal de séries temporais econômicas, sociais e regionais.",
            "https://www.ipeadata.gov.br/",
            "Depende da série", "Brasil e recortes disponíveis por série", "Depende da série",
            "não obtido", "Catálogo institucional; série a identificar",
            "IPEADATA:portal",
            ("Metadados, periodicidade, revisões e cobertura devem ser verificados por série.",),
            "Consultar a documentação e as condições indicadas pelo IPEA para cada série.",
            code="Consultar código da série no portal",
            live_tested=False,
            official_url="https://www.ipeadata.gov.br/",
            theme="Economia",
        ),
        DatasetRecord(
            "bcb_sgs_4390_2020_2024", "Banco Central do Brasil",
            "Taxa de juros Selic acumulada no mês (% a.m.) — SGS 4390",
            "Taxa de juros Selic acumulada no mês, em percentual ao mês (% a.m.), série SGS 4390; consulta de 01/01/2020 a 31/12/2024.",
            "https://api.bcb.gov.br/dados/serie/bcdata.sgs.4390/dados?formato=json&dataInicial=01/01/2020&dataFinal=31/12/2024",
            "2020–2024", "Brasil", "série temporal", "24/12/2026",
            "SGS código 4390 / 2020–2024", "BCB:SGS:4390:2020-2024",
            ("Conferir nome, unidade e metodologia nos metadados oficiais da série.",),
            "Consulta pública; citar Banco Central e o código SGS.",
            code="SGS 4390 (2020–2024)",
            source="bcb",
            parameters=(("codigo", "4390"), ("inicio", "01/01/2020"),
                        ("fim", "31/12/2024"), ("pasta", "./dados")),
            live_tested=True,
            official_url="https://api.bcb.gov.br/dados/serie/bcdata.sgs.4390/dados?formato=json&dataInicial=01/01/2020&dataFinal=31/12/2024",
            theme="Economia",
        ),
        DatasetRecord(
            "ipea_precos12_ipca12", "Instituto de Pesquisa Econômica Aplicada (IPEA)",
            "IPCA geral — número-índice (dezembro de 1993 = 100)",
            "Índice nacional de preços ao consumidor amplo (IPCA) geral; série mensal PRECOS12_IPCA12, usada como índice de preços e medida relacionada à inflação.",
            "http://www.ipeadata.gov.br/api/odata4/Metadados('PRECOS12_IPCA12')/Valores?$format=json",
            "Mensal; desde 1979.12 (consultar atualização)", "Brasil", "série mensal",
            "24/12/2026", "Ipeadata série PRECOS12_IPCA12", "IPEADATA:PRECOS12_IPCA12",
            ("É um número-índice, não a taxa percentual mensal de inflação.",),
            "Consultar documentação e citar IPEA e a fonte primária IBGE/SNIPC.",
            code="PRECOS12_IPCA12",
            source="ipea",
            parameters=(("serie", "PRECOS12_IPCA12"), ("pasta", "./dados")),
            live_tested=True,
            official_url="https://www.ipeadata.gov.br/ExibeSerie.aspx?serid=36482",
            theme="Economia",
        ),
        DatasetRecord(
            "ipea_precos12_ipcag12", "Instituto de Pesquisa Econômica Aplicada (IPEA)",
            "IPCA geral — taxa de variação mensal",
            "IPCA geral: taxa mensal de inflação medida pelo Índice Nacional de Preços ao Consumidor Amplo (IPCA), série PRECOS12_IPCAG12. Testado ao vivo em 24/12/2026; a consulta retornou 563 linhas de dados.",
            "http://www.ipeadata.gov.br/api/odata4/Metadados('PRECOS12_IPCAG12')/Valores?$format=json",
            "Mensal; desde 1980.01 (consultar atualização)", "Brasil", "série mensal",
            "24/12/2026", "Ipeadata série PRECOS12_IPCAG12", "IPEADATA:PRECOS12_IPCAG12",
            ("A disponibilidade e o histórico devem ser confirmados antes da análise.",),
            "Consultar documentação e citar IPEA e a fonte primária IBGE/SNIPC.",
            code="PRECOS12_IPCAG12",
            source="ipea",
            parameters=(("serie", "PRECOS12_IPCAG12"), ("pasta", "./dados")),
            live_tested=True,
            official_url="https://www.ipeadata.gov.br/ExibeSerie.aspx?serid=38513",
            theme="Economia",
        ),
        *_fontes_municipais(),
    ]


# as bases TabNet vêm das fichas; aqui ficam só as que não são TabNet
# (chave, comando, tema, nome, descrição, unidade, limitação, endereço, exemplo de parâmetros)
_MUNICIPAIS = tuple(
    (f["catalogo_id"], f["chave"], POR_MUNICIPIO, f["nome"], f["descricao"], f["unidade"],
     f["limitacao"],
     f.get("base", "http://tabnet.datasus.gov.br/cgi/") + f.get("abrir", "deftohtm.exe?")
     + f["definicao"], tuple(f["exemplo"].items()))
    for f in _fichas_tabnet()
) + (
    ("cnes_habilitacoes", "habilitacoes", POR_MUNICIPIO,
     "Estabelecimentos habilitados no CNES, por código de habilitação",
     "Lista de estabelecimentos com as habilitações escolhidas e o município de cada um.",
     "habilitação e estabelecimento",
     "Competências da habilitação não são data de inauguração; a lista é a situação de hoje.",
     "http://cnes2.datasus.gov.br/Mod_Ind_Habilitacoes_Listar.asp",
     (("codigos", "8201,8202"),)),
    ("egestor_atencao_primaria", "aps", POR_MUNICIPIO,
     "Cobertura da Atenção Primária por município (e-Gestor)",
     "Relatório público de cobertura, em duas metodologias separadas (ab e aps).",
     "município e competência",
     "As séries ab (antiga) e aps (nova) não são comparáveis e não são emendadas.",
     "https://relatorioaps.saude.gov.br/cobertura/ab",
     (("serie", "aps"), ("anos", "2023"))),
    ("siconfi_despesa_funcao", "gasto", POR_MUNICIPIO,
     "Gasto de cada município por função, com destaque para Saúde (SICONFI)",
     "Despesas por função declaradas ao Tesouro (DCA, Anexo I-E).",
     "município, ano e conta",
     "Valores correntes declarados pelo município; um pedido por município e ano.",
     "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/dca",
     (("anos", "2023"), ("uf", "SP"), ("funcao", "10"))),
    ("ibge_municipios", "municipios", POR_MUNICIPIO,
     "Tabela oficial de municípios do IBGE (códigos de 6 e 7 dígitos)",
     "Lista de municípios com códigos, nome e UF.", "município",
     "Situação na data da consulta.",
     "https://servicodados.ibge.gov.br/api/v1/localidades/municipios", ()),
    ("siconfi_receita", "receita", POR_MUNICIPIO,
     "Receita de cada município: própria e transferências (SICONFI)",
     "Receitas declaradas ao Tesouro (DCA, Anexo I-C).", "município, ano e conta",
     "Valores correntes declarados pelo município; há linhas de deduções e de totais.",
     "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/dca",
     (("anos", "2023"), ("municipios", "3543907"))),
    ("ibge_cempre", "emprego", POR_MUNICIPIO,
     "Emprego formal e empresas por município (CEMPRE/IBGE)",
     "Unidades locais, empresas, pessoal ocupado e salário médio.", "município e ano",
     "Só o setor formal; a tabela muda em 2022.", "https://sidra.ibge.gov.br/pesquisa/cempre",
     (("anos", "2019-2023"),)),
    ("ipea_bolsa_familia", "bolsa-familia", POR_MUNICIPIO,
     "Bolsa Família por município (Ipeadata)",
     "Benefícios e valor pago em dezembro de cada ano.", "município e ano",
     "Retrato de dezembro, não o total do ano.", "http://www.ipeadata.gov.br/api/",
     (("anos", "2019-2023"),)),
    ("inep_ideb", "ideb", POR_MUNICIPIO, "IDEB por município e rede (INEP)",
     "Índice de Desenvolvimento da Educação Básica.", "município, rede e edição",
     "Sai a cada dois anos; escolas sem nota ficam sem número.",
     "https://www.gov.br/inep/pt-br/areas-de-atuacao/pesquisas-estatisticas-e-indicadores/ideb",
     (("etapa", "anos_iniciais"),)),
    ("ibge_areas", "area", POR_MUNICIPIO, "Área de cada município (IBGE)",
     "Área territorial oficial de 2025.", "município", "Situação de 2025.",
     "https://geoftp.ibge.gov.br/organizacao_do_territorio/estrutura_territorial/areas_territoriais/",
     ()),
    ("ibge_vizinhos", "vizinhos", POR_MUNICIPIO, "Municípios vizinhos de cada cidade (IBGE)",
     "Pares de municípios que fazem divisa, com o comprimento.", "par de municípios",
     "Situação de 2024.",
     "https://geoftp.ibge.gov.br/organizacao_do_territorio/estrutura_territorial/municipios_limitrofes/",
     ()),
    ("ibge_localizacao", "localizacao", POR_MUNICIPIO, "Onde fica cada cidade: centro e área (IBGE)",
     "Latitude e longitude do centro do território.", "município",
     "É o centro da área do município, não o centro da cidade.",
     "https://servicodados.ibge.gov.br/api/v3/malhas/municipios/3543907/metadados", (("municipio", "3543907"),)),
    ("regioes_saude", "regioes", POR_MUNICIPIO,
     "Regiões e macrorregiões de Saúde de cada município",
     "Tabela atual do Ministério da Saúde.", "município", "Situação na data da consulta.",
     "https://apidadosabertos.saude.gov.br/macrorregiao-e-regiao-de-saude/municipio", ()),
)

_INSTITUICAO_DA_FONTE = {
    "planos": "Agência Nacional de Saúde Suplementar (ANS)",
    "gasto": "Tesouro Nacional — SICONFI", "receita": "Tesouro Nacional — SICONFI",
    "municipios": "IBGE", "emprego": "IBGE", "area": "IBGE", "vizinhos": "IBGE",
    "localizacao": "IBGE", "bolsa-familia": "Instituto de Pesquisa Econômica Aplicada (IPEA)",
    "ideb": "INEP",
}


def _fontes_municipais() -> list[DatasetRecord]:
    """Fontes por município e ano; testadas ao vivo em 27/12/2026 nos exemplos do README."""
    return [DatasetRecord(
        chave, _INSTITUICAO_DA_FONTE.get(comando, "Ministério da Saúde — DATASUS/CNES"),
        nome, descricao, endereco,
        "Depende da fonte; anos escolhidos por você", "Brasil; municípios", unidade,
        "27/12/2026", "consulta ao vivo de 27/12/2026", chave, (limite,),
        "Dados públicos agregados; citar a fonte.", code=comando, source=comando,
        parameters=(*parametros, ("pasta", "./dados")), live_tested=True,
        official_url=endereco, theme=tema)
        for chave, comando, tema, nome, descricao, unidade, limite, endereco, parametros
        in _MUNICIPAIS]


for _linha in _MUNICIPAIS:
    CONFIRMADO[_linha[0]] = {
        "responsavel": _INSTITUICAO_DA_FONTE.get(_linha[1], "Ministério da Saúde"),
        "territorio": "Brasil, por município", "verificado_em": "27/12/2026",
        "fonte": _linha[7]}


def write_catalog(path: str | Path, records: list[DatasetRecord] | None = None) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(item) for item in (default_catalog() if records is None else records)]
    destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination
