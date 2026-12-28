"""Retrospective rolling-origin evaluation and budget-constrained policy comparison.

A review flag is a simulated switch to an empirical quantile, NOT human review.
Calibration learns interpretable group-level cost advantages; test outcomes are
never used in the gate. Fixed experimental assumptions are not retailer costs.
"""
from __future__ import annotations
import argparse, json, math, os
from pathlib import Path
os.environ.setdefault("OMP_NUM_THREADS","2")
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from .forecast import FEATURES, PARAMS, make_features, origins, conformal_margin, error

FOLDS = [
    {"id":"spring", "train":("2010-03-01","2011-02-28"),"calibration":("2011-03-01","2011-04-30"),"test":("2011-05-01","2011-06-30")},
    {"id":"summer", "train":("2010-03-01","2011-04-30"),"calibration":("2011-05-01","2011-06-30"),"test":("2011-07-01","2011-08-31")},
    {"id":"autumn", "train":("2010-03-01","2011-07-31"),"calibration":("2011-08-01","2011-09-30"),"test":("2011-10-01","2011-11-30")},
]
QUANTILES = (.1,.5,.8,.9,.95)
QCOLS = ("q10","q50","q80","q90","q95")
RATIOS = {4:"q80",9:"q90",19:"q95"}
CAPACITIES = (.1,.2,.4)
FEES = (0,5,20)
POLICIES = {"last_week":"Last week", "rolling_mean":"Four-week mean",
            "empirical":"Historical cost-matched quantile", "ml":"ML cost-matched quantile",
            "uncertainty":"Uncertainty-only switch", "adaptive":"Calibration-informed switch"}

def fold_frame(matrix, dates, codes, window):
    frames=[]
    for origin in origins(*window):
        i=dates.get_loc(origin)
        if i<84: raise ValueError("Insufficient historical days")
        past=matrix[:,:i]
        f=pd.DataFrame(make_features(past,origin),columns=FEATURES)
        weekly=past[:,-84:].reshape(len(codes),12,7).sum(axis=2)
        f[["emp_"+k for k in QCOLS]]=np.round(np.quantile(weekly,QUANTILES,axis=1).T,8)
        f["seasonal"]=past[:,i-364:i-357].sum(axis=1) if i>=364 else np.nan
        f["product_code"]=codes;f["origin"]=origin.strftime("%Y-%m-%d")
        f["target_end"]=(origin+pd.Timedelta(days=6)).strftime("%Y-%m-%d")
        f["actual"]=matrix[:,i:i+7].sum(axis=1)
        f["naive"]=f.last7;f["rolling_mean"]=f.last28/4
        frames.append(f)
    return pd.concat(frames,ignore_index=True)

def pinball(y,p,q):
    diff=np.asarray(y)-np.asarray(p)
    return float(np.maximum(q*diff,(q-1)*diff).mean())

def interval_stats(y,lo,hi,alpha=.2):
    y,lo,hi=map(np.asarray,(y,lo,hi))
    width=hi-lo
    return {"coverage":float(((y>=lo)&(y<=hi)).mean()),"mean_width":float(width.mean()),
            "mean_interval_score":float((width+2/alpha*np.maximum(lo-y,0)+2/alpha*np.maximum(y-hi,0)).mean())}

def risk_group(frame, thresholds):
    # Two uncertainty cutpoints learned on calibration; recent activity is a predeclared feature.
    bins=np.searchsorted(thresholds,frame.interval_ratio.to_numpy(),side="right")
    sparse=(frame.active28.to_numpy()<8).astype(int)
    return bins+3*sparse

def cost_loss(demand,target,ratio):
    target=np.maximum(0,np.ceil(target))
    return np.maximum(target-demand,0)+ratio*np.maximum(demand-target,0)

