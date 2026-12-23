# INDICIA — Scientific contract

## Distinct concepts
- **Sensitivity:** how estimates change under specified changes to inputs or methods.
- **Robustness:** whether results persist across scientifically defensible alternatives.
- **Uncertainty:** limitations in knowledge or variability represented under an explicitly justified model.
- **Validation:** evaluation against mathematical properties, reference results, independent data, or pre-established criteria.
- **Decision stability:** whether a fixed rule selects the same units across scenarios.

These concepts are not interchangeable.

## Comparability
Estimate comparisons summarize the common unit intersection and flag different universes. This is not a missing-data correction. Decision stability rejects different universes by default.

## Decision rules
Top-k requires direction and tie policy. Stable-ID resolves ties deterministically by unit ID. Include-all includes every unit tied at the kth value and may return more than k. Threshold comparisons are inclusive.

## Interpretation limits
- Jaccard measures overlap, not correctness.
- Spearman measures rank association, not equality.
- Selection frequency is descriptive across supplied scenarios, not a probability of true priority.
- Stable results can still be biased.
- Instability does not prove a method is wrong.
- Statistical significance and practical importance are separate.

## Provenance
The provenance module fingerprints JSON-serializable configuration and metadata. It does not automatically hash arbitrary files, freeze dependencies, capture the complete operating system, or guarantee bitwise reproducibility. Callers should supply input file hashes.

## Initial validation level
The package demonstrates computational behavior and tests mathematical properties on controlled examples. Empirical validity requires domain-specific data, external references, and a separate protocol.
