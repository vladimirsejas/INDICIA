"""The catalog stores source and parameters as structured fields."""
from indicia.catalog import default_catalog


EXPECTED = {
    "datasus_sim_uf_ano": (
        "datasus sim",
        (("uf", "AC"), ("ano", "2022"), ("pasta", "./dados")),
        "indicia baixar datasus sim --uf AC --ano 2022 --pasta ./dados",
    ),
    "datasus_sinasc_uf_ano": (
        "datasus sinasc",
        (("uf", "AC"), ("ano", "2022"), ("pasta", "./dados")),
        "indicia baixar datasus sinasc --uf AC --ano 2022 --pasta ./dados",
    ),
    "ibge_sidra_population_2022": (
        "ibge",
        (("tabela", "4709"), ("variavel", "93"), ("periodo", "2022"),
         ("coluna", "populacao"), ("pasta", "./dados")),
        "indicia baixar ibge --tabela 4709 --variavel 93 --periodo 2022 --coluna populacao --pasta ./dados",
    ),
    "ibge_sidra_gdp_2022": (
        "ibge",
        (("tabela", "5938"), ("variavel", "37"), ("periodo", "2022"),
         ("coluna", "pib"), ("pasta", "./dados")),
        "indicia baixar ibge --tabela 5938 --variavel 37 --periodo 2022 --coluna pib --pasta ./dados",
    ),
    "bcb_sgs_4390_2020_2024": (
        "bcb",
        (("codigo", "4390"), ("inicio", "01/01/2020"),
         ("fim", "31/12/2024"), ("pasta", "./dados")),
        "indicia baixar bcb --codigo 4390 --inicio 01/01/2020 --fim 31/12/2024 --pasta ./dados",
    ),
    "ipea_precos12_ipca12": (
        "ipea",
        (("serie", "PRECOS12_IPCA12"), ("pasta", "./dados")),
        "indicia baixar ipea --serie PRECOS12_IPCA12 --pasta ./dados",
    ),
    "ipea_precos12_ipcag12": (
        "ipea",
        (("serie", "PRECOS12_IPCAG12"), ("pasta", "./dados")),
        "indicia baixar ipea --serie PRECOS12_IPCAG12 --pasta ./dados",
    ),
}


def test_catalog_commands_are_generated_and_byte_for_byte_compatible():
    records = {record.dataset_id: record for record in default_catalog()}
    assert set(EXPECTED).issubset(records)
    for dataset_id, (source, parameters, command) in EXPECTED.items():
        record = records[dataset_id]
        assert record.source == source
        assert record.parameters == parameters
        assert record.download_command == command


def test_catalog_portal_without_download_has_no_fake_source_or_parameters():
    record = next(item for item in default_catalog() if item.dataset_id == "ipea_data_portal")
    assert record.source == ""
    assert record.parameters == ()
    assert record.download_command == ""