def learn_gate(cal,ratio):
    edges=np.quantile(cal.interval_ratio,[1/3,2/3]).tolist()
    groups=risk_group(cal,edges)
    q=RATIOS[ratio]
    benefit=cost_loss(cal.actual,cal[q],ratio)-cost_loss(cal.actual,cal["emp_"+q],ratio)
    stats={}
    for k in range(6):
        vals=np.asarray(benefit)[groups==k]
        stats[str(k)]={"support":int(len(vals)),"mean_single_period_advantage":float(vals.mean()) if len(vals) else 0.}
    return {"edges":edges,"groups":stats,"minimum_support":100,"activity_threshold":8}

def select_switches(frame,gate,capacity,fee,kind):
    """Rank only contemporaneous scores; cap decisions independently for each origin."""
    if not 0<=capacity<=1 or fee<0: raise ValueError("Invalid review scenario")
    if not frame.index.is_unique: raise ValueError("Unique row indices required")
    groups=risk_group(frame,gate["edges"])
    advantage=np.array([gate["groups"][str(g)]["mean_single_period_advantage"] for g in groups])
    support=np.array([gate["groups"][str(g)]["support"] for g in groups])
    rank=frame.interval_ratio.to_numpy() if kind=="uncertainty" else advantage
    ok=np.ones(len(frame),dtype=bool) if kind=="uncertainty" else (advantage>fee)&(support>=gate["minimum_support"])
    work=pd.DataFrame({"origin":frame.origin.to_numpy(),"code":frame.product_code.to_numpy(),
                       "score":rank,"uncertainty":frame.interval_ratio.to_numpy(),"ok":ok,
                       "pos":np.arange(len(frame))})
    chosen=np.zeros(len(frame),dtype=bool)
    for _,rows in work.groupby("origin",sort=False):
        count=math.floor(capacity*len(rows))
        ranked=rows[rows.ok].sort_values(["score","uncertainty","code"],ascending=[False,False,True],kind="stable")
        chosen[ranked.pos.iloc[:count].to_numpy(dtype=int)]=True
    return chosen,groups,advantage

def simulate_research(frame,gate,ratio,capacity,fee,trace=False):
    """Vectorized weekly inventory accounting. Capacity is decided across full cohort."""
    if ratio not in RATIOS or capacity not in CAPACITIES or fee not in FEES: raise ValueError("Unknown scenario")
    frame=frame.sort_values(["origin","product_code"]).reset_index(drop=True)
    origins_list=frame.origin.unique(); codes=frame.product_code.unique()
    n=len(codes)
    if len(frame)!=n*len(origins_list) or frame.duplicated(["origin","product_code"]).any():
        raise ValueError("Expected complete balanced SKU-week grid")
    if not all(np.array_equal(group.product_code.to_numpy(),codes) for _,group in frame.groupby("origin",sort=False)):
        raise ValueError("Grid order mismatch")
    q=RATIOS[ratio]
    adaptive,groups,advantages=select_switches(frame,gate,capacity,fee,"adaptive")
    uncertain,_,_=select_switches(frame,gate,capacity,fee,"uncertainty")
    emp=frame["emp_"+q].to_numpy(); ml=frame[q].to_numpy()
    masks={"uncertainty":uncertain,"adaptive":adaptive}
    plans={"last_week":frame.naive.to_numpy(),"rolling_mean":frame.rolling_mean.to_numpy(),
           "empirical":emp,"ml":ml,"uncertainty":np.where(uncertain,emp,ml),"adaptive":np.where(adaptive,emp,ml)}
    summaries={}; traces=[]
    demand=frame.actual.to_numpy().astype(np.int64).reshape(-1,n)
    for policy,values in plans.items():
        targets=np.ceil(np.maximum(0,values)).astype(np.int64).reshape(-1,n)
        switched=masks.get(policy,np.zeros(len(frame),dtype=bool)).reshape(-1,n)
        stock=np.zeros(n,dtype=np.int64)
        filled=unmet=ordered=holding=stockout=0
        for i,origin in enumerate(origins_list):
            order=np.maximum(0,targets[i]-stock)
            available=stock+order
            served=np.minimum(available,demand[i]); lost=demand[i]-served; stock=available-served
            filled+=int(served.sum());unmet+=int(lost.sum());ordered+=int(order.sum())
            holding+=int(stock.sum());stockout+=int((lost>0).sum())
            if trace:
                for j,code in enumerate(codes):
                    p=i*n+j
                    traces.append({"policy":policy,"product_code":str(code),"origin":str(origin),
                        "target":int(targets[i,j]),"ordered":int(order[j]),"actual":int(demand[i,j]),
                        "fulfilled":int(served[j]),"unmet":int(lost[j]),"end_inventory":int(stock[j]),
                        "switched":bool(switched[i,j]),"risk_group":int(groups[p]),
                        "calibration_advantage":float(advantages[p])})
        reviews=int(switched.sum())
        summaries[policy]={"label":POLICIES[policy],"demand":int(demand.sum()),"fulfilled":filled,"unmet":unmet,
            "ordered":ordered,"holding_unit_weeks":holding,"stockout_weeks":stockout,"end_inventory":int(stock.sum()),
            "reviews":reviews,"review_rate":reviews/len(frame),"observations":len(frame),
            "fill_rate":filled/max(1,int(demand.sum())),"holding_cost":holding,"shortage_cost":ratio*unmet,
            "review_cost":reviews*fee,"total_cost":holding+ratio*unmet+reviews*fee}
    return {"policies":summaries,**({"trace":traces} if trace else {})}

