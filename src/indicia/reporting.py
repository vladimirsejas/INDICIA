"""JSON and Markdown report exports."""
import json
from typing import Any,Mapping
def report_to_json(report:Mapping[str,Any],*,indent:int=2)->str: return json.dumps(report,ensure_ascii=False,indent=indent,sort_keys=True,allow_nan=False)
def report_to_markdown(report:Mapping[str,Any])->str:
    lines=["# INDICIA — Robustness report","",f"**Audit status:** {report.get('audit',{}).get('status','not-run')}","","## Scenarios",""]
    lines += [f"- `{sid}`" for sid in report.get("scenario_ids",[])]
    lines += ["","## Decision stability",""]; decision=report.get("decision_stability")
    if decision:
        lines += [f"Rule: `{decision.get('rule',{})}`","","| Unit | Selection frequency across scenarios |","|---|---:|"]
        lines += [f"| `{u}` | {freq:.3f} |" for u,freq in decision.get("selection_frequencies",{}).items()]
        lines += ["","> Frequencies describe supplied scenarios only; they are not probabilities of true priority."]
    else: lines.append("No decision rule was evaluated.")
    lines += ["","## Warnings",""]; warnings=report.get("audit",{}).get("warnings",[])
    lines += [f"- **{w['code']}**: {w['message']}" for w in warnings] if warnings else ["No warnings recorded."]
    lines += ["","## Limitations","Scenario variation is not automatically a probability distribution, confidence interval, causal validation, or proof of absence of bias."]
    return "\n".join(lines)+"\n"
