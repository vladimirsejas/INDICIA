# INDICIA
## Independent Scientific Data & Evidence Platform

INDICIA is an open-source Python platform for independent scientific investigation, public-data integration, methodological comparison, and evidence robustness.

It has two complementary layers:
- Scientific robustness foundation (0.1): scenario execution, comparison, decision stability, validation warnings, and provenance.
- Data and investigation workflow (0.2): curated source catalog, CSV/Parquet ingestion, strict schema and municipal-key validation, explicit joins, exploratory statistical scenarios, and reproducible reports.

## Install
    python -m pip install -e ".[test]"
    python -m pytest

## Run the public-data demonstration
    python -m indicia.demo --output artifacts/indicia-demo

The demonstration downloads two explicit public extracts from IBGE SIDRA:
- Population resident in 2022 (table 4709, variable 93).
- Municipal GDP in 2022 (table 5938, variable 37).

It validates the seven-digit IBGE municipality codes, checks duplicate keys, joins only on the explicitly declared municipality code and reference year, derives GDP per capita, runs two OLS log-log specifications, and writes Markdown and JSON reports with source metadata and SHA-256 fingerprints.

Internet access is required the first time; afterwards `--offline` reuses the local cache. The catalog also records selected DATASUS and IPEA entry points, but does not automatically download those datasets.

## Engine features (branch engine-0.3)
- `DataStore` / `fetch_sidra`: cached public data with SHA-256, manifest and offline mode (`python -m indicia.demo --offline`).
- `robust_outliers`: which units stay out of line across several specifications.
- `render_manuscript_support`: methods, limitations and data-availability drafts built from the report.
See docs/ENGINE_DESIGN.md.

The primary real-estate analysis path is the pilot based on aggregated monthly series. The individual-listing path is experimental and has not yet been run with real public data.

## Scientific interpretation
The demonstration is ecological, cross-sectional, and exploratory. It evaluates the association between municipal population and municipal GDP per capita. It does not establish causality, individual-level relationships, or welfare effects. GDP at current prices is not household income. HC3 covariance does not correct spatial dependence, omitted-variable bias, or measurement error.

The top-1% population exclusion is a sensitivity scenario, not a confidence interval or a probability model. Missing and non-numeric SIDRA values are excluded and must be considered when interpreting the effective sample.

## Data integrity
- CSV and Parquet are supported.
- Schema validation is explicit.
- Municipal codes must already be seven-digit IBGE codes; invalid codes are rejected, never silently padded.
- Join keys, join type, and expected cardinality must be declared.
- Unmatched rows cause an error by default.
- Transformations and input file hashes are recorded.

See docs/INDICIA_0.2_HANDOFF.md and docs/SCIENTIFIC_CONTRACT.md.

## Scope
This is a local research workflow, not an autonomous research agent, causal inference platform, or indiscriminate data harvester. The 0.1 scenario API remains available and is not replaced.

## License and independence
INDICIA is open source under the MIT License (see `LICENSE`). It is a standalone library: it can be used together with other projects and repositories, but it does not depend on any of them.