def scenario_key(ratio,capacity,fee):
    return f"{ratio}:{int(capacity*100)}:{fee}"

def aggregate(reports):
    result={}
    for policy,label in POLICIES.items():
        rows=[r[policy] for r in reports]
        row={k:sum(x[k] for x in rows) for k in ("demand","fulfilled","unmet","ordered","holding_unit_weeks","stockout_weeks",
             "end_inventory","reviews","observations","holding_cost","shortage_cost","review_cost","total_cost")}
        row.update(label=label,fill_rate=row["fulfilled"]/max(1,row["demand"]),review_rate=row["reviews"]/row["observations"])
        result[policy]=row
    return result

def evaluate(warehouse,output,max_products=500):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    demand=pd.read_csv(Path(warehouse)/"daily_demand.csv",dtype={"product_code":str},parse_dates=["date"])
    dates=pd.date_range("2009-12-01","2011-11-30")
    reports=[]; frames=[]; scenario_rows={}
    for fold in FOLDS:
        training_demand=demand[demand.date<=fold["train"][1]]
        cohort=(training_demand.groupby("product_code").agg(units=("units","sum"),active_days=("date","nunique"))
                .query("active_days>=90").sort_values("units",ascending=False,kind="stable").head(max_products))
        codes=cohort.index.to_numpy()
        matrix=(demand[demand.product_code.isin(codes)].pivot(index="product_code",columns="date",values="units")
                 .reindex(index=codes,columns=dates).fillna(0).to_numpy(dtype=float))
        splits={key:fold_frame(matrix,dates,codes,fold[key]) for key in ("train","calibration","test")}
        train,cal,test=(splits[k] for k in ("train","calibration","test"))
        fitted=[]
        for q in QUANTILES:
            model=HistGradientBoostingRegressor(loss="quantile",quantile=q,**PARAMS)
            model.fit(train[FEATURES].to_numpy(),train.actual.to_numpy())
            fitted.append(model)
        for f in (cal,test):
            f[list(QCOLS)]=np.round(np.sort(np.maximum(0,np.column_stack([m.predict(f[FEATURES].to_numpy()) for m in fitted])),axis=1),8)
        margin=round(conformal_margin(cal.actual.to_numpy(),cal[["q10","q50","q90"]].to_numpy()),8)
        for f in (cal,test):
            f["lower"]=np.round(np.maximum(0,f.q10-margin),8);f["upper"]=np.round(f.q90+margin,8)
            f["interval_ratio"]=np.round((f.upper-f.lower)/np.maximum(f.q50,1),8)
        gates={str(r):learn_gate(cal,r) for r in RATIOS}
        metrics={k:error(test.actual.to_numpy(),test[k].to_numpy()) for k in ("naive","rolling_mean","seasonal","emp_q50","q50")}
        pin={q:{"ml":pinball(test.actual,test[k],q),"empirical":pinball(test.actual,test["emp_"+k],q)}
             for q,k in zip(QUANTILES,QCOLS)}
        coverage={"ml":interval_stats(test.actual,test.lower,test.upper),
                  "empirical":interval_stats(test.actual,test.emp_q10,test.emp_q90),"calibration_margin":margin}
        report={"id":fold["id"],"cohort_count":len(codes),"actual_units":int(test.actual.sum()),
                "splits":{k:{"start":v.origin.min(),"end":v.target_end.max(),"rows":len(v)} for k,v in splits.items()},
                "point_metrics":metrics,"pinball":pin,"interval":coverage,"gates":gates}
        reports.append(report)
        test["fold"]=fold["id"]
        cols=["fold","product_code","origin","target_end","actual","naive","rolling_mean","seasonal","active28",
              "interval_ratio","lower","upper",*QCOLS,*["emp_"+k for k in QCOLS]]
        frames.append(test[cols])
        for r in RATIOS:
            for c in CAPACITIES:
                for fee in FEES:
                    key=scenario_key(r,c,fee)
                    out=simulate_research(test,gates[str(r)],r,c,fee)["policies"]
                    scenario_rows.setdefault(key,{"ratio":r,"capacity":c,"review_fee":fee,"folds":{}})["folds"][fold["id"]]=out
        print("Evaluated",fold["id"],len(test),"SKU-weeks",flush=True)
    combined=pd.concat(frames,ignore_index=True)
    for v in scenario_rows.values():v["aggregate"]=aggregate(list(v["folds"].values()))
    points={k:error(combined.actual.to_numpy(),combined[k].to_numpy()) for k in ("naive","rolling_mean","seasonal","emp_q50","q50")}
    overall={"schema_version":2,"protocol":"Retrospective three-window backtest; test dates disjoint; each fold's cohort selected from its training history. Autumn repeats the already inspected v1 period.",
             "observations":len(combined),"unique_products":int(combined.product_code.nunique()),"folds":reports,
             "point_metrics":points,"interval":interval_stats(combined.actual,combined.lower,combined.upper),
             "assumptions":{"initial_inventory":0,"lead_time_days":0,"holding_cost":1,"shortage_costs":list(RATIOS),
             "review_capacities":list(CAPACITIES),"review_fees":list(FEES),
             "review_meaning":"Simulated switch from ML quantile to cost-matched empirical quantile; no actual reviewer.",
             "gate":"Calibration-only six groups (tertiles of interval ratio, crossed with active days < 8); requires >=100 observations and estimated single-period advantage > review fee. Rank eligible opportunities by calibration advantage, then uncertainty, then code, with a per-week cap.",
             "costs":"Hypothetical units; zero lead time, lost sales, end-week inventory holding charge, simulated fee per switch. Folds reset inventory."}}
    combined.to_csv(output/"backtest_predictions.csv",index=False,float_format="%.8f")
    products=pd.read_csv(Path(warehouse)/"products.csv",dtype={"product_code":str}).fillna("")
    labels=combined[["fold","product_code"]].drop_duplicates().merge(products,on="product_code",how="left")
    (output/"research_products.json").write_text(json.dumps(labels[["fold","product_code","description"]].to_dict("records"),ensure_ascii=False),encoding="utf-8")
    (output/"research_report.json").write_text(json.dumps(overall,indent=2),encoding="utf-8")
    (output/"research_scenarios.json").write_text(json.dumps(scenario_rows,separators=(",",":")),encoding="utf-8")
    print(json.dumps({"observations":overall["observations"],"point_metrics":points,"interval":overall["interval"],
                      "default":scenario_rows["9:20:5"]["aggregate"]},indent=2),flush=True)
    return overall

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--warehouse",default="data/warehouse");p.add_argument("--output",default="results")
    a=p.parse_args();evaluate(a.warehouse,a.output)
