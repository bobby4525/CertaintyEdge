"""Build a traceable local analytical warehouse and portable aggregate data.

Money is represented as exact 1/10000 GBP integers. All source rows are kept;
overlap copies reference their retained counterpart instead of being deleted.
"""
from __future__ import annotations
import argparse,csv,json,sqlite3,re,tempfile,os
from collections import defaultdict,deque,Counter
from decimal import Decimal
from pathlib import Path
from .audit import iter_rows
from .overlap import fingerprint

SCALE=10000
SPECIAL={"POST":"shipping","DOT":"shipping","C2":"shipping","M":"manual",
         "D":"discount","S":"sample","BANK CHARGES":"fee","AMAZONFEE":"fee",
         "CRUK":"fee","ADJUST":"adjustment","ADJUST2":"adjustment","B":"adjustment"}
SCHEMA="""
PRAGMA foreign_keys=ON;
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE products(code TEXT PRIMARY KEY, class TEXT NOT NULL, description TEXT NOT NULL);
CREATE TABLE raw_events(
 id INTEGER PRIMARY KEY, source_sheet TEXT NOT NULL, source_row INTEGER NOT NULL,
 invoice_id TEXT NOT NULL, product_code TEXT NOT NULL REFERENCES products(code),
 description TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity<>0),
 occurred TEXT NOT NULL, price_units INTEGER NOT NULL, customer_id TEXT,
 country TEXT NOT NULL, event_type TEXT NOT NULL CHECK(event_type IN ('sale','return_or_cancellation','adjustment')),
 amount_units INTEGER NOT NULL, copy_of INTEGER REFERENCES raw_events(id),
 UNIQUE(source_sheet,source_row), CHECK(amount_units=price_units*quantity),
 CHECK(copy_of IS NULL OR copy_of<id)
);
CREATE INDEX ix_events_product_date ON raw_events(product_code,occurred);
CREATE INDEX ix_events_copy ON raw_events(copy_of);
CREATE VIEW canonical_events AS SELECT * FROM raw_events WHERE copy_of IS NULL;
CREATE VIEW paid_merchandise_sales AS
 SELECT e.* FROM canonical_events e JOIN products p ON p.code=e.product_code
 WHERE p.class='merchandise_candidate' AND e.event_type='sale' AND e.quantity>0 AND e.price_units>0;
CREATE TABLE daily_demand(product_code TEXT NOT NULL REFERENCES products(code), day TEXT NOT NULL, units INTEGER NOT NULL CHECK(units>=0),
 revenue_units INTEGER NOT NULL, PRIMARY KEY(product_code,day));
"""
def classify(code):
    u=code.upper()
    if u in SPECIAL:return SPECIAL[u]
    if u.startswith("GIFT_"):return "voucher"
    if re.match(r"^\d",code):return "merchandise_candidate"
    return "review"

def scale_money(text):
    d=Decimal(text)*SCALE
    if d!=d.to_integral_value():raise ValueError("Source precision exceeds four decimal places: "+text)
    return int(d)

def gbp(units):return format(Decimal(units)/SCALE,"f")

