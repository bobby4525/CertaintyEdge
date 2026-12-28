import tempfile
import unittest
from pathlib import Path
from datetime import datetime
from openpyxl import Workbook
from retailiq.ingest import ingest
from retailiq.overlap import investigate

class OverlapTests(unittest.TestCase):
    def test_intersheet_multiset_intersection(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); src=root/"example.xlsx"
            header=["Invoice","StockCode","Description","Quantity","InvoiceDate","Price","Customer ID","Country"]
            row=["001","100","Item",1,datetime(2011,1,2),2,None,"UK"]
            alt=["002","101","Other",1,datetime(2011,1,2),3,None,"UK"]
            b=Workbook();a=b.active;a.title="Year A";a.append(header);a.append(row);a.append(row);a.append(alt)
            s=b.create_sheet("Year B");s.append(header);s.append(row);s.append(alt);b.save(src)
            staged=root/"staging";ingest(src,staged)
            report=investigate(staged,root/"overlap.json")
            self.assertEqual(report["candidate_cross_sheet_duplicate_copies"],2)
            self.assertEqual(report["unmatched_rows_by_sheet"],{"Year A":1,"Year B":0})
            self.assertEqual(report["matched_signed_amount_gbp"]["sale"],"5")
