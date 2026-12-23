# INDICIA
## Scientific Robustness Engine

INDICIA is an open-source Python library for examining how analytical results and decisions change across pre-specified methodological scenarios.

Its central question: **Do conclusions and decisions remain stable when methods, assumptions, data sources, parameters, or units of analysis change?**

INDICIA does not determine which result is true. It makes scenario sensitivity, decision changes, data-quality warnings, and execution provenance explicit.

## Initial capabilities
- Execute pre-specified scenarios through a small adapter contract.
- Compare estimates over common units.
- Apply explicit Top-k and threshold decision rules.
- Measure selection overlap with Jaccard similarity and rank agreement with Spearman correlation.
- Audit missing provenance metadata and incompatible unit universes.
- Generate JSON and Markdown reports.
- Fingerprint JSON-serializable configuration and metadata.

**Interpretation:** variation across scenarios is not automatically a probability distribution or confidence interval. Selection frequency describes supplied scenarios only; it is not the probability that a unit is truly a priority. Robustness is not proof of absence of bias or causal validity.

## Install
```bash
python -m pip install .
python -m pip install -e ".[test]"
python -m pytest
```

## Synthetic territorial example
```bash
python examples/territorial/decision_stability.py
```
The example uses invented values only. It is not empirical evidence about real territories.

## Scientific scope and limitations
Version 0.1.0 focuses on scenario execution, estimate comparison, simple decision rules, descriptive stability metrics, input auditing, and provenance. Statistical uncertainty models, causal inference, and spatial interpolation are not yet implemented.

Scenario alternatives are not independent observations. Their dispersion must not be interpreted as a confidence interval without a separately justified model.

## Status
Initial functional foundation, subject to independent review and validation with real research workflows. Citation metadata, final license confirmation, and DOI will be handled before a formal release.
