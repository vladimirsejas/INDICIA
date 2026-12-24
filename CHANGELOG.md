# Changelog

All notable changes to INDICIA are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This changelog is reconstructed from the Git commit history available on the `engine-0.3` branch. Items under Unreleased are not part of the current `main` branch.

## [Unreleased]

### Added
- Added an end-to-end study workflow that assembles analysis outputs and a reproducibility ZIP package with checksums.
- Added association scanning with multiple-testing correction and robustness checks.
- Added the real-estate and finance module, including listing validation, IPCA deflation, indicators, panels, hedonic analysis, scenarios, sensitivity analysis, and a pilot relating interest rates, credit, and residential prices.
- Added a real-estate series catalog and comparable observation-window handling.
- Added retrieval of IFIX data from the B3 historical-statistics service, with cache/offline support and exclusion of the current month.
- Added a scientific pilot report documenting sources, period, transformations, interpretation, limitations, and provenance.
- Added the MIT license file and clarified the project's standalone, open-source status.

### Changed
- Updated the demonstration to use the end-to-end study workflow.

### Fixed
- Applied audit corrections to join cardinality, schema validation of infinite and boolean values, IBGE municipality-code handling, exclusion counts, and fingerprint collision handling.
- Separated the mechanical per-capita relationship through total-GDP elasticity.

## [0.2.0] - TODO: release date not recorded

### Added
- Added a curated public-source catalog, CSV/Parquet ingestion, schema and municipal-key validation, explicit joins, exploratory statistical scenarios, and reproducible JSON and Markdown reports.
- Added the public-data demonstration using IBGE SIDRA population and municipal GDP extracts.

## [0.1.0] - TODO: release date not recorded

### Added
- Established the scientific robustness foundation with scenario execution, comparison, decision-stability measures, validation warnings, and provenance.

### Fixed
- Avoided statistical summaries across scenario alternatives and tightened scientific comparison and provenance validation.
