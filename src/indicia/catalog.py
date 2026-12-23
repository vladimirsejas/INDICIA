"""Curated catalog of public statistical sources; metadata only, no bulk harvesting."""
from dataclasses import asdict, dataclass
import json
from pathlib import Path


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


def default_catalog() -> list[DatasetRecord]:
    """Return a small, explicit starter catalog. Entries do not imply local files."""
    return [
        DatasetRecord(
            "ibge_sidra_population_2022", "IBGE",
            "Censo Demográfico 2022 — população residente por município",
            "População residente total, SIDRA tabela 4709, variável 93.",
            "https://apisidra.ibge.gov.br/values/t/4709/n6/all/v/93/p/2022",
            "2022", "Brasil; municípios", "município", "obtido sob demanda",
            "SIDRA tabela 4709 / variável 93 / período 2022", "SIDRA:4709:93:2022",
            ("Contagem censitária; não equivale às estimativas anuais.",),
            "Consulta pública; citar IBGE e a tabela SIDRA utilizada.",
        ),
        DatasetRecord(
            "ibge_sidra_gdp_2022", "IBGE",
            "Produto Interno Bruto dos Municípios — 2022",
            "PIB municipal a preços correntes, SIDRA tabela 5938, variável 37 (mil reais).",
            "https://apisidra.ibge.gov.br/values/t/5938/n6/all/v/37/p/2022",
            "2022", "Brasil; municípios", "município", "obtido sob demanda",
            "SIDRA tabela 5938 / variável 37 / período 2022", "SIDRA:5938:37:2022",
            ("Valores a preços correntes; não isolam variação de preços.",
             "PIB municipal não é medida direta de renda domiciliar ou bem-estar."),
            "Consulta pública; citar IBGE e a tabela SIDRA utilizada.",
        ),
        DatasetRecord(
            "datasus_transferencia", "Ministério da Saúde / DATASUS",
            "Transferência de arquivos do DATASUS",
            "Portal oficial para arquivos de sistemas de informação em saúde.",
            "https://datasus.saude.gov.br/transferencia-de-arquivos/",
            "Depende do sistema e arquivo", "Brasil; varia por base", "Depende da base",
            "não obtido", "Catálogo institucional; arquivo a identificar",
            "DATASUS:transferencia-de-arquivos",
            ("Dicionários, períodos, cobertura e regras variam por sistema.",
             "Microdados podem exigir cuidados de privacidade e agregação."),
            "Verificar documentação, finalidade, restrições e regras de uso de cada arquivo.",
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
        ),
    ]


def write_catalog(path: str | Path, records: list[DatasetRecord] | None = None) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(item) for item in (default_catalog() if records is None else records)]
    destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination
