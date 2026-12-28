"""Build all experimental artifacts into a new run folder, without altering the demo."""
from pathlib import Path
import argparse, json, shutil
import pandas as pd
from .ingest import ingest
from .audit import audit
from .overlap import investigate
from .warehouse import build
from .forecast import fit
from .decision import run
from .research import evaluate

def rebuild(source, output):
    source,output=Path(source),Path(output)
    output.mkdir(parents=True,exist_ok=False)
    stage=output/"staging"; warehouse=output/"warehouse"; results=output/"results"
    results.mkdir()
    ingest(source,stage)
    audit(stage,results/"audit.json")
    investigate(stage,results/"overlap.json")
    build(stage,results/"overlap.json",warehouse)
    shutil.copyfile(warehouse/"warehouse_report.json",results/"warehouse_report.json")
    fit(warehouse,results)
    run(results)
    c=pd.read_csv(results/"cohort.csv",dtype={"product_code":str})
    p=pd.read_csv(warehouse/"products.csv",dtype={"product_code":str}).fillna("")
    rows=c.merge(p,on="product_code",how="left")[["product_code","description","units"]].to_dict(orient="records")
    (results/"products.json").write_text(json.dumps(rows,ensure_ascii=False),encoding="utf-8")
    evaluate(warehouse,results)
    print("Completed:",results)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",required=True);p.add_argument("--output",required=True);a=p.parse_args();rebuild(a.input,a.output)
