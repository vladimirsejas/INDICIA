"""Compare scenario estimates without treating scenarios as samples."""
from collections.abc import Sequence
from .models import ScenarioResult

def compare_scenarios(
    results: Sequence[ScenarioResult],
    *,
    baseline_scenario_id: str | None = None,
) -> dict:
    """Describe estimate ranges across scenarios; baseline deltas are opt-in.

    Scenarios are methodological alternatives, not a random sample. Therefore
    this function deliberately does not calculate a pooled mean or SD.
    """
    if not results:
        raise ValueError("At least one scenario result is required")
    ids = [result.scenario_id for result in results]
    if len(ids) != len(set(ids)):
        raise ValueError("scenario IDs must be unique")
    if baseline_scenario_id is not None and baseline_scenario_id not in ids:
        raise ValueError("baseline_scenario_id must identify one supplied scenario")
    sets = [set(result.estimates) for result in results]
    common, union = set.intersection(*sets), set.union(*sets)
    if not common:
        raise ValueError("Scenarios have no common units")
    baseline = next((result for result in results if result.scenario_id == baseline_scenario_id), None)
    rows = []
    for unit in sorted(common):
        values = {result.scenario_id: float(result.estimates[unit]) for result in results}
        row = {
            "unit_id": unit,
            "values": values,
            "minimum": min(values.values()),
            "maximum": max(values.values()),
            "range": max(values.values()) - min(values.values()),
        }
        if baseline is not None:
            baseline_value = float(baseline.estimates[unit])
            row["absolute_change_from_baseline"] = {
                scenario_id: value - baseline_value for scenario_id, value in values.items()
            }
        rows.append(row)
    return {
        "scenario_ids": ids,
        "baseline_scenario_id": baseline_scenario_id,
        "common_units": sorted(common),
        "union_units": sorted(union),
        "unit_universe_comparable": all(unit_set == sets[0] for unit_set in sets),
        "units_missing_from_some_scenarios": sorted(union - common),
        "rows": rows,
        "interpretation": (
            "Ranges describe variation across supplied methodological scenarios. "
            "Scenarios are not treated as a random sample; no pooled mean, standard "
            "deviation, probability distribution, or confidence interval is implied."
        ),
    }
