import json
import pytest
from indicia.provenance import canonical_json, content_fingerprint, create_manifest
from indicia.reporting import report_to_json, report_to_markdown

def test_fingerprint_is_independent_of_mapping_order():
    assert content_fingerprint({"a": 1, "b": 2}) == content_fingerprint({"b": 2, "a": 1})

def test_manifest_fingerprint_is_stable():
    first = create_manifest(scenario_metadata=[{"id": "a"}], configuration={"k": 2})
    second = create_manifest(scenario_metadata=[{"id": "a"}], configuration={"k": 2})
    assert first["content_fingerprint"] == second["content_fingerprint"]

@pytest.mark.parametrize("value", [float("nan"), float("inf"), object()])
def test_canonical_json_rejects_non_json_values(value):
    with pytest.raises((ValueError, TypeError)):
        canonical_json({"value": value})

def test_canonical_json_rejects_non_string_keys():
    with pytest.raises(TypeError, match="key"):
        canonical_json({1: "value"})

def test_json_and_markdown_exports():
    report = {"scenario_ids": ["s1"], "audit": {"status": "ok", "warnings": []},
              "decision_stability": {"rule": {"type": "TopKRule"}, "selection_frequencies": {"A": 1.0}}}
    assert json.loads(report_to_json(report))["scenario_ids"] == ["s1"]
    assert "Robustness report" in report_to_markdown(report)
