---
title: "INDICIA: A Python Toolkit for Robustness Checks and Data Provenance in Empirical Research"
tags:
  - Python
  - reproducible research
  - robustness analysis
  - data provenance
  - research software
authors:
  - name: AUTHOR_TO_BE_FILLED
    orcid: AUTHOR_ORCID_TO_BE_FILLED
    affiliation: AFFILIATION_TO_BE_FILLED
affiliations:
  - name: AFFILIATION_TO_BE_FILLED
    index: 1
date: DATE_TO_BE_FILLED
bibliography: paper.bib
---

## Summary

INDICIA is an open-source Python toolkit for checking how empirical conclusions change across declared analytical scenarios and for recording the provenance of the data used in those analyses. It is designed for researchers who need to inspect not only an estimate, but also the decisions, inputs, and transformations behind it. The software combines scenario execution, comparison of estimates, decision-stability measures, input validation, source caching, content fingerprints, reports, and reproducibility packages.

The package provides two connected workflows. The first is a scenario engine: users define analytical alternatives, run them against the same units, compare estimate ranges, and apply a fixed decision rule across scenarios. The second is a data and investigation workflow: users can read local CSV or Parquet files, retrieve selected public data from IBGE SIDRA, validate municipal identifiers and schemas, declare joins, and create reports that record sources, transformations, exclusions, and file hashes. The tested end-to-end study workflow can also run an association scan and create a ZIP package containing reports, input files, and SHA-256 checksums.

INDICIA is a research-support tool, not an autonomous research agent. It does not choose the research question, decide which specifications are scientifically justified, or turn associations into causal claims. Its purpose is to make analytical alternatives and data lineage easier to inspect.

## Statement of need

Empirical conclusions can depend on choices about samples, variables, transformations, model specifications, and decision thresholds. A single preferred model or a final table may hide how those choices affect the interpretation. Researchers also need to know which source files were used, whether inputs changed, how records were excluded, and whether an analysis can be repeated from the same local data.

INDICIA addresses these needs with a small, explicit workflow rather than a general-purpose data platform. It provides reusable functions for declaring and running scenarios, comparing their estimates without treating scenarios as random samples, and measuring whether a decision rule selects the same units under alternative specifications. Its data layer rejects implicit or ambiguous operations: municipal codes must already have the expected format, joins require declared keys and cardinality, and unmatched keys are reported or rejected by default. The source store records URLs, query parameters, acquisition times, and SHA-256 hashes, and supports an offline mode that refuses uncached downloads.

The intended users are applied researchers working with public or locally held tabular data, especially when conclusions depend on a set of defensible analytical choices. The toolkit is useful where an auditable record is more important than an automated claim of validity.

## State of the field

INDICIA overlaps with, but does not replace, established tools for sensitivity analysis and reproducible research. SALib provides implementations of global sensitivity methods such as Sobol, Morris, and FAST, primarily for studying how model inputs affect outputs [@Herman2017]. GSAreport focuses on producing reports of global sensitivity for models and real-world processes [@VanStein2022]. Specification curve analysis addresses variation across theoretically justified and non-redundant analytical specifications and provides a framework for joint inference [@Simonsohn2020].

INDICIA has a narrower and different emphasis. It does not implement global sensitivity indices, Sobol sampling, or the inferential specification-curve procedure. Instead, it treats researcher-supplied scenarios as explicit alternatives, compares their estimates, and evaluates the stability of a user-defined threshold or top-k decision. It reports ranges, common and missing units, pairwise Jaccard similarity, and rank correlations. Selection frequencies are described as conditional on the supplied scenarios; they are not probabilities that a unit is truly important. Its provenance layer is integrated with this workflow, so source metadata and input fingerprints can accompany the analysis report and its reproduction package.

This design makes INDICIA complementary to specialist sensitivity-analysis packages. It is intended for workflows where the analyst wants a transparent record of the scenario set and the consequences of a fixed decision rule, together with data validation and provenance.

## Software design

INDICIA is distributed as a Python package and supports Python 3.10 or later. Its declared runtime dependencies are pandas, PyArrow, and statsmodels. The tested package includes the following components:

- **Scenario execution and comparison.** `AnalysisScenario` describes a named method, callable, parameters, source, and geography. `run_scenario` validates the returned unit-to-estimate mapping. `compare_scenarios` reports per-unit ranges and optional changes from an explicitly selected baseline, without pooling scenarios into a mean or standard deviation.
- **Decision stability and validation.** `TopKRule` and `ThresholdRule` apply fixed selection rules. `evaluate_decision_stability` reports selections, selection frequencies, pairwise Jaccard similarity, and rank correlations. `audit_results` checks duplicate scenario identifiers, differences in unit universes, and missing source or geography metadata.
- **Data integration.** CSV and Parquet readers, schema checks, duplicate and missing-key audits, strict seven-digit IBGE municipal-code validation, and explicit joins are provided. Join keys, join type, expected cardinality, and the handling of unmatched keys are explicit inputs.
- **Sources and provenance.** `DataStore` caches retrieved files and records source URLs, parameters, acquisition time, size, and SHA-256. `fetch_sidra` parses selected IBGE SIDRA queries and records discarded values. `read_local_source` reads a user's existing file without copying it and records its hash. Canonical JSON fingerprints and execution manifests record scenario metadata, configuration, and input fingerprints.
- **Research workflow and outputs.** The tested workflow includes exploratory OLS scenarios, robust residual-based outlier selection, optional association scanning with Benjamini-Hochberg adjustment and additional stability checks, JSON and Markdown reports, manuscript-support text, readiness checks, and deterministic ZIP reproduction packages with checksums.
- **Real-estate and finance pilot.** The primary path in this module is the monthly-series pilot. It combines user-provided price-index files with monthly IPCA and Banco Central series, uses the common observed months, rejects internal gaps, and reports predeclared specifications. The individual-listing path includes validation, deflation, municipal indicators, panel construction, hedonic models, and sensitivity functions, but it is experimental. Its automated tests use synthetic fixtures; it has not produced results from real public listing data. No empirical findings from this module are claimed here.

Automated tests cover validation, joins, scenario behavior, decision stability, cache integrity and offline operation, report generation, package contents and hashes, association scanning, and the monthly-series and listing workflows using controlled test data. These tests establish software behavior on the tested inputs; they do not establish that every external source is continuously available or that a method is appropriate for every research question.

## Research impact

INDICIA is used as a calculator of conclusion robustness and data provenance alongside other research projects maintained by its author. In this role, it is intended to assess whether a conclusion or a selection changes across declared analytical choices and to preserve the lineage of input files. The public repository documents adapters for reading existing outputs from related projects, but public evidence demonstrating specific completed uses and their outputs should be supplied by the author: [TODO: author to add public evidence]. This paper therefore makes no claim about new empirical findings, validated substantive conclusions, or measured research outcomes.

## AI usage disclosure

Generative AI was used to assist with drafting and editing this manuscript. The software description is based on the source code, project documentation, and automated tests in the cited repository branch. The author is responsible for reviewing the manuscript, verifying all statements, and confirming the final disclosure before submission.

## Acknowledgements

[TODO: author to add acknowledgements, if applicable.]

## References
