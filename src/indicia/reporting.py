"""JSON and Markdown report exports."""
import json
import math
from typing import Any, Mapping


def _json_safe(value: Any) -> Any:
    """Replace non-finite floats with null so strict JSON exports remain valid."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Mapping):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def report_to_json(report: Mapping[str, Any], *, indent: int = 2) -> str:
    return json.dumps(
        _json_safe(report), ensure_ascii=False, indent=indent,
        sort_keys=True, allow_nan=False,
    )


def report_to_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# INDICIA — Robustness report", "",
        f"**Audit status:** {report.get('audit', {}).get('status', 'not-run')}",
        "", "## Scenarios", "",
    ]
    lines += [f"- `{sid}`" for sid in report.get("scenario_ids", [])]
    lines += ["", "## Decision stability", ""]
    decision = report.get("decision_stability")
    if decision:
        lines += [
            f"Rule: `{decision.get('rule', {})}`", "",
            "| Unit | Selection frequency across scenarios |",
            "|---|---:|",
        ]
        lines += [
            f"| `{unit}` | {frequency:.3f} |"
            for unit, frequency in decision.get("selection_frequencies", {}).items()
        ]
        lines += ["", "| Scenario A | Scenario B | Jaccard | Empty selection |",
                  "|---|---|---:|---|"]
        for pair in decision.get("pairwise", []):
            jaccard = pair.get("jaccard")
            jaccard_text = "n/a (undefined)" if isinstance(jaccard, float) and math.isnan(jaccard) else f"{jaccard:.3f}"
            empty_text = "both" if pair.get("both_selections_empty") else (
                "A" if pair.get("selection_a_empty") else (
                    "B" if pair.get("selection_b_empty") else "no"
                )
            )
            lines.append(f"| `{pair.get('scenario_a')}` | `{pair.get('scenario_b')}` | {jaccard_text} | {empty_text} |")
        lines += ["", "> Frequencies describe supplied scenarios only; they are not probabilities of true priority."]
    else:
        lines.append("No decision rule was evaluated.")
    lines += ["", "## Warnings", ""]
    warnings = report.get("audit", {}).get("warnings", [])
    lines += [f"- **{warning['code']}**: {warning['message']}" for warning in warnings] if warnings else ["No warnings recorded."]
    lines += [
        "", "## Limitations",
        "Scenario variation is not automatically a probability distribution, confidence interval, causal validation, or proof of absence of bias.",
    ]
    return "\n".join(lines) + "\n"
