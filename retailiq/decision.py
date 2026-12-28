"""Counterfactual inventory simulation, not an estimate of actual business savings."""
from __future__ import annotations
import argparse, json, math
from pathlib import Path
import pandas as pd

POLICIES = {
 "last_week": "Last week's sales",
 "rolling_mean": "Four-week average",
 "median": "ML median",
 "risk": "ML 90th percentile",
 "review_gate": "Review-gated ML 90th percentile",
}
def target(row, policy):
    if policy=="last_week": return row.naive
    if policy=="rolling_mean": return row.rolling_mean
    if policy=="median": return row.q50
    if policy=="risk": return row.q90
    if policy=="review_gate": return row.rolling_mean if row.review else row.q90
    raise ValueError(policy)

def simulate(frame, holding_cost=1., shortage_cost=9., details=False):
    if not math.isfinite(holding_cost) or not math.isfinite(shortage_cost) or holding_cost<=0 or shortage_cost<=0:
        raise ValueError("Costs must be positive and finite.")
    if frame.empty: raise ValueError("No observations.")
    frame=frame.sort_values(["product_code","origin"])
    summaries={}; trace=[]
    for policy,label in POLICIES.items():
        total={k:0 for k in ("demand","fulfilled","unmet","ordered","holding_unit_weeks","stockout_weeks","review_weeks","end_inventory")}
        for code, rows in frame.groupby("product_code",sort=False):
            stock=0
            for row in rows.itertuples(index=False):
                t=max(0,math.ceil(target(row,policy)))
                order=max(0,t-stock)
                available=stock+order
                demand=int(row.actual)
                fulfilled=min(available,demand)
                unmet=demand-fulfilled
                stock=available-fulfilled
                review=bool(policy=="review_gate" and row.review)
                for k,v in {"demand":demand,"fulfilled":fulfilled,"unmet":unmet,"ordered":order,
                             "holding_unit_weeks":stock,"stockout_weeks":int(unmet>0),"review_weeks":int(review)}.items():
                    total[k]+=v
                if details:
                    trace.append({"policy":policy,"product_code":str(code),"origin":row.origin,"target":t,"order":order,
                                  "fulfilled":fulfilled,"unmet":unmet,"end_inventory":stock,"review":review})
            total["end_inventory"]+=stock
        total.update(label=label,fill_rate=total["fulfilled"]/max(1,total["demand"]),
            holding_cost=total["holding_unit_weeks"]*holding_cost,shortage_cost=total["unmet"]*shortage_cost,
            observations=len(frame))
        total["total_cost"]=total["holding_cost"]+total["shortage_cost"]
        summaries[policy]=total
    return {"assumptions":{"initial_inventory":0,"lead_time_days":0,"holding_cost_per_end_week_unit":holding_cost,
        "shortage_cost_per_lost_unit":shortage_cost,"unmet_demand":"lost sales, no backorders",
        "review_fallback":"Four-week average target; simulated fallback, no actual reviewer.",
        "policy_targets":"Fixed across cost sensitivity scenarios; no per-scenario optimization."},
        "policies":summaries,**({"trace":trace} if details else {})}

def run(results):
    path=Path(results)
    frame=pd.read_csv(path/"forecasts.csv",dtype={"product_code":str})
    report={str(r):simulate(frame,1,r) for r in (4,9,19)}
    (path/"decision_report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report["9"],indent=2))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--results",default="results"); a=p.parse_args(); run(a.results)
