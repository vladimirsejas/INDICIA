# INDICIA — Independent audit and Copilot handoff

Audit date: 2026-12-23  
Repository: https://github.com/vladimirsejas/INDICIA  
Scope: GitHub repository metadata, branch/PR state, initial package implementation, tests, and GitHub Actions evidence. This is a focused engineering audit, not a certification of scientific validity or security.

## 1. Repository state observed

- Repository is public and named `vladimirsejas/INDICIA`.
- Default branch: `main`.
- The repository was newly created on 2026-12-22.
- The initial `main` branch contains only a minimal README placeholder; it does not yet contain the Python package, tests, CI workflow, license file, release, or tag.
- Branches observed: `main` and `feature/scientific-engine-foundation`.
- Both branches were reported as unprotected by GitHub.
- One open pull request: #1, titled `[DRAFT] Implement INDICIA 0.1 scientific foundation`.
- PR #1 targets `main`, remains draft, and has not been merged.
- The implementation is on the feature branch, not on `main`.
- Repository metadata reports no recognized license. The branch's `pyproject.toml` currently declares MIT, but a root `LICENSE` file has not yet been added. This must be resolved before describing the repository as formally MIT-licensed or publishing a release.
- No release or tag was found at the time of this audit.

## 2. Current implementation branch

Branch: `feature/scientific-engine-foundation`  
Current audited commit at the time of writing: `67f84d1d1fe80920a92ffbc839abf338158650d2`  
Base branch: `main`  
The branch contains the initial package, test suite, documentation, and CI workflow. It is intentionally proposed through PR #1 and has not been merged.

### Files and responsibilities

- `pyproject.toml`: package metadata, Python >=3.10, Hatchling build backend, optional pytest dependency.
- `src/indicia/models.py`: `AnalysisScenario` and `ScenarioResult` data structures.
- `src/indicia/scenarios.py`: scenario execution and basic result validation.
- `src/indicia/comparison.py`: per-unit ranges across scenarios and optional explicit baseline deltas.
- `src/indicia/decisions.py`: Top-k and threshold decision rules, Jaccard overlap, Spearman rank correlation, selection counts/frequencies.
- `src/indicia/validation.py`: basic metadata and unit-universe warnings.
- `src/indicia/provenance.py`: strict JSON serialization, SHA-256 content fingerprints, execution manifest metadata.
- `src/indicia/reporting.py`: JSON and Markdown rendering helpers.
- `tests/`: unit tests for scenarios, decisions, comparison, provenance, and reporting.
- `examples/territorial/decision_stability.py`: synthetic demonstration only; no real municipal data.
- `.github/workflows/ci.yml`: pytest matrix on Python 3.10, 3.11, 3.12, and 3.13.
- `README.md`, `docs/SCIENTIFIC_CONTRACT.md`, and `docs/ROADMAP.md`: scope, interpretation safeguards, and planned work.

## 3. Implemented behavior — do not overstate it

The current branch can:
1. Execute caller-supplied scenario functions that return unit IDs and finite numeric estimates.
2. Compare estimates over the intersection of units shared by scenarios.
3. Report minimum, maximum, and range across supplied alternatives.
4. Calculate differences from a baseline only when the caller explicitly names a baseline scenario.
5. Apply Top-k rules (highest/lowest, deterministic ID tie-breaking or include-all ties).
6. Apply inclusive numeric threshold rules.
7. Compare selected sets using Jaccard similarity.
8. Calculate Spearman rank correlation using average ranks for tied estimate values.
9. Report selection counts and frequencies conditional on the scenarios in which each unit is present.
10. Warn about missing source/geography metadata and differing unit universes.
11. Fingerprint strict JSON-compatible metadata and produce a basic execution manifest.
12. Render supplied report dictionaries to JSON or Markdown.

It does **not** yet implement statistical uncertainty propagation, bootstrap, Monte Carlo, causal inference, spatial interpolation, spatial weights, geographic validation, automated data ingestion, external validation, a full evidence-report orchestrator, or adapters to EXPVIDA, Mosaico-SUS, Mosaico Territorial, MISM2, or MISM3.

The current package is a small scenario-comparison foundation. It is not yet a general scientific calculator, a discovery engine, or a system that generates publishable papers.

## 4. Defects found and corrected before this handoff

The first CI run passed, but the initial tests did not cover several important edge cases. The following corrections were committed to the feature branch:

### 4.1 Spearman ties
Earlier code assigned ordinal ranks after breaking ties by unit ID. This did not implement average ranks for tied values and could distort Spearman correlation. It now calculates average ranks from the actual shared-unit estimate values.

### 4.2 Unit identifiers
Earlier scenario execution coerced every unit ID to `str`. Distinct keys such as integer `1` and string `"1"` could collide and silently overwrite one another. The execution contract now requires non-empty string unit IDs and rejects non-string identifiers.

### 4.3 Decision-rule parameters
Earlier Top-k validation allowed values such as booleans and non-integer numbers to pass construction and fail later during slicing. It now requires a positive integer and rejects booleans. Threshold rules now require finite numeric values and reject booleans and numeric strings.

