"""Reproducible, temporally separated weekly paid-sales forecasting."""
from __future__ import annotations
import argparse, json, math, os
from pathlib import Path
os.environ.setdefault("OMP_NUM_THREADS", "2")
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
import sklearn
import joblib

WINDOWS = {"train": ("2010-03-01", "2011-07-31"), "calibration": ("2011-08-01", "2011-09-30"), "test": ("2011-10-01", "2011-11-30")}
FEATURES = ["last7", "last14", "last28", "last56", "last84", "week2", "week4", "std28", "max28", "active28", "days_since_sale", "month_sin", "month_cos"]
PARAMS = dict(max_iter=100, max_leaf_nodes=24, min_samples_leaf=40, learning_rate=.08, l2_regularization=1., early_stopping=False, random_state=42)

def make_features(history, origin):
    """Rows are SKUs; history ends strictly before the forecast date."""
    weeks = [history[:, -n:].sum(axis=1) for n in (7,14,28,56,84)]
    recent = history[:, -28:]
    since = np.where(recent[:, ::-1] > 0, np.arange(28), 28).min(axis=1)
    angle = (pd.Timestamp(origin).month-1)*2*np.pi/12
    n = len(history)
    return np.column_stack([*weeks, history[:,-14:-7].sum(axis=1),
        history[:,-28:-21].sum(axis=1), recent.std(axis=1), recent.max(axis=1),
        (recent>0).sum(axis=1), since, np.full(n,np.sin(angle)), np.full(n,np.cos(angle))])

def origins(start, end):
    return pd.date_range(start, pd.Timestamp(end)-pd.Timedelta(days=6), freq="7D")

def dataset(matrix, dates, codes, split):
    frames = []
    for origin in origins(*WINDOWS[split]):
        i = dates.get_loc(origin)
        assert i >= 84
        f = pd.DataFrame(make_features(matrix[:,:i],origin), columns=FEATURES)
        f["product_code"] = codes
        f["origin"] = origin.strftime("%Y-%m-%d")
        f["target_end"] = (origin+pd.Timedelta(days=6)).strftime("%Y-%m-%d")
        f["actual"] = matrix[:,i:i+7].sum(axis=1)
        frames.append(f)
    return pd.concat(frames, ignore_index=True)

def ordered_quantiles(models, frame):
    x = frame[FEATURES].to_numpy()
    return np.sort(np.maximum(0,np.column_stack([m.predict(x) for m in models])),axis=1)

def conformal_margin(y, q, level=.8):
    scores = np.maximum(0,np.maximum(q[:,0]-y,y-q[:,2]))
    rank = min(len(scores), math.ceil((len(scores)+1)*level))
    return float(np.sort(scores)[rank-1])

def error(y,p):
    return {"mae":float(np.abs(y-p).mean()),"wape":float(np.abs(y-p).sum()/max(1,y.sum()))}

def fit(warehouse, output, max_products=500):
    warehouse,output=Path(warehouse),Path(output)
    output.mkdir(parents=True,exist_ok=True)
    demand=pd.read_csv(warehouse/"daily_demand.csv",dtype={"product_code":str},parse_dates=["date"])
    train=demand[demand.date <= WINDOWS["train"][1]]
    cohort=(train.groupby("product_code").agg(units=("units","sum"),active_days=("date","nunique"))
            .query("active_days >= 90").sort_values(["units"],ascending=False,kind="stable").head(max_products))
    codes=cohort.index.to_numpy()
    dates=pd.date_range("2009-12-01","2011-11-30")
    matrix=(demand[demand.product_code.isin(codes)].pivot(index="product_code",columns="date",values="units")
            .reindex(index=codes,columns=dates).fillna(0).to_numpy(dtype=float))
    splits={name:dataset(matrix,dates,codes,name) for name in WINDOWS}
    training=splits["train"]
    models=[]
    for quantile in (.1,.5,.9):
        model=HistGradientBoostingRegressor(loss="quantile",quantile=quantile,**PARAMS)
        model.fit(training[FEATURES].to_numpy(),training.actual.to_numpy())
        models.append(model)
        print("Fitted quantile",quantile,flush=True)
    cal=splits["calibration"]
    margin=conformal_margin(cal.actual.to_numpy(),ordered_quantiles(models,cal))
    test=splits["test"].copy()
    q=ordered_quantiles(models,test)
    y=test.actual.to_numpy()
    test["naive"]=test.last7
    test["rolling_mean"]=test.last28/4
    test[["q10","q50","q90"]]=q
    test["lower"]=np.maximum(0,q[:,0]-margin)
    test["upper"]=q[:,2]+margin
    test["interval_ratio"]=(test.upper-test.lower)/np.maximum(test.q50,1)
    test["review_reason"]=np.select(
      [(test.active28<4)&(test.interval_ratio>3),test.active28<4,test.interval_ratio>3],
      ["Sparse recent sales and wide interval","Sparse recent sales","Wide prediction interval"],default="")
    test["review"]=test.review_reason!=""
    metrics={
      "data_proxy":"Observed positive paid merchandise sales; not observed unconstrained demand.",
      "cohort":{"count":len(codes),"selection":"Top training-period units, with at least 90 active training-period dates."},
      "splits":{k:{"first_origin":v.origin.min(),"last_target":v.target_end.max(),"rows":len(v),"weeks":v.origin.nunique()} for k,v in splits.items()},
      "models":{k:error(y,test[k].to_numpy()) for k in ("naive","rolling_mean","q50")},
      "interval":{"nominal":.8,"calibration_margin_units":margin,
        "raw_coverage":float(((y>=q[:,0])&(y<=q[:,2])).mean()),
        "calibrated_coverage":float(((y>=test.lower)&(y<=test.upper)).mean()),
        "mean_calibrated_width":float((test.upper-test.lower).mean())},
      "review":{"count":int(test.review.sum()),"rate":float(test.review.mean()),"rule":"Active sales days in last 28 < 4 OR calibrated width / max(q50,1) > 3."},
      "actual_total_units":int(y.sum()),"algorithm":"HistGradientBoostingRegressor, pooled direct seven-day quantiles",
      "parameters":PARAMS,"sklearn_version":sklearn.__version__}
    cols=["product_code","origin","target_end","actual","naive","rolling_mean","q10","q50","q90","lower","upper","active28","interval_ratio","review","review_reason"]
    test[cols].to_csv(output/"forecasts.csv",index=False,float_format="%.6f")
    cohort.to_csv(output/"cohort.csv")
    joblib.dump({"models":models,"features":FEATURES,"margin":margin,"codes":codes,"windows":WINDOWS},output/"quantile_models.joblib",compress=3)
    (output/"forecast_report.json").write_text(json.dumps(metrics,indent=2),encoding="utf-8")
    print(json.dumps(metrics,indent=2),flush=True)
    return metrics

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--warehouse",default="data/warehouse"); p.add_argument("--output",default="results"); p.add_argument("--max-products",type=int,default=500)
    a=p.parse_args(); fit(a.warehouse,a.output,a.max_products)
