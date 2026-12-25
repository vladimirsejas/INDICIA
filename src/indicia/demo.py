"""End-to-end public-data demonstration using two explicit IBGE SIDRA extracts."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from .catalog import default_catalog, write_catalog
from .data import (
    DataValidationError, Transformation, audit_frame, merge_explicit, normalize_municipality_codes,
    read_dataset, transformations_to_dict, validate_schema,
)
from .research import build_research_report, run_ols_scenarios, save_report
from .study import run_study
from .sidra import SIDRA_TABLES
from .sources import DataStore, SidraQuery, fetch_sidra, _http_get
from .manuscript import render_manuscript_support


def run_demo(output_dir: str | Path = "artifacts/indicia-demo", *, offline: bool = False,
             http_get=_http_get) -> dict:
    root = Path(output_dir)
    raw = root / "data" / "raw"
    processed = root / "data" / "processed"
    raw.mkdir(parents=True, exist_ok=True)
    processed.mkdir(parents=True, exist_ok=True)
    catalog_path = write_catalog(root / "catalog" / "datasets.json", default_catalog())

    store = DataStore(root / "data" / "cache", offline=offline)
    specs = SIDRA_TABLES
    population, population_meta = fetch_sidra(
        SidraQuery(specs["population_2022"]["table"], specs["population_2022"]["variable"], "2022"), store,
        value_column="population", unit=specs["population_2022"]["unit"], http_get=http_get)
    gdp, gdp_meta = fetch_sidra(
        SidraQuery(specs["gdp_2022"]["table"], specs["gdp_2022"]["variable"], "2022"), store,
        value_column="gdp_thousand_brl", unit=specs["gdp_2022"]["unit"], http_get=http_get)
    gdp = gdp.drop(columns=["municipality_name"])
    population_path = raw / "ibge_population_2022.csv"
    gdp_path = raw / "ibge_gdp_2022.csv"
    population.to_csv(population_path, index=False)
    gdp.to_csv(gdp_path, index=False)
    population = read_dataset(population_path)
    gdp = read_dataset(gdp_path)

    transformations = []
    population, transform = normalize_municipality_codes(population, "municipality_code")
    transformations.append(transform)
    gdp, transform = normalize_municipality_codes(gdp, "municipality_code")
    transformations.append(transform)

    validate_schema(population, required_columns={"municipality_code", "population", "reference_year"},
                    numeric_columns={"population", "reference_year"})
    validate_schema(gdp, required_columns={"municipality_code", "gdp_thousand_brl", "reference_year"},
                    numeric_columns={"gdp_thousand_brl", "reference_year"})
    pop_audit = audit_frame(population, key_columns=["municipality_code", "reference_year"])
    gdp_audit = audit_frame(gdp, key_columns=["municipality_code", "reference_year"])
    if pop_audit["duplicate_key_rows"] or gdp_audit["duplicate_key_rows"]:
        raise DataValidationError("Duplicate municipality-year keys detected before integration.")

    joined, transform = merge_explicit(
        population, gdp, on=["municipality_code", "reference_year"],
        how="inner", validate="one_to_one", require_all_matches=True,
    )
    transformations.append(transform)
    joined["gdp_per_capita_brl"] = joined["gdp_thousand_brl"] * 1000.0 / joined["population"]
    transformations.append(Transformation(
        "derive_gdp_per_capita", len(joined), len(joined),
        {"formula": "gdp_thousand_brl * 1000 / population", "unit": "BRL per resident",
         "price_basis": "current prices", "reference_year": 2022},
    ))
    joined = joined.replace([float("inf"), float("-inf")], float("nan")).dropna(
        subset=["population", "gdp_thousand_brl", "gdp_per_capita_brl"]
    )
    joined_path = processed / "ibge_municipal_population_gdp_2022.csv"
    joined.to_csv(joined_path, index=False)

    analysis = run_ols_scenarios(joined)
    study = run_study(joined, id_column="municipality_code",
                      source_metadata=[population_meta, gdp_meta],
                      transformations=transformations_to_dict(transformations),
                      input_paths=[population_path, gdp_path, joined_path], output_dir=root)
    report, json_path, markdown_path = study["report"], study["json_report"], study["markdown_report"]
    support_path = root / "reports" / "indicia_manuscript_support.md"
    support_path.write_text(render_manuscript_support(report), encoding="utf-8")
    return {
        "catalog": str(catalog_path), "population_file": str(population_path),
        "gdp_file": str(gdp_path), "integrated_file": str(joined_path),
        "json_report": str(json_path), "markdown_report": str(markdown_path),
        "manuscript_support": str(support_path), "package": str(study["package"]),
        "outliers_in_all_scenarios": len(study["outliers"]["selected_in_all_scenarios"]),
        "municipalities_integrated": int(len(joined)),
        "scenarios": list(analysis["scenarios"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the INDICIA public-data demonstration.")
    parser.add_argument("--output", default="artifacts/indicia-demo", help="Output directory.")
    parser.add_argument("--offline", action="store_true",
                        help="Use only files already in the cache of --output; never download.")
    args = parser.parse_args()
    result = run_demo(args.output, offline=args.offline)
    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
