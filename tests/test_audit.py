import tempfile
import unittest
from pathlib import Path
from retailiq.ingest import ingest
from retailiq.audit import audit

class AuditTests(unittest.TestCase):
    def test_reconciliation_duplicate_and_sparse_history(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            src=root/"data.csv"
            src.write_text("Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country\n"
                "01,100,Tea,2,2011-01-01T10:00:00,1.25,42,UK\n"
                "01,100,Tea,2,2011-01-01T10:00:00,1.25,42,UK\n"
                "C02,100,Tea,-1,2011-01-02T10:00:00,1.25,,UK\n"
                "03,POST,Postage,1,2011-01-02T10:00:00,3,,UK\n"
                "04,101,Free sample,1,2011-01-03T10:00:00,0,42,UK\n"
                "05,100,Adjustment,1,2011-02-01T10:00:00,-0.5,42,UK\n")
            stage=root/"stage";ingest(src,stage)
            report=audit(stage,root/"audit.json")
            self.assertEqual(report["staged_rows_verified"],6)
            self.assertEqual(report["duplicate_like_lines"]["extra_rows_beyond_first"],1)
            self.assertEqual(report["forecast_readiness"]["products_with_positive_quantity_sale_rows"],3)
            self.assertEqual(report["forecast_readiness"]["products_sold_on_at_least_28_distinct_days"],0)
            self.assertEqual(report["quality"]["zero_price_sale_rows"],1)
            self.assertEqual(report["non_numeric_prefix_codes"][0]["product_code"],"POST")
            self.assertEqual(report["monthly"][0]["sale_plus_returns_gbp"],"6.75")
            self.assertEqual(report["amount_reconciliation"],"passed")