### 4.4 Selection frequencies with different unit universes
When differing universes were explicitly allowed, the old denominator counted every scenario, including scenarios in which a unit did not exist. Frequencies now use only scenarios containing that unit, and the output includes `scenario_presence_counts`. These remain descriptive scenario frequencies, not probabilities.

### 4.5 Provenance serialization
Earlier fingerprint serialization used `default=str`, which silently converted unsupported Python objects to text and could create misleading fingerprints. It now rejects unsupported values, non-finite numbers, and non-string dictionary keys before hashing.

### 4.6 Averages across methodological scenarios
Earlier comparison code returned a mean and population standard deviation across scenarios. Methodological alternatives are not necessarily a random sample or exchangeable observations, so these summaries could invite invalid interpretation. They were removed. The comparison now reports per-unit values, min/max/range, and optional changes from an explicitly selected baseline.

## 5. CI evidence and exact limitation

GitHub Actions previously completed successfully on the pre-final comparison/provenance revision:
- Run #5 (push) and run #6 (pull request) passed.
- All four Python jobs passed.
- The Python 3.10 job log explicitly reported **36 passed**.
- Those runs validated commit `b9fcefec23aefdfbfae835a79900a59ffd4aa9de`, not the current audited commit `67f84d1d1fe80920a92ffbc839abf338158650d2`.

The current commit adds further comparison and strict JSON-key tests. Therefore, do not claim that the current HEAD is CI-green until the Actions run for the current SHA has completed successfully. Check the workflow run and all matrix jobs.

No local test execution is claimed in this audit.

## 6. Important remaining gaps

### Release and repository hygiene
- Add a root `LICENSE` only after the owner confirms the intended license. The current MIT declaration in `pyproject.toml` and the absence of a license file are inconsistent.
- Add `CITATION.cff` only after authorship and citation metadata are confirmed.
- Add package build/install smoke validation to CI; the current workflow installs editable source and runs pytest but does not explicitly build and install a wheel.
- Consider linting and static type checking after agreeing on tooling and configuration.
- Protect `main` and require passing CI before merging.
- No release/tag/DOI exists yet.

### Scientific design
- There is no independent reference implementation or golden dataset.
- The current synthetic example is a demonstration of mechanics, not empirical validation.
- No protocol yet defines how a scenario is scientifically justified, selected, weighted, or excluded.
- No uncertainty model is implemented. Scenario dispersion must not be labelled as a confidence interval.
- No validation against external observations or reference estimates exists.
- The current metadata audit is intentionally basic; it does not assess data completeness, small-area reliability, bias, causal identification, measurement validity, or external validity.
- No adapter contract has yet been tested against any of the user's existing research libraries.
- No complete report orchestration currently combines execution, comparison, audit, provenance, and interpretation into one public high-level API.

### API and engineering review still needed
- Review direct construction of `ScenarioResult` and invalid mappings in all public functions.
- Review numeric overflow and extreme-value behavior.
- Review empty/common-unit edge cases and interpretation of Jaccard when selected sets are empty.
- Decide whether Spearman should use all pairwise common units (current behavior) and document the estimand.
- Define the semantics of a threshold rule's rank-correlation output; currently rank correlation is estimate ordering, independent of threshold selection.
- Decide whether a scenario's `run` callable should receive an execution context rather than closing over arbitrary state.
- Decide what provenance must be captured: source file hashes, source release/version, parameters, geography definition, dependency lock, and environment.
- Add property-based or reference tests if justified; do not add complexity just to increase test count.

## 7. Instructions for the independent Copilot review

Copilot is not assumed to have GitHub access. Treat this document as the supplied repository snapshot summary, but inspect the actual local workspace files if they are present. Do not invent file contents or test results.

Perform a read-only, independent code review of the current INDICIA 0.1 foundation. Do not modify files, create commits, branches, or pull requests.

Required review:
1. Confirm the file inventory and package import/build structure.
2. Independently inspect every source file and every test file listed above.
3. Verify the mathematical correctness of average-rank Spearman, Jaccard, Top-k tie policies, threshold inclusivity, per-unit selection frequencies, and baseline deltas.
4. Try to identify edge cases not covered by tests, especially empty sets, ties, different unit universes, non-finite values, invalid IDs, invalid parameter types, and integer overflow.
5. Check whether public API behavior is internally consistent and whether error messages are useful.
6. Assess whether the current claims in README and docs match actual implementation.
7. Identify any scientifically misleading metric, interpretation, or API name.
8. Evaluate package metadata, Python compatibility, CI coverage, and release hygiene.
9. Separate findings into Critical, High, Medium, Low, and Informational, with exact file/line references, reproducible examples, impact, and recommended fix.
10. Explicitly state what cannot be verified from the supplied workspace.

Do not:
- claim statistical uncertainty, causal inference, spatial analysis, external validation, or article generation is implemented;
- add dependencies or architectural layers without a concrete requirement;
- introduce Pandas, NumPy, SciPy, GeoPandas, scikit-learn, or machine learning merely because they are common scientific libraries;
- connect to or modify other repositories;
- change the scientific scope or add speculative modules;
- run or claim tests that were not actually executed.

Expected output: a prioritized independent audit report and a concise recommendation on whether this foundation is technically sound enough to proceed to a deliberately scoped 0.2 design. Do not approve a release or merge.