def build(stage:Path, overlap_path:Path, output:Path):
    profile=json.loads((stage/"profile.json").read_text())
    overlap=json.loads(overlap_path.read_text())
    expected=overlap["candidate_cross_sheet_duplicate_copies"]
    first,second=list(overlap["coverage"])
    start,end=overlap["overlap_start"],overlap["overlap_end"]
    if any(overlap["unmatched_rows_by_sheet"].values()):
        raise ValueError("Overlap between worksheets is not fully matched; review policy before warehouse build")
    source_hash=profile["source"]["sha256"]
    if output.exists():raise FileExistsError(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(prefix=".warehouse-",dir=output.parent))
    db=tmp/"retailiq.sqlite3"
    con=sqlite3.connect(db)
    try:
        con.executescript(SCHEMA)
        con.execute("PRAGMA journal_mode=DELETE")
        con.execute("PRAGMA synchronous=NORMAL")
        con.execute("INSERT INTO metadata VALUES ('source_sha256',?)",(source_hash,))
        con.execute("INSERT INTO metadata VALUES ('money_unit','0.0001 GBP')")
        con.execute("INSERT INTO metadata VALUES ('dedup_policy','exact cross-sheet multiset intersection')")
        products=set(); rows=[]; ids=defaultdict(deque); matched=0; totals=Counter(); removed=Counter()
        seen=0
        def flush():
            if rows:
                con.executemany("INSERT INTO raw_events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",rows);rows.clear()
        for r in iter_rows(stage/"transactions.csv"):
            if r["source_sha256"]!=source_hash:raise ValueError("Source hash mismatch")
            seen+=1; sheet=r["source_sheet"];code=r["product_code"]; ts=r["invoice_date"];event=r["event_type"]
            if code not in products:
                con.execute("INSERT INTO products VALUES (?,?,?)",(code,classify(code),r["description"]))
                products.add(code)
            price=scale_money(r["unit_price_gbp"]);amount=scale_money(r["line_amount_gbp"]);qty=int(r["quantity"])
            if price*qty!=amount:raise ValueError("Amount mismatch")
            totals[event]+=amount
            copy_of=None
            if start and start<=ts<=end:
                key=fingerprint(r)
                if sheet==first:ids[key].append(seen)
                elif sheet==second:
                    if not ids.get(key):raise ValueError("Unmatched second-sheet overlap row")
                    copy_of=ids[key].popleft();matched+=1;removed[event]+=amount
            rows.append((seen,sheet,int(r["source_row"]),r["invoice_id"],code,r["description"],qty,ts,price,
                         r["customer_id"] or None,r["country"],event,amount,copy_of))
            if len(rows)>=10000:flush()
        flush()
        assert seen==profile["counts"]["accepted_rows"]
        if matched!=expected or any(ids.values()):raise ValueError("Cross-sheet matched count does not reconcile")
        for event,value in profile["signed_amounts_gbp"].items():
            if event=="sale_plus_returns":continue
            assert totals[event]==scale_money(value),(event,totals[event],value)
        con.execute("""INSERT INTO daily_demand SELECT product_code,substr(occurred,1,10),sum(quantity),sum(amount_units)
                      FROM paid_merchandise_sales GROUP BY product_code,substr(occurred,1,10)""")
        con.commit()
        raw_count=con.execute("SELECT count(*) FROM raw_events").fetchone()[0]
        canonical_count=con.execute("SELECT count(*) FROM canonical_events").fetchone()[0]
        assert canonical_count==seen-matched
        canonical={r[0]:{"rows":r[1],"signed_amount_gbp":gbp(r[2])} for r in con.execute("SELECT event_type,count(*),sum(amount_units) FROM canonical_events GROUP BY event_type")}
        for event in canonical:assert scale_money(canonical[event]["signed_amount_gbp"])==totals[event]-removed[event]
        counts=[{"class":r[0],"products":r[1]} for r in con.execute("SELECT class,count(*) FROM products GROUP BY class")]
        paid=con.execute("SELECT count(*),COALESCE(sum(quantity),0),COALESCE(sum(amount_units),0),count(DISTINCT product_code) FROM paid_merchandise_sales").fetchone()
        paid_month=[{"month":r[0],"rows":r[1],"units":r[2],"amount_gbp":gbp(r[3])} for r in con.execute("""SELECT substr(occurred,1,7),count(*),sum(quantity),sum(amount_units)
                   FROM paid_merchandise_sales GROUP BY 1 ORDER BY 1""")]
        with (tmp/"daily_demand.csv").open("w",encoding="utf-8",newline="") as f:
            w=csv.writer(f);w.writerow(("product_code","date","units","amount_gbp"))
            w.writerows((code,day,units,gbp(rev)) for code,day,units,rev in con.execute("SELECT * FROM daily_demand ORDER BY product_code,day"))
        with (tmp/"products.csv").open("w",encoding="utf-8",newline="") as f:
            w=csv.writer(f);w.writerow(("product_code","class","description"));w.writerows(con.execute("SELECT code,class,description FROM products ORDER BY code"))
        report={"source_sha256":source_hash,"raw_rows":raw_count,"canonical_rows":canonical_count,"matched_copies":matched,
                "canonical_events":canonical,"removed_signed_amount_gbp":{k:gbp(v) for k,v in removed.items()},
                "product_classes":counts,"paid_merchandise":{"rows":paid[0],"units":paid[1],"amount_gbp":gbp(paid[2]),"products":paid[3]},
                "monthly_paid_merchandise":paid_month,
                "policy":"Only explicit paid, positive-quantity, numeric-prefix merchandise candidates enter the forecasting table. Other codes require review; all canonical records remain in the warehouse.",
                "engine":"SQLite local warehouse with exact integer money and provenance; PostgreSQL migration is a separate compatibility target.",
                "reconciliation":"passed"}
        (tmp/"warehouse_report.json").write_text(json.dumps(report,indent=2)+"\n")
        con.close();tmp.rename(output)
        return report
    finally:
        try:con.close()
        except Exception:pass
        if tmp.exists():
            import shutil;shutil.rmtree(tmp)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--staging",type=Path,required=True);p.add_argument("--overlap",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();result=build(a.staging,a.overlap,a.output);print(json.dumps({k:v for k,v in result.items() if k!="monthly_paid_merchandise"},indent=2))
if __name__=="__main__":main()
