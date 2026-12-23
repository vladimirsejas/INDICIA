import pytest
from indicia.decisions import ThresholdRule, TopKRule, evaluate_decision_stability

def test_top_k_highest_ties_are_deterministic():
    assert TopKRule(2).select({"b": 4, "a": 4, "c": 1}) == {"a", "b"}

def test_top_k_include_all_boundary_ties():
    assert TopKRule(1, tie_policy="include_all").select({"a": 10, "b": 10, "c": 5}) == {"a", "b"}

def test_top_k_lowest():
    assert TopKRule(1, direction="lowest").select({"a": 5, "b": 2}) == {"b"}

def test_threshold_is_inclusive():
    assert ThresholdRule(5).select({"a": 5, "b": 4}) == {"a"}

@pytest.mark.parametrize("k", [True, 1.5, "2", 0])
def test_top_k_rejects_invalid_k(k):
    with pytest.raises(ValueError):
        TopKRule(k)

@pytest.mark.parametrize("threshold", [True, "5", float("nan"), float("inf")])
def test_threshold_rejects_invalid_values(threshold):
    with pytest.raises(ValueError):
        ThresholdRule(threshold)

def test_jaccard_identical_selections():
    result = evaluate_decision_stability({"s1": {"a": 2, "b": 1}, "s2": {"a": 3, "b": 0}}, TopKRule(1))
    assert result["pairwise"][0]["jaccard"] == 1.0

def test_changed_decision_is_reported():
    result = evaluate_decision_stability({"s1": {"a": 9, "b": 8, "c": 1}, "s2": {"a": 2, "b": 8, "c": 10}}, TopKRule(1))
    assert result["selections"] == {"s1": ["a"], "s2": ["c"]}
    assert result["pairwise"][0]["jaccard"] == 0.0

def test_frequencies_are_descriptive():
    result = evaluate_decision_stability({"s1": {"a": 9, "b": 1}, "s2": {"a": 8, "b": 2}}, TopKRule(1))
    assert result["selection_frequencies"] == {"a": 1.0, "b": 0.0}
    assert "not probabilities" in result["interpretation"]

def test_different_universes_are_rejected_by_default():
    with pytest.raises(ValueError, match="different unit universes"):
        evaluate_decision_stability({"s1": {"a": 1}, "s2": {"b": 2}}, TopKRule(1))

def test_spearman_uses_average_ranks_for_ties():
    result = evaluate_decision_stability(
        {"s1": {"a": 10, "b": 10, "c": 1}, "s2": {"a": 1, "b": 10, "c": 10}},
        TopKRule(1),
    )
    assert result["rank_correlations"][0]["spearman_rank_correlation"] == pytest.approx(-0.5)

def test_different_universes_frequency_uses_only_present_scenarios():
    result = evaluate_decision_stability(
        {"s1": {"a": 10, "b": 1}, "s2": {"a": 1, "c": 10}},
        TopKRule(1), require_same_universe=False,
    )
    assert result["scenario_presence_counts"] == {"a": 2, "b": 1, "c": 1}
    assert result["selection_frequencies"] == {"a": 0.5, "b": 0.0, "c": 1.0}
    assert result["rank_correlations"][0]["units_compared"] == 1
    assert result["rank_correlations"][0]["spearman_rank_correlation"] is None
