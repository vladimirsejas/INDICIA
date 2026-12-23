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
from .sidra import download_sidra


def run_demo(output_dir: str | Path = "artifacts/indicia-demo") -> dict:
    root = Path(output_dir)
    raw = root / "data" / "raw"
    processed = root / "data" / "processed"
    raw.mkdir(parents=True, exist_ok=True)
    processed.mkdir(parents=True, exist_ok=True)
    catalog_path = write_catalog(root / "catalog" / "datasets.json", default_catalog())

    population, population_meta = download_sidra("population_2022")
    gdp, gdp_meta = download_sidra("gdp_2022")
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
    joined = joined.replace([float("inf"), float("-inf")], pd.NA).dropna(
        subset=["population", "gdp_thousand_brl", "gdp_per_capita_brl"]
    )
    joined_path = processed / "ibge_municipal_population_gdp_2022.csv"
    joined.to_csv(joined_path, index=False)

    analysis = run_ols_scenarios(joined)
    source_metadata = [population_meta, gdp_meta]
    report = build_research_report(
        analysis=analysis, source_metadata=source_metadata,
        transformations=transformations_to_dict(transformations),
        input_paths=[population_path, gdp_path, joined_path],
    )
    json_path, markdown_path = save_report(report, root / "reports")
    return {
        "catalog": str(catalog_path), "population_file": str(population_path),
        "gdp_file": str(gdp_path), "integrated_file": str(joined_path),
        "json_report": str(json_path), "markdown_report": str(markdown_path),
        "municipalities_integrated": int(len(joined)),
        "scenarios": list(analysis["scenarios"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the INDICIA public-data demonstration.")
    parser.add_argument("--output", default="artifacts/indicia-demo", help="Output directory.")
    args = parser.parse_args()
    result = run_demo(args.output)
    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
