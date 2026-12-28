import tempfile, unittest, sqlite3, json
from datetime import datetime
from pathlib import Path
import numpy as np
import pandas as pd
from openpyxl import Workbook
from fastapi.testclient import TestClient
from retailiq.ingest import ingest
from retailiq.overlap import investigate
from retailiq.warehouse import build, classify, scale_money
from retailiq.forecast import WINDOWS, origins, make_features, dataset, conformal_margin
from retailiq.decision import simulate
from retailiq.app import app

class WarehouseTest(unittest.TestCase):
    def test_exact_multiset_lineage(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); x=p/"s.xlsx"; b=Workbook()
            h=["Invoice","StockCode","Description","Quantity","InvoiceDate","Price","Customer ID","Country"]
            r=["A1","10000","Item",2,datetime(2011,1,2),2.125,None,"UK"]
            a=b.active;a.title="Year A";a.append(h);a.append(r);a.append(r)
            s=b.create_sheet("Year B");s.append(h);s.append(r);s.append(r)
            s.append(["A2","POST","Postage",1,datetime(2011,1,3),5,None,"UK"])
            b.save(x);ingest(x,p/"stage");investigate(p/"stage",p/"overlap.json")
            report=build(p/"stage",p/"overlap.json",p/"warehouse")
            self.assertEqual((report["raw_rows"],report["canonical_rows"],report["matched_copies"]),(5,3,2))
            self.assertEqual(report["paid_merchandise"]["units"],4)
            with sqlite3.connect(p/"warehouse"/"retailiq.sqlite3") as c:
                self.assertEqual(c.execute("SELECT id,copy_of FROM raw_events WHERE copy_of IS NOT NULL ORDER BY id").fetchall(),[(3,1),(4,2)])
                self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
    def test_money_and_classification(self):
        self.assertEqual(scale_money("2.1251"),21251)
        with self.assertRaises(ValueError): scale_money("2.12511")
        self.assertEqual(classify("POST"),"shipping")
        self.assertEqual(classify("22001A"),"merchandise_candidate")

class ForecastTest(unittest.TestCase):
    def test_windows_disjoint_and_complete(self):
        previous=None
        for start,end in WINDOWS.values():
            o=origins(start,end)
            self.assertLessEqual(o[-1]+pd.Timedelta(days=6),pd.Timestamp(end))
            if previous is not None:self.assertLess(previous,o[0])
            previous=o[-1]+pd.Timedelta(days=6)
    def test_features_causal(self):
        dates=pd.date_range("2009-12-01","2011-11-30")
        m=np.ones((1,len(dates)));idx=dates.get_loc("2011-10-01")
        first=dataset(m,dates,["A"],"test")
        m[:,idx:idx+7]=100
        second=dataset(m,dates,["A"],"test")
        self.assertEqual(first.iloc[0].last7,second.iloc[0].last7)
        self.assertEqual(first.iloc[0].last84,second.iloc[0].last84)
        self.assertEqual(second.iloc[0].actual,700)
        self.assertEqual(second.iloc[1].last7,700)
    def test_calibration_order_statistic(self):
        q=np.array([[0,1,2]]*4);y=np.array([1,2,3,5])
        self.assertEqual(conformal_margin(y,q,.8),3)
    def test_feature_recent_sparsity(self):
        h=np.zeros((2,84));h[0,-1]=5
        v=make_features(h,"2011-01-01")
        self.assertEqual(v[0,9],1);self.assertEqual(v[1,10],28)

class DecisionTest(unittest.TestCase):
    def test_mass_balance_and_review_fallback(self):
        f=pd.DataFrame([dict(product_code="a",origin="2011-10-01",actual=5,naive=4,rolling_mean=6,q50=4,q90=10,review=True),
                        dict(product_code="a",origin="2011-10-08",actual=4,naive=5,rolling_mean=6,q50=4,q90=10,review=False)])
        out=simulate(f,details=True);risk=out["policies"]["risk"];gated=out["policies"]["review_gate"]
        self.assertEqual(risk["ordered"],risk["fulfilled"]+risk["end_inventory"])
        self.assertEqual(risk["demand"],risk["fulfilled"]+risk["unmet"])
        self.assertEqual(risk["total_cost"],risk["holding_unit_weeks"]+9*risk["unmet"])
        self.assertEqual(gated["review_weeks"],1)
        trace=[t for t in out["trace"] if t["policy"]=="review_gate"]
        self.assertEqual(trace[0]["target"],6);self.assertEqual(trace[1]["target"],10)
    def test_cost_validation(self):
        with self.assertRaises(ValueError): simulate(pd.DataFrame(),1,-1)

class ApiTest(unittest.TestCase):
    def test_demo_artifacts_and_endpoints(self):
        c=TestClient(app)
        self.assertTrue(c.get("/health").json()["artifact_files_ready"])
        o=c.get("/api/overview");self.assertEqual(o.status_code,200)
        data=o.json();self.assertEqual(data["warehouse"]["raw_rows"],1067371)
        self.assertEqual(data["forecast"]["splits"]["test"]["rows"],4000)
        code=data["products"][0]["product_code"]
        result=c.get("/api/forecast/"+code);self.assertEqual(result.status_code,200)
        self.assertEqual(len(result.json()["forecasts"]),8)
        self.assertEqual(len(result.json()["simulation"]["trace"]),40)
        self.assertEqual(c.get("/api/forecast/not-a-product").status_code,404)
        self.assertEqual(c.get("/api/policies?shortage_cost=-1").status_code,422)
        self.assertEqual(c.get("/api/policies?shortage_cost=4").status_code,200)
        self.assertEqual(c.get("/").status_code,200)
        self.assertIn("Inventory decision laboratory",c.get("/").text)
        self.assertEqual(c.get("/static/app.js").status_code,200)
    def test_holdout_reconciliation(self):
        root=Path(__file__).resolve().parents[1]/"results"
        f=pd.read_csv(root/"forecasts.csv")
        self.assertEqual(len(f),4000)
        self.assertTrue((f.lower<=f.q50).all() and (f.q50<=f.upper).all())
        self.assertFalse(f.duplicated(["product_code","origin"]).any())
        report=json.loads((root/"decision_report.json").read_text())
        for scenario in report.values():
            for policy in scenario["policies"].values():
                self.assertEqual(policy["ordered"],policy["fulfilled"]+policy["end_inventory"])
                self.assertEqual(policy["demand"],policy["fulfilled"]+policy["unmet"])
