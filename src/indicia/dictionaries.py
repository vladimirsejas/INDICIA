"""Dicionários versionados: o que cada coluna significa, de onde veio e quão conferido está.

Coluna sem definição lida em fonte continua "sem definição"; nada é deduzido pelo nome.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_DATA = Path(__file__).with_name("data")

VERIFICACAO = {
    "documento_oficial": "lido no documento oficial",
    "pagina_oficial": "lido na própria página da fonte",
    "documento_oficial_parcial": "conferido em parte no documento oficial",
    "esquema_pysus": "transcrito do esquema do PySUS; não conferido no documento oficial",
    "codigo_do_indicia": "coluna criada pelo próprio INDICIA",
}


def available_dictionaries() -> list[str]:
    return sorted(["sim", *(p.stem for p in (_DATA / "dictionaries").glob("*.json"))])


def load_dictionary(dictionary_id: str) -> dict:
    """Carrega um dicionário empacotado; não consulta a internet."""
    if dictionary_id not in available_dictionaries():
        raise KeyError(f"Dicionário desconhecido: {dictionary_id}")
    path = (_DATA / "sim_dictionary.json" if dictionary_id == "sim"
            else _DATA / "dictionaries" / f"{dictionary_id}.json")
    return json.loads(path.read_text(encoding="utf-8"))


def dictionaries_for(dataset_id: str) -> list[str]:
    """Dicionários que valem para um conjunto, pelo identificador gravado na origem."""
    if dataset_id.startswith("datasus_sim_"):
        return ["sim"]
    if dataset_id.startswith("datasus_sinasc_"):
        return ["sinasc"]
    municipal = re.fullmatch(
        r"(tabnet_(?:sia|populacao|cnes|regiao|planos|leitos_uti|leitos|equipamentos|medicos"
        r"|obitos_externos|obitos_infantis|obitos|nascidos|dengue)|ipeadata_bolsa_familia"
        r"|ibge_cempre|inep_ideb|cnes_habilitacoes|egestor_(?:ab|aps)|siconfi_despesa_funcao"
        r"|siconfi_receita)"
        r"_[0-9a-f]{8}", dataset_id)
    if municipal:
        return [municipal.group(1)]
    if dataset_id in {"ibge_municipios", "regioes_saude", "ibge_areas", "ibge_vizinhos",
                      "ibge_localizacao"}:
        return [dataset_id]
    if dataset_id == "ibge_sidra_population_gdp_2022":
        return ["ibge_sidra_4709_93", "ibge_sidra_5938_37"]
    sidra = re.fullmatch(r"(ibge_sidra_\d+_\d+)_.+", dataset_id)
    chave = sidra.group(1) if sidra else dataset_id
    return [chave] if chave in available_dictionaries() else []


# colunas de valor com o nome que o INDICIA dá nos comandos do catálogo
_VALOR_SIDRA = {"ibge_sidra_4709_93": "populacao", "ibge_sidra_5938_37": "pib"}


def column_definition(dataset_id: str, column: str, value_column: str | None = None) -> dict | None:
    """Definição de uma coluna com fonte, data e verificação, ou None."""
    for dictionary_id in dictionaries_for(dataset_id):
        dictionary = load_dictionary(dictionary_id)
        fields = dictionary["fields"]
        key = column.strip()
        if dictionary_id in {"sim", "sinasc"}:
            key = key.upper()
        elif "__value__" in fields and key == (value_column or _VALOR_SIDRA.get(dictionary_id)):
            key = "__value__"
        definition = fields.get(key)
        if definition is None or definition.get("status") != "verified":
            continue
        document = dictionary["document"]
        return {**definition, "dictionary_id": dictionary_id,
                "dictionary_version": dictionary["version"], "source_title": document["title"],
                "source_url": document["official_url"], "consulted_on": document["consulted_on"]}
    return None
