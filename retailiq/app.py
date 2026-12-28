"""Local, read-only API: aggregate experiment artifacts, not sensitive raw rows."""
from pathlib import Path
from functools import lru_cache
import json, os
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from .decision import simulate

ROOT=Path(__file__).resolve().parents[1]
RESULTS=Path(os.environ.get("RETAILIQ_RESULTS", str(ROOT/"results"))).resolve()
app=FastAPI(title="CertaintyEdge | Retail decision laboratory",version="2.0.0")
def read(name):
    return json.loads((RESULTS/name).read_text(encoding="utf-8"))
@lru_cache
def forecasts():
    return pd.read_csv(RESULTS/"forecasts.csv",dtype={"product_code":str}).fillna("")
@app.get("/api/overview")
def overview():
    return {"warehouse":read("warehouse_report.json"),"forecast":read("forecast_report.json"),
            "decisions":read("decision_report.json"),"products":read("products.json")}
@app.get("/api/forecast/{product_code}")
def product_forecast(product_code:str,shortage_cost:float=Query(9,gt=0,le=100)):
    rows=forecasts()
    rows=rows[rows.product_code==product_code].sort_values("origin")
    if rows.empty: raise HTTPException(404,"Product not in evaluated cohort.")
    return {"product_code":product_code,"forecasts":rows.to_dict(orient="records"),
            "simulation":simulate(rows,1,shortage_cost,details=True)}
@app.get("/api/policies")
def policies(shortage_cost:float=Query(9,gt=0,le=100)):
    if shortage_cost in (4,9,19): return read("decision_report.json")[str(int(shortage_cost))]
    return simulate(forecasts(),1,shortage_cost)
@app.get("/health")
def health():
    return {"status":"ok","artifact_files_ready":all((RESULTS/f).exists() for f in ["forecasts.csv","warehouse_report.json","forecast_report.json","decision_report.json","products.json","research_report.json","research_scenarios.json","backtest_predictions.csv","research_products.json"])}
@app.get("/")
def index():
    return FileResponse(ROOT/"retailiq/static/index.html")
app.mount("/static",StaticFiles(directory=ROOT/"retailiq/static"),name="static")

# v2: API serves measured backtests and a scenario explorer, alongside the v1 demo.
from .research import RATIOS, CAPACITIES, FEES, scenario_key, simulate_research
@lru_cache
def research_report():
    return read("research_report.json")
@lru_cache
def research_scenarios():
    return read("research_scenarios.json")
@lru_cache
def research_predictions():
    return pd.read_csv(RESULTS/"backtest_predictions.csv",dtype={"product_code":str},float_precision="round_trip")
def validate_scenario(ratio,capacity,fee):
    if ratio not in RATIOS or capacity not in (10,20,40) or fee not in FEES:
        raise HTTPException(422,"Allowed ratios: 4, 9, 19; capacities: 10, 20, 40 percent; fees: 0, 5, 20.")

@app.get("/api/v2/research")
def research_overview():
    return {"research":research_report(),"warehouse":read("warehouse_report.json"),"products":read("research_products.json")}

@app.get("/api/v2/scenario")
def research_scenario(ratio:int=9,capacity:int=20,fee:int=5):
    validate_scenario(ratio,capacity,fee)
    return research_scenarios()[scenario_key(ratio,capacity/100,fee)]

@lru_cache(maxsize=3)
def detailed_scenario(fold,ratio,capacity,fee):
    selected=next((f for f in research_report()["folds"] if f["id"]==fold),None)
    if selected is None:raise HTTPException(404,"Unknown fold.")
    all_rows=research_predictions()
    frame=all_rows[all_rows.fold==fold]
    result=simulate_research(frame,selected["gates"][str(ratio)],ratio,capacity/100,fee,trace=True)
    return result

@app.get("/api/v2/product/{product_code}")
def research_product(product_code:str,fold:str="autumn",ratio:int=9,capacity:int=20,fee:int=5):
    validate_scenario(ratio,capacity,fee)
    all_rows=research_predictions()
    frame=all_rows[(all_rows.fold==fold)&(all_rows.product_code==product_code)].sort_values("origin")
    if frame.empty:raise HTTPException(404,"Product not in this fold.")
    result=detailed_scenario(fold,ratio,capacity,fee)
    return {"product_code":product_code,"fold":fold,"forecasts":frame.to_dict(orient="records"),
            "trace":[r for r in result["trace"] if r["product_code"]==product_code and r["policy"] in ("ml","adaptive","uncertainty")]}
@app.get("/lab")
def research_lab():
    return FileResponse(ROOT/"retailiq/static/lab.html")

# Optional React build; keep the fully functional no-build interface as default.
FRONTEND=ROOT/"frontend"/"dist"
if FRONTEND.is_dir():
    app.mount("/studio",StaticFiles(directory=FRONTEND,html=True),name="studio")
