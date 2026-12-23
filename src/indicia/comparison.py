"""Compare estimates over a shared unit universe."""
from collections.abc import Sequence
from statistics import mean,pstdev
from .models import ScenarioResult
def compare_scenarios(results: Sequence[ScenarioResult]) -> dict:
    if not results: raise ValueError("At least one scenario result is required")
    ids=[r.scenario_id for r in results]
    if len(ids)!=len(set(ids)): raise ValueError("scenario IDs must be unique")
    sets=[set(r.estimates) for r in results]
    common,union=set.intersection(*sets),set.union(*sets)
    if not common: raise ValueError("Scenarios have no common units")
    rows=[]
    for unit in sorted(common):
        values=[float(r.estimates[unit]) for r in results]; first=values[0]
        rows.append({"unit_id":unit,"values":{r.scenario_id:float(r.estimates[unit]) for r in results},"minimum":min(values),"maximum":max(values),"range":max(values)-min(values),"mean":mean(values),"population_sd":pstdev(values),"absolute_change_from_first":{r.scenario_id:float(r.estimates[unit])-first for r in results}})
    return {"scenario_ids":ids,"common_units":sorted(common),"union_units":sorted(union),"unit_universe_comparable":all(s==sets[0] for s in sets),"units_missing_from_some_scenarios":sorted(union-common),"rows":rows,"interpretation":"Scenario variation describes sensitivity to specified alternatives; it is not automatically a probability distribution or confidence interval."}
