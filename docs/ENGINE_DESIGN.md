# INDICIA as an evidence engine — design 0.3

This document describes what exists on this branch (`engine-0.3`) and what is planned. A feature is described as implemented only when it has an automated test.

## Core idea
A research question is defined by the researcher. The engine provides controlled source access, explicit data integration and audits, runs analyses under more than one specification, reports which findings remain stable, and produces methods text and a reproducibility package. Nothing is downloaded silently, and the engine does not make research decisions: the author chooses the question and direction.

## What exists (tested)
- **Cached sources** (`sources.py`): `DataStore` stores each raw file with its URL, parameters, date and SHA-256; `offline=True` uses only the cache; a file changed after registration is rejected. `SidraQuery` and `fetch_sidra` query SIDRA tables, variables and periods, validate the header and count excluded values. `read_local_source` reads existing user files and records their hashes without copying them.
- **Robust discovery** (`discovery.py`): `robust_outliers` runs three specifications (OLS, OLS without the 1% most populous units, and robust Huber regression) and identifies units selected as outliers in all of them.
- **Manuscript support** (`manuscript.py`): methods, results, limitations and data-availability drafts are generated from the report, with objective readiness checks.
- **Hypothesis scan** (`scan.py`): `association_scan` tests numeric pairs, counts tests, applies Benjamini-Hochberg correction and checks stability under trimming, random halves and bootstrap. It is an exploratory hypothesis map, not causal evidence.
- **End-to-end study** (`study.py`, `package.py`): `run_study` receives already integrated data and produces analysis, robust-discovery output, a report, manuscript support and a reproducibility ZIP (report, checks, SHA256SUMS, README and data).
- **Audit fixes**: join cardinality, infinite/boolean schema values, IBGE municipality codes, counted exclusions, collision-safe hashes, Python-version-independent fingerprints and the total-GDP elasticity.
- **Offline demonstration**: `python -m indicia.demo --offline --output <folder>` reruns the analysis using only the cache.
- **Real-estate and finance module** (`real_estate/`): the primary analysis path is the pilot based on aggregated monthly series. The individual-listing path is experimental and has not yet been run with real public data. The module documentation is in `docs/real_estate/`.

## How other projects can connect (adapters, without copying code)
- **mosaico-sus / EXPVIDA**: existing output tables can be read with `read_local_source`. INDICIA does not recalculate life tables; it can assess the robustness of supplied analyses and record provenance.
- **PySUS**: an optional future adapter for SIM, SIH and DATASUS population data, using the same `DataStore` manifest and hashes.
- **territorio-sus / mosaico-territorial**: can consume robustness reports and attach stability information to indicators.
- **Evidentia**: its robustness, uncertainty and validation ideas are part of INDICIA, not a separate repository.

## Next steps (not implemented yet)
1. A DATASUS/PySUS adapter with cache and hashes.
2. Additional discovery specifications with declared covariates and unit-level bootstrap.
3. Study-type checklists (STROBE, RECORD) in reproducibility packages.
4. Checklist items populated from report metadata.
5. Compatibility tests for Python 3.10 to 3.13 and pinned dependencies in CI.

## Limits
Association is not causation; a large residual is not necessarily a true priority; selection frequency describes only the supplied scenarios; generated text is a technical draft and must be reviewed by the author.
