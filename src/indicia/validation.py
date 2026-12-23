"""Input and evidence-quality checks."""
from collections import Counter
from collections.abc import Sequence
from .models import ScenarioResult
def audit_results(results:Sequence[ScenarioResult])->dict:
    if not results: return {"status":"error","errors":[{"code":"NO_SCENARIOS","message":"No scenario results supplied."}],"warnings":[]}
    issues=[]; ids=[r.scenario_id for r in results]
    duplicates=[k for k,n in Counter(ids).items() if n>1]
    if duplicates: issues.append({"severity":"error","code":"DUPLICATE_SCENARIO_ID","message":f"Duplicate IDs: {duplicates}"})
    sets=[set(r.estimates) for r in results]; union,common=set.union(*sets),set.intersection(*sets)
    if len(results)>1 and any(s!=sets[0] for s in sets[1:]): issues.append({"severity":"warning","code":"INCOMPATIBLE_UNIT_UNIVERSES","message":f"Different unit sets: {len(common)} common; {len(union-common)} absent from some scenarios."})
    for r in results:
        if not r.data_source: issues.append({"severity":"warning","code":"DATA_SOURCE_NOT_RECORDED","scenario_id":r.scenario_id,"message":"No data source/version recorded."})
        if not r.geography: issues.append({"severity":"warning","code":"GEOGRAPHY_NOT_RECORDED","scenario_id":r.scenario_id,"message":"No geography/unit definition recorded."})
    errors=[i for i in issues if i["severity"]=="error"]; warnings=[i for i in issues if i["severity"]=="warning"]
    return {"status":"error" if errors else ("warning" if warnings else "ok"),"errors":errors,"warnings":warnings,"scenario_count":len(results),"common_unit_count":len(common)}
