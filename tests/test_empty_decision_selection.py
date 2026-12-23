import json
import math

from indicia.decisions import ThresholdRule, evaluate_decision_stability
from indicia.reporting import report_to_json, report_to_markdown


def test_two_empty_selections_have_undefined_jaccard_and_explicit_flag():
    result = evaluate_decision_stability(
        {"s1": {"a": 1, "b": 2}, "s2": {"a": 3, "b": 4}},
        ThresholdRule(10),
    )
    pair = result["pairwise"][0]
    assert math.isnan(pair["jaccard"])
    assert pair["selection_a_empty"] is True
    assert pair["selection_b_empty"] is True
    assert pair["both_selections_empty"] is True


def test_one_empty_and_one_nonempty_selection_have_zero_jaccard():
    result = evaluate_decision_stability(
        {"s1": {"a": 1, "b": 2}, "s2": {"a": 3, "b": 4}},
        ThresholdRule(3),
    )
    pair = result["pairwise"][0]
    assert pair["jaccard"] == 0.0
    assert pair["selection_a_empty"] is True
    assert pair["selection_b_empty"] is False
    assert pair["both_selections_empty"] is False


def test_equal_nonempty_selections_have_jaccard_one():
    result = evaluate_decision_stability(
        {"s1": {"a": 5, "b": 6}, "s2": {"a": 7, "b": 8}},
        ThresholdRule(5),
    )
    pair = result["pairwise"][0]
    assert pair["jaccard"] == 1.0
    assert pair["selection_a_empty"] is False
    assert pair["selection_b_empty"] is False


def test_reports_handle_nan_jaccard_without_emitting_invalid_json():
    result = evaluate_decision_stability(
        {"s1": {"a": 1}, "s2": {"a": 2}},
        ThresholdRule(10),
    )
    report = {"decision_stability": result}
    payload = json.loads(report_to_json(report))
    assert payload["decision_stability"]["pairwise"][0]["jaccard"] is None
    markdown = report_to_markdown(report)
    assert "n/a (undefined)" in markdown
    assert "both" in markdown
