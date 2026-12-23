"""Synthetic demonstration only; values are not real municipal observations."""
from indicia import AnalysisScenario, TopKRule, audit_results, evaluate_decision_stability
from indicia.scenarios import run_scenarios

def main():
    scenarios=[
        AnalysisScenario("areal","areal_weighting",lambda:{"A":90,"B":82,"C":74,"D":68},data_source="synthetic-v1",geography="synthetic_units"),
        AnalysisScenario("population","population_weighting",lambda:{"A":84,"B":88,"C":72,"D":70},data_source="synthetic-v1",geography="synthetic_units"),
        AnalysisScenario("dasymetric","dasymetric",lambda:{"A":80,"B":91,"C":77,"D":69},data_source="synthetic-v1",geography="synthetic_units"),
    ]
    results=run_scenarios(scenarios); audit=audit_results(results)
    stability=evaluate_decision_stability({r.scenario_id:r.estimates for r in results},TopKRule(k=2))
    print("Audit:",audit["status"]); print("Selections:",stability["selections"])
    print("Selection frequencies:",stability["selection_frequencies"]); print("Pairwise:",stability["pairwise"])
    print("Synthetic data only; not empirical evidence.")
if __name__=="__main__": main()
