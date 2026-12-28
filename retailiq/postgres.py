"""Optional transactional PostgreSQL warehouse migration.

Run locally after building SQLite. Never drop/replace an existing schema.
Requires psycopg 3 and an accessible PostgreSQL server; SQLite remains the
verified source of truth. Raw row IDs are public dataset IDs, not app payloads.
"""
from pathlib import Path
import argparse, json, os, sqlite3

TABLES={
    "metadata":("key","value"),
    "products":("code","class","description"),
    "raw_events":("id","source_sheet","source_row","invoice_id","product_code","description","quantity","occurred",
                  "price_units","customer_id","country","event_type","amount_units","copy_of"),
    "daily_demand":("product_code","day","units","revenue_units"),
}
ROOT=Path(__file__).resolve().parents[1]

def fingerprint(con):
    return {
        "metadata":int(con.execute("SELECT count(*) FROM metadata").fetchone()[0]),
        "products":int(con.execute("SELECT count(*) FROM products").fetchone()[0]),
        "raw_events":int(con.execute("SELECT count(*) FROM raw_events").fetchone()[0]),
        "canonical_rows":int(con.execute("SELECT count(*) FROM canonical_events").fetchone()[0]),
        "matched_copies":int(con.execute("SELECT count(*) FROM raw_events WHERE copy_of IS NOT NULL").fetchone()[0]),
        "daily_demand":int(con.execute("SELECT count(*) FROM daily_demand").fetchone()[0]),
        "daily_units":int(con.execute("SELECT coalesce(sum(units),0) FROM daily_demand").fetchone()[0]),
        "daily_revenue_units":int(con.execute("SELECT coalesce(sum(revenue_units),0) FROM daily_demand").fetchone()[0]),
        "canonical_amount_units":int(con.execute("SELECT coalesce(sum(amount_units),0) FROM canonical_events").fetchone()[0]),
    }

def migrate(source,dsn):
    # Import lazily so local demo has no PostgreSQL dependency.
    import psycopg
    path=Path(source).resolve()
    if not path.is_file(): raise FileNotFoundError(path)
    # Use a read-only source connection, and a new schema in one target transaction.
    with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as sqlite:
        expected=fingerprint(sqlite)
        with psycopg.connect(dsn) as pg:
            with pg.cursor() as cursor:
                ddl=(ROOT/"sql/postgres_schema.sql").read_text(encoding="utf-8")
                for statement in ddl.split(";"):
                    if statement.strip():cursor.execute(statement)
                for table,columns in TABLES.items():
                    fields=", ".join(columns)
                    rows=sqlite.execute(f"SELECT {fields} FROM {table}"+(" ORDER BY id" if table=="raw_events" else ""))
                    with cursor.copy(f"COPY {table} ({fields}) FROM STDIN") as copy:
                        for row in rows:copy.write_row(row)
                # Index creation is deferred for bulk loading.
                cursor.execute("CREATE INDEX ix_events_product_date ON raw_events(product_code,occurred)")
                cursor.execute("CREATE INDEX ix_events_copy ON raw_events(copy_of)")
                actual=fingerprint(cursor)
                if actual!=expected:raise RuntimeError(f"Migration reconciliation failed: {actual} != {expected}")
            # psycopg commits on successful exit and rolls back on any error.
    return expected

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--sqlite",default="data/warehouse/retailiq.sqlite3");p.add_argument("--check-source",action="store_true")
    a=p.parse_args()
    if a.check_source:
        with sqlite3.connect(Path(a.sqlite).resolve().as_uri()+"?mode=ro",uri=True) as c:print(json.dumps(fingerprint(c),indent=2))
    else:
        dsn=os.environ.get("RETAILIQ_POSTGRES_DSN")
        if not dsn:p.error("Set RETAILIQ_POSTGRES_DSN first. Never embed passwords in source.")
        print(json.dumps(migrate(a.sqlite,dsn),indent=2))
