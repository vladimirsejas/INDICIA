"""Curated IBGE SIDRA table metadata used by the public-data demonstration."""

SIDRA_TABLES = {
    "population_2022": {
        "table": "4709", "variable": "93", "year": "2022",
        "value_column": "population", "unit": "persons",
    },
    "gdp_2022": {
        "table": "5938", "variable": "37", "year": "2022",
        "value_column": "gdp_thousand_brl", "unit": "thousand BRL, current prices",
    },
}
