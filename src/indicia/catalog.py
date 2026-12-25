"""Catálogo curado de fontes estatísticas públicas e comandos de aquisição."""
from dataclasses import asdict, dataclass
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


THEME_ORDER = ("Saúde", "População", "Economia")


def group_catalog_by_theme(records: list[DatasetRecord]) -> dict[str, list[DatasetRecord]]:
    """Group catalog records in the canonical theme order, omitting empty themes."""
    return {
        theme: [record for record in records if record.theme == theme]
        for theme in THEME_ORDER
        if any(record.theme == theme for record in records)
    }


def _normalize_search(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def search_catalog(records: list[DatasetRecord], query: str) -> list[DatasetRecord]:
    """Search catalog words without case or diacritic sensitivity."""
    terms = _normalize_search(query).split()
    if not terms:
        return []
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
            "não obtido", "PySUS >= 2.12.4; API pysus.ftp.sim; espelho DuckLake/S3",
            "SIM:DO:UF:ANO; arquivo esperado DO{UF}{ANO}.parquet",
            ("Não testado ao vivo pelo INDICIA.", "A disponibilidade e a completude variam por UF/ano.",
             "Microdados potencialmente sensíveis; não tente identificar pessoas.",
             "O CSV preserva os nomes e valores das colunas retornadas pelo PySUS."),
            "Dados públicos do DATASUS. Respeitar a finalidade estatística, a privacidade e as regras aplicáveis; não tentar identificar pessoas.",
            code="SIM — óbitos por UF e ano",
            source="datasus sim",
            parameters=(("uf", "AC"), ("ano", "2022"), ("pasta", "./dados")),
            live_tested=False,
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
            "não obtido", "PySUS >= 2.12.4; API pysus.ftp.sinasc; espelho DuckLake/S3",
            "SINASC:DN:UF:ANO; arquivo esperado DN{UF}{ANO}.parquet",
            ("Não testado ao vivo pelo INDICIA.", "A disponibilidade e a completude variam por UF/ano.",
             "Microdados potencialmente sensíveis; não tente identificar pessoas.",
             "O CSV preserva os nomes e valores das colunas retornadas pelo PySUS."),
            "Dados públicos do DATASUS. Respeitar a finalidade estatística, a privacidade e as regras aplicáveis; não tentar identificar pessoas.",
            code="SINASC — nascidos vivos por UF e ano",
            source="datasus sinasc",
            parameters=(("uf", "AC"), ("ano", "2022"), ("pasta", "./dados")),
            live_tested=False,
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
            "Produto Interno Bruto dos Municípios — 2022",
            "PIB municipal a preços correntes, SIDRA tabela 5938, variável 37 (mil reais).",
            "https://apisidra.ibge.gov.br/values/t/5938/n6/all/v/37/p/2022",
            "2022", "Brasil; municípios", "município", "não obtido",
            "SIDRA tabela 5938 / variável 37 / período 2022", "SIDRA:5938:37:2022",
            ("Valores a preços correntes; não isolam variação de preços.",
             "PIB municipal não é medida direta de renda domiciliar ou bem-estar."),
            "Consulta pública; citar IBGE e a tabela SIDRA utilizada.",
            code="SIDRA tabela 5938 / variável 37 / 2022",
            source="ibge",
            parameters=(("tabela", "5938"), ("variavel", "37"), ("periodo", "2022"),
                        ("coluna", "pib"), ("pasta", "./dados")),
            live_tested=False,
            official_url="https://sidra.ibge.gov.br/tabela/5938",
            theme="Economia",
        ),
        DatasetRecord(
            "ibge_sidra_population_gdp_2022", "IBGE",
            "População e PIB de cada cidade, juntos (2022)",
            "Tabela municipal integrada com população do Censo 2022 e PIB por pessoa; combina as tabelas SIDRA 4709 e 5938 e preserva municípios sem correspondência com campos vazios.",
            "https://apisidra.ibge.gov.br/values/t/4709/n6/all/v/93/p/2022; https://apisidra.ibge.gov.br/values/t/5938/n6/all/v/37/p/2022",
            "2022", "Brasil; municípios", "município", "não obtido",
            "SIDRA 4709/93 e 5938/37; período 2022", "SIDRA:POPULACAO:PIB:2022",
            ("PIB municipal em mil reais correntes; PIB por pessoa é uma razão descritiva, não renda individual.",),
            "Consulta pública; citar IBGE e as duas tabelas SIDRA utilizadas.",
            code="SIDRA 4709/93 + 5938/37 / 2022",
            live_tested=False,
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
    ]


def write_catalog(path: str | Path, records: list[DatasetRecord] | None = None) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(item) for item in (default_catalog() if records is None else records)]
    destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination
