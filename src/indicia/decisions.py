"""Explicit decision rules and decision-stability metrics."""
import math
from dataclasses import dataclass
from collections.abc import Mapping, Sequence

@dataclass(frozen=True)
class TopKRule:
    k: int
    direction: str = "highest"
    tie_policy: str = "stable_id"
    def __post_init__(self):
        if isinstance(self.k, bool) or not isinstance(self.k, int) or self.k < 1:
            raise ValueError("k must be a positive integer")
        if self.direction not in {"highest", "lowest"}:
            raise ValueError("direction must be 'highest' or 'lowest'")
        if self.tie_policy not in {"stable_id", "include_all"}:
            raise ValueError("tie_policy must be 'stable_id' or 'include_all'")
    def select(self, estimates: Mapping[str, float]) -> set[str]:
        _validate(estimates)
        ordered = sorted(estimates.items(), key=lambda item: ((-item[1] if self.direction == "highest" else item[1]), item[0]))
        if self.k >= len(ordered):
            return {u for u, _ in ordered}
        if self.tie_policy == "stable_id":
            return {u for u, _ in ordered[:self.k]}
        cutoff = ordered[self.k - 1][1]
        return {u for u, v in ordered if (v >= cutoff if self.direction == "highest" else v <= cutoff)}

@dataclass(frozen=True)
class ThresholdRule:
    threshold: float
    direction: str = "at_least"
    def __post_init__(self):
        if isinstance(self.threshold, bool) or not isinstance(self.threshold, (int, float)) or not math.isfinite(float(self.threshold)):
            raise ValueError("threshold must be a finite number")
        if self.direction not in {"at_least", "at_most"}:
            raise ValueError("direction must be 'at_least' or 'at_most'")
    def select(self, estimates: Mapping[str, float]) -> set[str]:
        _validate(estimates)
        return {u for u, v in estimates.items() if (v >= self.threshold if self.direction == "at_least" else v <= self.threshold)}

def _validate(estimates):
    if not isinstance(estimates, Mapping) or not estimates:
        raise ValueError("Decision rule requires a non-empty mapping of estimates")
    for unit, value in estimates.items():
        if not isinstance(unit, str) or not unit.strip():
            raise ValueError("Unit IDs must be non-empty strings")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError(f"Estimate for {unit!r} must be finite and numeric")

def _average_ranks(values: Sequence[float]) -> list[float]:
    ordered = sorted(enumerate(values), key=lambda x: x[1])
    ranks = [0.0] * len(values)
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and ordered[end][1] == ordered[start][1]:
            end += 1
        average = (start + 1 + end) / 2
        for pos in range(start, end):
            ranks[ordered[pos][0]] = average
        start = end
    return ranks

def _spearman(x, y):
    if len(x) != len(y) or len(x) < 2:
        return None
    rx, ry = _average_ranks(x), _average_ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    dx, dy = [v - mx for v in rx], [v - my for v in ry]
    vx, vy = sum(v * v for v in dx), sum(v * v for v in dy)
    if vx == 0 or vy == 0:
        return None
    return sum(a * b for a, b in zip(dx, dy)) / math.sqrt(vx * vy)

def evaluate_decision_stability(
    estimates_by_scenario: Mapping[str, Mapping[str, float]],
    rule: TopKRule | ThresholdRule,
    *,
    require_same_universe: bool = True,
) -> dict:
    """Apply one fixed rule across scenarios; frequencies are descriptive only.

    An empty selection has no information about agreement. Its pairwise Jaccard
    similarity is therefore NaN, never 1.0, and is explicitly flagged.
    """
    if not isinstance(estimates_by_scenario, Mapping) or not estimates_by_scenario:
        raise ValueError("At least one scenario is required")
    if not isinstance(rule, (TopKRule, ThresholdRule)):
        raise TypeError("rule must be a TopKRule or ThresholdRule")
    ids = list(estimates_by_scenario)
    if any(not isinstance(sid, str) or not sid.strip() for sid in ids):
        raise ValueError("Scenario IDs must be non-empty strings")
    for values in estimates_by_scenario.values():
        _validate(values)
    universes = [set(values) for values in estimates_by_scenario.values()]
    if require_same_universe and any(universe != universes[0] for universe in universes[1:]):
        raise ValueError("Scenarios have different unit universes")
    common = set.intersection(*universes)
    selections = {sid: rule.select(values) for sid, values in estimates_by_scenario.items()}
    pairwise = []
    for i, left in enumerate(ids):
        for right in ids[i + 1:]:
            a, b = selections[left], selections[right]
            union = a | b
            both_empty = not a and not b
            pairwise.append({
                "scenario_a": left, "scenario_b": right,
                "intersection_size": len(a & b), "union_size": len(union),
                "jaccard": float("nan") if both_empty else len(a & b) / len(union),
                "selection_a_empty": not a,
                "selection_b_empty": not b,
                "both_selections_empty": both_empty,
                "symmetric_difference_size": len(a ^ b),
            })
    presence = {unit: sum(unit in universe for universe in universes) for unit in sorted(set.union(*universes))}
    counts = {unit: sum(unit in selections[sid] for sid in ids if unit in estimates_by_scenario[sid]) for unit in sorted(set.union(*universes))}
    frequencies = {unit: counts[unit] / presence[unit] for unit in counts}
    correlations = []
    for i, left in enumerate(ids):
        for right in ids[i + 1:]:
            shared = sorted(set(estimates_by_scenario[left]) & set(estimates_by_scenario[right]))
            rho = _spearman(
                [estimates_by_scenario[left][unit] for unit in shared],
                [estimates_by_scenario[right][unit] for unit in shared],
            ) if len(shared) >= 2 else None
            correlations.append({
                "scenario_a": left, "scenario_b": right,
                "spearman_rank_correlation": rho, "units_compared": len(shared),
            })
    info = {"type": type(rule).__name__}
    if isinstance(rule, TopKRule):
        info.update(k=rule.k, direction=rule.direction, tie_policy=rule.tie_policy)
    else:
        info.update(threshold=rule.threshold, direction=rule.direction)
    return {
        "rule": info, "scenario_ids": ids,
        "selections": {key: sorted(value) for key, value in selections.items()},
        "pairwise": pairwise, "selection_counts": counts,
        "scenario_presence_counts": presence,
        "selection_frequencies": frequencies,
        "rank_correlations": correlations,
        "unit_universe_comparable": all(universe == universes[0] for universe in universes),
        "units_missing_from_some_scenarios": sorted(set.union(*universes) - common),
        "interpretation": "Selection frequencies are conditional on scenarios containing each unit; they describe supplied scenarios only and are not probabilities that a unit is truly a priority. Pairwise Jaccard is undefined (NaN) when both selections are empty because that comparison contains no information about agreement.",
    }
