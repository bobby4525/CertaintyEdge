import unittest,json,sqlite3
from pathlib import Path
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from retailiq.app import app
from retailiq.forecast import origins
from retailiq.research import (FOLDS, RATIOS, CAPACITIES, FEES, fold_frame, learn_gate,
                                select_switches, simulate_research, scenario_key, interval_stats)
from retailiq.warehouse import SCHEMA
from retailiq.postgres import fingerprint
ROOT=Path(__file__).resolve().parents[1]

class ResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report=json.loads((ROOT/"results/research_report.json").read_text())
        cls.scenarios=json.loads((ROOT/"results/research_scenarios.json").read_text())
        cls.predictions=pd.read_csv(ROOT/"results/backtest_predictions.csv",dtype={"product_code":str},float_precision="round_trip")
    def test_disjoint_fold_tests_and_chronology(self):
        previous=None
        for fold in FOLDS:
            train=origins(*fold["train"]);cal=origins(*fold["calibration"]);test=origins(*fold["test"])
            self.assertLess(train[-1]+pd.Timedelta(days=6),cal[0])
            self.assertLess(cal[-1]+pd.Timedelta(days=6),test[0])
            if previous is not None:self.assertLess(previous,test[0])
            previous=test[-1]+pd.Timedelta(days=6)
    def test_empirical_quantile_features_causal(self):
        dates=pd.date_range("2009-12-01","2011-11-30")
        matrix=np.ones((1,len(dates)))
        window=("2011-05-01","2011-05-14")
        before=fold_frame(matrix,dates,["A"],window)
        i=dates.get_loc("2011-05-01");matrix[:,i:i+7]=100
        after=fold_frame(matrix,dates,["A"],window)
        self.assertEqual(before.iloc[0].emp_q90,after.iloc[0].emp_q90)
        self.assertEqual(after.iloc[0].actual,700)
        self.assertEqual(after.iloc[1].naive,700)
    def test_point_and_interval_outputs(self):
        p=self.predictions
        self.assertEqual(len(p),12000)
        self.assertFalse(p.duplicated(["fold","product_code","origin"]).any())
        self.assertTrue((np.diff(p[["q10","q50","q80","q90","q95"]].to_numpy(),axis=1)>=0).all())
        actual=interval_stats(p.actual,p.lower,p.upper)
        self.assertAlmostEqual(actual["coverage"],self.report["interval"]["coverage"])
    def test_gate_does_not_use_test_outcomes_and_respects_capacity(self):
        f=self.predictions.query("fold=='autumn'").copy()
        gate=self.report["folds"][2]["gates"]["9"]
        for kind in ("adaptive","uncertainty"):
            chosen,_,_=select_switches(f,gate,.2,5,kind)
            f2=f.copy();f2.actual=f2.actual*1000
            after,_,_=select_switches(f2,gate,.2,5,kind)
            self.assertTrue(np.array_equal(chosen,after))
            counts=f.assign(chosen=chosen).groupby("origin").chosen.sum()
            self.assertTrue((counts<=100).all())
            if kind=="uncertainty":self.assertTrue((counts==100).all())
    def test_calibration_support_and_cost_threshold(self):
        cal=pd.DataFrame({"interval_ratio":[1.]*100,"active28":[15]*100,"actual":[10]*100,"q90":[20]*100,"emp_q90":[10]*100})
        gate=learn_gate(cal,9)
        f=cal.assign(origin="2011-10-01",product_code=[f"{i:03d}" for i in range(100)])
        self.assertEqual(select_switches(f,gate,.2,5,"adaptive")[0].sum(),20)
        self.assertEqual(select_switches(f,gate,.2,20,"adaptive")[0].sum(),0)
    def test_all_scenarios_accounting(self):
        self.assertEqual(len(self.scenarios),27)
        for v in self.scenarios.values():
            for p in v["aggregate"].values():
                self.assertEqual(p["demand"],p["fulfilled"]+p["unmet"])
                self.assertEqual(p["ordered"],p["fulfilled"]+p["end_inventory"])
                self.assertEqual(p["total_cost"],p["holding_cost"]+p["shortage_cost"]+p["review_cost"])
                self.assertLessEqual(p["review_rate"],v["capacity"])
                self.assertEqual(p["review_cost"],v["review_fee"]*p["reviews"])
    def test_saved_predictions_recompute_exactly(self):
        for fold in self.report["folds"]:
            frame=self.predictions[self.predictions.fold==fold["id"]]
            result=simulate_research(frame,fold["gates"]["9"],9,.2,5)["policies"]
            self.assertEqual(result,self.scenarios["9:20:5"]["folds"][fold["id"]])
    def test_research_api(self):
        client=TestClient(app);data=client.get("/api/v2/research").json()
        self.assertEqual(data["research"]["observations"],12000)
        code=next(p["product_code"] for p in data["products"] if p["fold"]=="autumn")
        s=client.get("/api/v2/scenario?ratio=9&capacity=20&fee=5")
        self.assertEqual(s.status_code,200);self.assertEqual(s.json(),self.scenarios["9:20:5"])
        self.assertEqual(client.get("/api/v2/scenario?ratio=7").status_code,422)
        out=client.get("/api/v2/product/"+code)
        self.assertEqual(out.status_code,200)
        self.assertEqual(len(out.json()["forecasts"]),8)
        self.assertEqual(len(out.json()["trace"]),24)
        self.assertEqual(client.get("/api/v2/product/missing").status_code,404)
        self.assertEqual(client.get("/lab").status_code,200)
        self.assertIn("javascript",client.get("/static/lab-helpers.mjs").headers["content-type"])
        self.assertEqual(client.get("/static/lab.css").status_code,200)

class PostgresTests(unittest.TestCase):
    def test_source_fingerprint(self):
        with sqlite3.connect(":memory:") as c:
            c.executescript(SCHEMA)
            c.execute("INSERT INTO metadata VALUES ('source_sha256','x')")
            c.execute("INSERT INTO products VALUES ('100','merchandise_candidate','Test')")
            for r in [(1,"A",2,"1","100","Test",2,"2011-01-01",10000,None,"UK","sale",20000,None),
                      (2,"B",2,"1","100","Test",2,"2011-01-01",10000,None,"UK","sale",20000,1)]:
                c.execute("INSERT INTO raw_events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",r)
            c.execute("INSERT INTO daily_demand VALUES ('100','2011-01-01',2,20000)")
            result=fingerprint(c)
            self.assertEqual(result["raw_events"],2)
            self.assertEqual(result["matched_copies"],1)
            self.assertEqual(result["canonical_amount_units"],20000)
            self.assertEqual(result["daily_revenue_units"],20000)
