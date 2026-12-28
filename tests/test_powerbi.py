"""Offline regression checks for the native BI report and embedded source snapshot.
This does not replace opening Power BI Desktop, refreshing, or validating visuals there.
"""
import base64
from decimal import Decimal
import json
from pathlib import Path
import re
import unittest
import zlib

ROOT=Path(__file__).resolve().parents[1]
BI=ROOT/"bi"
NAME="CertaintyEdge BI"
REP=BI/(NAME+".Report")
SEM=BI/(NAME+".SemanticModel")
def load(path):return json.loads(path.read_text(encoding="utf-8"))
class PowerBITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model=load(SEM/"model.bim")["model"]
        cls.tables={t["name"]:t for t in cls.model["tables"]}
        cls.rows={}
        for name,t in cls.tables.items():
            source="\n".join(t["partitions"][0]["source"]["expression"])
            chunks=json.loads("["+re.search(r"Encoded = Text.Combine\(\{(.*?)\}\)",source).group(1)+"]")
            rows=json.loads(zlib.decompress(base64.b64decode("".join(chunks)),-15))
            cols=[c["name"] for c in t["columns"]]
            assert all(len(r)==len(cols) for r in rows)
            cls.rows[name]=[dict(zip(cols,r)) for r in rows]
    def test_sales_reconciles(self):
        w=load(ROOT/"results/warehouse_report.json")
        rows=self.rows["Sales"]
        self.assertEqual(sum(r["Amount units"] for r in rows),int(Decimal(w["paid_merchandise"]["amount_gbp"])*10000))
        self.assertEqual(sum(r["Units"] for r in rows),w["paid_merchandise"]["units"])
        self.assertEqual(sum(r["Rows"] for r in rows),w["paid_merchandise"]["rows"])
        for m in w["monthly_paid_merchandise"]:
            selected=[r for r in rows if r["Month"]==m["month"]]
            self.assertEqual(sum(r["Amount units"] for r in selected),int(Decimal(m["amount_gbp"])*10000))
            self.assertEqual(sum(r["Units"] for r in selected),m["units"])
            self.assertEqual(sum(r["Rows"] for r in selected),m["rows"])
        self.assertEqual(len(self.rows["Product"]),16)
    def test_forecast_weighted_metrics(self):
        r=load(ROOT/"results/research_report.json")
        rows=self.rows["Forecast"]; n=sum(x["Evaluated rows"] for x in rows)
        self.assertEqual(n,r["observations"])
        for col,key in [("ML absolute error","q50"),("Historical absolute error","emp_q50"),("Mean absolute error","rolling_mean")]:
            self.assertAlmostEqual(sum(x[col] for x in rows)/n,r["point_metrics"][key]["mae"],places=7)
        self.assertAlmostEqual(sum(x["Covered rows"] for x in rows)/n,r["interval"]["coverage"])
    def test_scenario_grid(self):
        scenarios=load(ROOT/"results/research_scenarios.json")
        self.assertEqual(len(self.rows["Scenario"]),27)
        self.assertEqual(len(self.rows["Decision"]),27*3*6)
        metrics={"Total cost":"total_cost","Holding cost":"holding_cost","Shortage cost":"shortage_cost","Switch cost":"review_cost","Fulfilled":"fulfilled","Demand":"demand","Unmet":"unmet","Switches":"reviews","Observations":"observations"}
        for key,s in scenarios.items():
            ratio,cap,fee=key.split(":")
            label=f"{ratio}:1 | {cap}% | fee {fee}"
            for fold,policies in s["folds"].items():
                for policy in policies.values():
                    matches=[r for r in self.rows["Decision"] if r["Scenario"]==label and r["Fold"]==fold.title() and r["Policy"]==policy["label"]]
                    self.assertEqual(len(matches),1)
                    for col,field in metrics.items(): self.assertEqual(matches[0][col],policy[field])
        measures=self.tables["Decision"]["measures"]
        self.assertTrue(all("SELECTEDVALUE" in m["expression"] for m in measures))
    def test_relationship_integrity_and_no_private_identifiers(self):
        self.assertEqual(len(self.model["relationships"]),7)
        for rel in self.model["relationships"]:
            parents=[r[rel["toColumn"]] for r in self.rows[rel["toTable"]]]
            self.assertEqual(len(parents),len(set(parents)))
            children={r[rel["fromColumn"]] for r in self.rows[rel["fromTable"]]}
            self.assertTrue(children.issubset(set(parents)))
        for t in self.tables.values():
            for c in t["columns"]:
                self.assertNotRegex(c["name"].lower(),r"customer|invoice|source_row")
    def test_report_layout_bindings_and_pointers(self):
        pbip=load(BI/(NAME+".pbip"));self.assertEqual(pbip["artifacts"][0]["report"]["path"],REP.name)
        self.assertEqual(load(REP/"definition.pbir")["datasetReference"]["byPath"]["path"],"../"+SEM.name)
        order=load(REP/"definition/pages/pages.json")["pageOrder"];self.assertEqual(len(order),4)
        self.assertEqual(load(REP/"definition/pages/pages.json")["activePageName"],order[0])
        count=0
        for pid in order:
            page=REP/"definition/pages"/pid
            p=load(page/"page.json")
            self.assertEqual(p["name"],pid)
            rectangles=[]
            for vpath in page.glob("visuals/*/visual.json"):
                count+=1;v=load(vpath);pos=v["position"]
                self.assertEqual(vpath.parent.name,v["name"])
                x,y,w,h=(pos[k] for k in ("x","y","width","height"))
                self.assertTrue(x>=0 and y>=0 and w>0 and h>0 and x+w<=p["width"] and y+h<=p["height"])
                for a,b,c,d in rectangles:self.assertTrue(x+w<=a or a+c<=x or y+h<=b or b+d<=y)
                rectangles.append((x,y,w,h))
                for role in v["visual"].get("query",{}).get("queryState",{}).values():
                    for pr in role["projections"]:
                        kind,bind=next(iter(pr["field"].items()))
                        t=self.tables[bind["Expression"]["SourceRef"]["Entity"]]
                        self.assertIn(bind["Property"],[a["name"] for a in t["measures" if kind=="Measure" else "columns"]])
        self.assertEqual(count,29)
