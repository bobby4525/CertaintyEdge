import csv
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from openpyxl import Workbook
from retailiq.ingest import ingest, normalize, map_headers, sha256_file

HEADERS=["Invoice","StockCode","Description","Quantity","InvoiceDate","Price","Customer ID","Country"]
EXAMPLES=[
    ["00001","A1","Tea cup",2,datetime(2011,1,2,10,0),2.125,12345,"United Kingdom"],
    ["C00002","A1","Tea cup",-1,datetime(2011,1,2,10,5),2.125,None,"United Kingdom"],
    ["00003","B1","Discount",1,datetime(2011,1,3,10,10),-1,12345,"United Kingdom"],
    ["00004","A1","Tea cup","not integer",datetime(2011,1,4,10,20),2.125,2,"France"],
    ["00005","Z1",None,3,datetime(2011,1,5,10,22),0,None,None],
    ["C00006","A1","Inconsistent cancellation",1,datetime(2011,1,6,10,24),2,None,"France"],
]

class IngestTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
    def tearDown(self):
        self.temp.cleanup()
    def workbook(self, data=EXAMPLES):
        p=self.root/"dataset.xlsx"
        b=Workbook()
        s=b.active;s.title="Year 1";s.append(HEADERS)
        for r in data[:3]:s.append(r)
        s=b.create_sheet("Year 2")
        s.append(["InvoiceNo","StockCode","Description","Quantity","InvoiceDate","UnitPrice","CustomerID","Country"])
        for r in data[3:]:s.append(r)
        b.save(p)
        return p
    def test_multisheet_profile(self):
        src=self.workbook(); dest=self.root/"run"
        report=ingest(src,dest)
        self.assertEqual(report["counts"]["input_rows"],6)
        self.assertEqual(report["counts"]["accepted_rows"],5)
        self.assertEqual(report["counts"]["rejected_rows"],1)
        self.assertEqual(report["counts"]["missing_customer_id"],3)
        self.assertEqual(report["counts"]["missing_country"],1)
        self.assertEqual(report["event_counts"],{"sale":2,"return_or_cancellation":1,"adjustment":2})
        self.assertEqual(report["signed_amounts_gbp"]["sale"],"4.250")
        self.assertEqual(report["signed_amounts_gbp"]["return_or_cancellation"],"-2.125")
        self.assertEqual(report["signed_amounts_gbp"]["sale_plus_returns"],"2.125")
        self.assertEqual(report["source"]["sha256"],sha256_file(src))
        self.assertEqual(report["source_sheets"],{"Year 1":3,"Year 2":3})
        with (dest/"transactions.csv").open(encoding="utf-8",newline="") as f:rows=list(csv.DictReader(f))
        self.assertEqual(rows[0]["invoice_id"],"00001")
        self.assertEqual(rows[0]["unit_price_gbp"],"2.125")
        self.assertEqual(rows[0]["source_row"],"2")
        self.assertEqual(rows[3]["country"],"")
        with (dest/"rejected_rows.csv").open(encoding="utf-8",newline="") as f:bad=list(csv.DictReader(f))
        self.assertEqual(bad[0]["reasons"],"invalid_quantity")
        self.assertEqual(bad[0]["source_sheet"],"Year 2")
        self.assertEqual(json.loads((dest/"profile.json").read_text()),report)
    def test_explicit_overwrite(self):
        src=self.workbook(); dest=self.root/"run"
        first=ingest(src,dest)
        with self.assertRaises(FileExistsError):ingest(src,dest)
        second=ingest(src,dest,replace=True)
        self.assertEqual(first,second)
    def test_schema_failure_does_not_publish(self):
        src=self.root/"bad.csv"
        src.write_text("Invoice,StockCode,Price\n001,A,2\n")
        dest=self.root/"run"
        with self.assertRaisesRegex(ValueError,"Missing required columns"):ingest(src,dest)
        self.assertFalse(dest.exists())
    def test_csv_duplicate_retained_and_iso_dates(self):
        src=self.root/"data.csv"
        with src.open("w",newline="",encoding="utf-8") as f:
            w=csv.writer(f);w.writerow(HEADERS)
            row=["001","SKU","Tea",1,"2011-01-01T12:00:00","4.25","","UK"]
            w.writerow(row);w.writerow(row)
            w.writerow(["002","SKU","Tea",1,"01/02/2011 12:00","4.25","","UK"])
        r=ingest(src,self.root/"run")
        self.assertEqual(r["counts"]["accepted_rows"],2)
        self.assertEqual(r["counts"]["rejected_rows"],1)
        self.assertEqual(r["signed_amounts_gbp"]["sale"],"8.50")
    def test_negative_nonfinite_and_fractional(self):
        base={"invoice_id":"1","product_code":"A1","invoice_date":datetime(2010,1,1),"quantity":1,"unit_price_gbp":"1.234"}
        for value in ("NaN","Infinity","a","1.5"):
            row,errors=normalize({**base,"quantity":value})
            self.assertIsNone(row);self.assertIn("invalid_quantity",errors)
        row,errors=normalize({**base,"unit_price_gbp":"-1.25"})
        self.assertEqual(row["event_type"],"adjustment")
        self.assertEqual(row["line_amount_gbp"],"-1.25")
    def test_duplicate_headers_rejected(self):
        with self.assertRaisesRegex(ValueError,"Duplicated canonical header"):
            map_headers(HEADERS+["InvoiceNo"])
    def test_failure_preserves_prior_output(self):
        src=self.workbook();dest=self.root/"run"
        original=ingest(src,dest)
        bad=self.root/"bad.csv";bad.write_text("Invoice,Price\n01,1\n")
        with self.assertRaises(ValueError):ingest(bad,dest,replace=True)
        self.assertEqual(json.loads((dest/"profile.json").read_text()),original)
    def test_source_unaffected_and_not_overwritten(self):
        src=self.workbook()
        checks=sha256_file(src)
        with self.assertRaises(ValueError):ingest(src,self.root,replace=True)
        self.assertEqual(checks,sha256_file(src))
