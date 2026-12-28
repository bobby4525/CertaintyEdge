"""Phase 1: profile staged business events and duplicate-looking rows, without deleting data."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import tempfile
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

ZERO = Decimal(0)
# Retain special stock codes and describe only their representation. Business
# rules for actual merchandise/fees are not inferred from the code's spelling.
NUMERIC_PREFIX = re.compile(r"^\d")
IDENTIFIER_COLUMNS = (
    "invoice_id", "product_code", "description", "quantity", "invoice_date",
    "unit_price_gbp", "customer_id", "country",
)

def audit(staging: Path, output: Path) -> dict:
    input_path = staging / "transactions.csv"
    profile_path=staging/"profile.json"
    profile=json.loads(profile_path.read_text(encoding="utf-8"))
    expected_hash=profile["source"]["sha256"]
    expected_rows=profile["counts"]["accepted_rows"]
    monthly = defaultdict(lambda: {"sale_rows": 0, "sales_gbp": ZERO,
                                   "return_rows": 0, "returns_gbp": ZERO,
                                   "adjustment_rows": 0, "adjustments_gbp": ZERO,
                                   "sales_units":0,"returned_units":0,
                                   "positive_sale_invoices":set()})
    code_rows = Counter()
    code_sales = defaultdict(lambda: ZERO)
    missing_customer_sales = ZERO
    zero_price_sale_rows = 0
    zero_price_sale_units = 0
    zero_price_return_rows = 0
    seen = 0
    invoice_sheets = defaultdict(set)
    product_dates = defaultdict(set)
    accepted_event_counts=Counter()
    code_descriptions=defaultdict(Counter)
    full_months = []
    with tempfile.TemporaryDirectory(prefix="retailiq-audit-") as tmp:
        with sqlite3.connect(Path(tmp)/"audit.sqlite3") as con:
            con.execute("""CREATE TABLE rows (
            invoice_id TEXT, product_code TEXT, description TEXT, quantity INTEGER,
            invoice_date TEXT, unit_price_gbp TEXT, customer_id TEXT, country TEXT,
            source_sheet TEXT)""")
            batch = []
            for idx,r in enumerate(iter_rows(input_path), start=1):
                if r["source_sha256"]!=expected_hash:
                    raise ValueError(f"Invalid source provenance in staged line {idx}")
                event=r["event_type"]
                amount=Decimal(r["line_amount_gbp"]); qty=int(r["quantity"])
                price=Decimal(r["unit_price_gbp"]); code=r["product_code"]
                if amount != price*qty: raise ValueError(f"Line amount mismatch at staged row {idx}")
                accepted_event_counts[event]+=1
                if event not in ("sale","return_or_cancellation","adjustment"): raise ValueError(f"Invalid event: {event}")
                month=r["invoice_date"][:7]
                m=monthly[month]
                if event=="sale":
                    m["sale_rows"]+=1;m["sales_gbp"]+=amount;m["sales_units"]+=qty
                    m["positive_sale_invoices"].add(r["invoice_id"])
                    product_dates[code].add(r["invoice_date"][:10])
                    if not r["customer_id"]: missing_customer_sales+=amount
                    if price==0: zero_price_sale_rows+=1;zero_price_sale_units+=qty
                    if not NUMERIC_PREFIX.match(code): code_sales[code]+=amount
                elif event=="return_or_cancellation":
                    m["return_rows"]+=1;m["returns_gbp"]+=amount;m["returned_units"]+=abs(qty)
                    if price==0: zero_price_return_rows+=1
                else:
                    m["adjustment_rows"]+=1;m["adjustments_gbp"]+=amount
                if not NUMERIC_PREFIX.match(code):
                    code_rows[code]+=1;code_descriptions[code][r["description"]]+=1
                invoice_sheets[r["invoice_id"]].add(r["source_sheet"])
                # Equality uses the normalized source fields, not the sheet or
                # row number. This flags exact-looking normalized lines.
                canonical_price=format(price.normalize(),"f")
                batch.append((r["invoice_id"],code,r["description"],qty,r["invoice_date"],canonical_price,
                              r["customer_id"],r["country"],r["source_sheet"]))
                seen+=1
                if len(batch)>=10000:
                    con.executemany("INSERT INTO rows VALUES (?,?,?,?,?,?,?,?,?)",batch);batch.clear()
            if batch: con.executemany("INSERT INTO rows VALUES (?,?,?,?,?,?,?,?,?)",batch)
            con.commit()
            if seen!=expected_rows: raise ValueError(f"Row mismatch: staged {seen}, expected {expected_rows}")
            for k,v in profile["event_counts"].items():
                if accepted_event_counts[k]!=v: raise ValueError(f"Event count mismatch: {k}")
            dup=con.execute("""SELECT count(*),coalesce(sum(n-1),0),coalesce(sum(CASE WHEN sh>1 THEN n-1 ELSE 0 END),0),coalesce(sum(CASE WHEN sh>1 THEN 1 ELSE 0 END),0)
                FROM (SELECT count(*) AS n,count(DISTINCT source_sheet) AS sh FROM rows GROUP BY invoice_id,product_code,description,quantity,invoice_date,unit_price_gbp,customer_id,country HAVING count(*)>1)""").fetchone()
    def money_fields(m):
        return {k:format(v,"f") if isinstance(v,Decimal) else len(v) if isinstance(v,set) else v for k,v in m.items()}
    monthly_output=[{"month":month,**money_fields(m),
                     "sale_plus_returns_gbp":format(m["sales_gbp"]+m["returns_gbp"],"f")} for month,m in sorted(monthly.items())]
    sale_total=sum((m["sales_gbp"] for m in monthly.values()),ZERO)
    returns_total=sum((m["returns_gbp"] for m in monthly.values()),ZERO)
    adjustment_total=sum((m["adjustments_gbp"] for m in monthly.values()),ZERO)
    for name,actual in [("sale",sale_total),("return_or_cancellation",returns_total),("adjustment",adjustment_total)]:
        if actual != Decimal(profile["signed_amounts_gbp"][name]):
            raise ValueError(f"Amount reconciliation failed: {name}")
    days=[len(dates) for dates in product_dates.values()]
    result={
        "profile_source_sha256":expected_hash,
        "staged_rows_verified":seen,
        "monthly":monthly_output,
        "duplicate_like_lines":{"groups":dup[0],"extra_rows_beyond_first":dup[1],
                                "groups_spanning_sheets":dup[3],"extra_rows_in_cross_sheet_groups":dup[2],
                                "note":"Do not automatically drop: identical-looking line entries can be legitimate. Investigate overlap."},
        "invoices_seen_in_multiple_sheets":sum(1 for s in invoice_sheets.values() if len(s)>1),
        "quality":{"zero_price_sale_rows":zero_price_sale_rows,"zero_price_sale_units":zero_price_sale_units,
                   "zero_price_return_rows":zero_price_return_rows,
                   "positive_sales_amount_missing_customer_id_gbp":format(missing_customer_sales,"f"),
                   "all_positive_sales_amount_gbp":format(sale_total,"f")},
        "non_numeric_prefix_codes":[{"product_code":code,"rows":count,"sale_amount_gbp":format(code_sales[code],"f"),
                                     "common_descriptions":[d for d,_ in code_descriptions[code].most_common(3)]}
                                    for code,count in code_rows.most_common()],
        "forecast_readiness":{"products_with_positive_quantity_sale_rows":len(days),
                              "products_sold_on_at_least_28_distinct_days":sum(n>=28 for n in days),
                              "products_sold_on_at_least_90_distinct_days":sum(n>=90 for n in days),
                              "products_sold_on_at_least_365_distinct_days":sum(n>=365 for n in days),
                              "note":"Active-day counts alone do not establish sufficient model history or demand observability."},
        "amount_reconciliation":"passed",
    }
    output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists():raise FileExistsError(output)
    with output.open("w",encoding="utf-8") as f:json.dump(result,f,indent=2,ensure_ascii=False);f.write("\n")
    return result

def iter_rows(path):
    with path.open(encoding="utf-8",newline="") as file:
        yield from csv.DictReader(file)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--staging",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args();r=audit(a.staging,a.output)
    print(json.dumps({k:r[k] for k in r if k not in ("monthly","non_numeric_prefix_codes")},indent=2))
if __name__=="__main__":main()
