from indicia.comparison import compare_scenarios
from indicia.models import ScenarioResult
from indicia.validation import audit_results
def result(sid,values,source="v1",geography="municipal"):
    return ScenarioResult(sid,"method",values,data_source=source,geography=geography)
def test_comparison_reports_range():
    output=compare_scenarios([result("a",{"x":2,"y":3}),result("b",{"x":5,"y":1})])
    assert output["unit_universe_comparable"]
    assert output["rows"][0]["range"]==3
def test_different_universes_are_flagged():
    output=compare_scenarios([result("a",{"x":1,"y":2}),result("b",{"x":1,"z":2})])
    assert not output["unit_universe_comparable"]
    assert output["units_missing_from_some_scenarios"]==["y","z"]
def test_audit_warns_when_metadata_missing():
    output=audit_results([result("a",{"x":1},None,None)])
    assert output["status"]=="warning"
    assert len(output["warnings"])==2
