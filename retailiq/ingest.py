"""Phase 1: stream and validate real transaction data into auditable staging files."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import tempfile
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterator

from openpyxl import load_workbook

# The UCI repository documentation and historical workbook use slightly
# different header spellings, e.g., Invoice vs InvoiceNo and Price vs UnitPrice.
ALIASES = {
    "invoice": "invoice_id", "invoiceno": "invoice_id",
    "stockcode": "product_code", "description": "description",
    "quantity": "quantity", "invoicedate": "invoice_date",
    "price": "unit_price_gbp", "unitprice": "unit_price_gbp",
    "customerid": "customer_id", "country": "country",
}
FIELDS = tuple(dict.fromkeys(ALIASES.values()))
CLEAN_FIELDS = ("source_sha256", "source_sheet", "source_row", *FIELDS,
                "event_type", "line_amount_gbp")
REJECT_FIELDS = ("source_sha256", "source_sheet", "source_row", "reasons", "raw_json")
ZERO = Decimal(0)

def canonical_header(value):
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())

def map_headers(headers: list) -> dict[str, int]:
    mapping = {}
    for i, header in enumerate(headers):
        mapped = ALIASES.get(canonical_header(header))
        if mapped:
            if mapped in mapping:
                raise ValueError(f"Duplicated canonical header: {mapped}")
            mapping[mapped] = i
    missing = set(FIELDS) - mapping.keys()
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
    return mapping

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024*1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def workbook_rows(path: Path) -> Iterator[tuple[str,int,dict]]:
    """Stream all nonempty data rows; preserve original sheet and line positions."""
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in book.worksheets:
            rows = sheet.iter_rows(values_only=True)
            try:
                headers = next(rows)
            except StopIteration:
                continue
            if not any(v is not None for v in headers):
                raise ValueError(f"{sheet.title}: worksheet header is blank")
            try:
                mapping = map_headers(list(headers))
            except ValueError as exc:
                raise ValueError(f"{sheet.title}: {exc}") from exc
            for number, cells in enumerate(rows, start=2):
                if all(x is None or x == "" for x in cells):
                    continue
                yield sheet.title, number, {f: cells[i] if i < len(cells) else None for f,i in mapping.items()}
    finally:
        book.close()

def csv_rows(path: Path) -> Iterator[tuple[str,int,dict]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f)
        mapping = map_headers(next(rows, []))
        for number, cells in enumerate(rows, start=2):
            if not any(cells):
                continue
            yield path.name, number, {f: cells[i] if i < len(cells) else None for f,i in mapping.items()}

def id_text(x) -> str:
    # Excel may store identifier cells as numerics; integer-like numeric
    # identifiers become text without ".0". Text identifiers keep leading zeros.
    if x is None: return ""
    if isinstance(x, float) and x.is_integer(): return str(int(x))
    return str(x).strip()

def decimal_value(x) -> Decimal:
    if x is None or isinstance(x,bool): raise ValueError("missing/non-numeric")
    try: d = Decimal(str(x).strip())
    except InvalidOperation as exc: raise ValueError("not numeric") from exc
    if not d.is_finite(): raise ValueError("non-finite")
    return d

def timestamp(x) -> datetime:
    if isinstance(x,datetime): parsed=x
    elif isinstance(x,str):
        text=x.strip()
        try: parsed=datetime.fromisoformat(text)
        except ValueError as exc: raise ValueError("CSV timestamps must use unambiguous ISO format") from exc
    else: raise ValueError("invalid datetime")
    if parsed.tzinfo is not None: raise ValueError("timezone-aware input not supported")
    return parsed

def normalize(raw: dict):
    errors=[]
    invoice=id_text(raw.get("invoice_id")); code=id_text(raw.get("product_code"))
    if not invoice: errors.append("missing_invoice_id")
    if not code: errors.append("missing_product_code")
    try:
        qty=decimal_value(raw.get("quantity"))
        if qty != qty.to_integral_value(): raise ValueError("fractional quantity")
        qty=int(qty)
        if qty == 0: errors.append("zero_quantity")
    except ValueError: qty=0;errors.append("invalid_quantity")
    try:
        price=decimal_value(raw.get("unit_price_gbp"))
    except ValueError: price=ZERO;errors.append("invalid_price")
    try: ts=timestamp(raw.get("invoice_date"))
    except ValueError: ts=None;errors.append("invalid_invoice_date")
    if errors: return None, errors
    # Preserve unusual/negative-price and cancellation rows as explicit
    # adjustments for data audit, rather than silently treating them as sales.
    cancelled=invoice.upper().startswith("C")
    if price<0 or (cancelled and qty>0): event="adjustment"
    elif qty<0 or cancelled: event="return_or_cancellation"
    else: event="sale"
    line=price*qty
    return {"invoice_id":invoice,"product_code":code,
            "description":id_text(raw.get("description")),"quantity":qty,
            "invoice_date":ts.isoformat(sep=" ",timespec="seconds"),
            "unit_price_gbp":format(price,"f"),"customer_id":id_text(raw.get("customer_id")),
            "country":id_text(raw.get("country")),"event_type":event,
            "line_amount_gbp":format(line,"f")}, []

def ingest(source: Path, output: Path, *, replace: bool=False) -> dict:
    source=source.resolve(); output=output.resolve()
    if not source.is_file(): raise FileNotFoundError(source)
    if source.suffix.lower() not in {".xlsx",".csv"}: raise ValueError("Input must be .xlsx or .csv")
    # Never overwrite raw source or unexpectedly replace a prior result.
    if output == source.parent or output in source.parents:
        raise ValueError("Output directory must not contain the raw source")
    if output.exists() and not output.is_dir(): raise ValueError("Output must be a directory")
    if output.exists() and not replace: raise FileExistsError(f"{output} exists; use a fresh output path")
    output.parent.mkdir(parents=True,exist_ok=True)
    digest=sha256_file(source)
    counters=Counter(); errors=Counter(); sheets=Counter(); events=Counter()
    invoice_ids=set(); products=set(); customers=set(); countries=set()
    amounts={event:ZERO for event in ("sale","return_or_cancellation","adjustment")}
    first=last=None
    # Write into a temporary sibling directory and publish only a complete
    # run. A failure leaves existing outputs untouched.
    temp=Path(tempfile.mkdtemp(prefix=".ingest-",dir=output.parent))
    backup=None
    try:
        with (temp/"transactions.csv").open("w",encoding="utf-8",newline="") as clean, (temp/"rejected_rows.csv").open("w",encoding="utf-8",newline="") as rejected:
            writer=csv.DictWriter(clean,fieldnames=CLEAN_FIELDS);writer.writeheader()
            bad=csv.DictWriter(rejected,fieldnames=REJECT_FIELDS);bad.writeheader()
            reader=workbook_rows(source) if source.suffix.lower()==".xlsx" else csv_rows(source)
            for sheet,row,raw in reader:
                counters["input_rows"]+=1;sheets[sheet]+=1
                meta={"source_sha256":digest,"source_sheet":sheet,"source_row":row}
                validated,issues=normalize(raw)
                if issues:
                    counters["rejected_rows"]+=1;errors.update(issues)
                    bad.writerow({**meta,"reasons":";".join(issues),"raw_json":json.dumps(raw,default=str,ensure_ascii=False)})
                    continue
                counters["accepted_rows"]+=1
                writer.writerow({**meta,**validated})
                events[validated["event_type"]]+=1
                amounts[validated["event_type"]]+=Decimal(validated["line_amount_gbp"])
                invoice_ids.add(validated["invoice_id"]);products.add(validated["product_code"])
                if validated["customer_id"]: customers.add(validated["customer_id"])
                else: counters["missing_customer_id"]+=1
                if validated["country"]: countries.add(validated["country"])
                else: counters["missing_country"]+=1
                if not validated["description"]: counters["missing_description"]+=1
                t=validated["invoice_date"]
                first=t if first is None or t<first else first
                last=t if last is None or t>last else last
        if counters["input_rows"] == 0:
            raise ValueError("Source contains no transaction rows")
        # Every nonblank input row has exactly one staged or quarantined record.
        assert counters["input_rows"] == counters["accepted_rows"] + counters["rejected_rows"]
        report={
            "source": {"filename":source.name,"sha256":digest,"size_bytes":source.stat().st_size},
            "counts":{k:counters[k] for k in ("input_rows","accepted_rows","rejected_rows","missing_customer_id","missing_country","missing_description")},
            "rejected_reasons":dict(sorted(errors.items())),
            "source_sheets":dict(sorted(sheets.items())),
            "event_counts":{k:events[k] for k in amounts},
            "signed_amounts_gbp":{**{k:format(v,"f") for k,v in amounts.items()},
                                 "sale_plus_returns":format(amounts["sale"]+amounts["return_or_cancellation"],"f")},
            "date_range":{"first":first,"last":last},
            "unique":{"invoices":len(invoice_ids),"products":len(products),"known_customers":len(customers),"countries":len(countries)},
            "assumptions":["Amounts are in GBP; no currency conversion.",
                           "Identical-looking source lines are retained; they may be legitimate.",
                           "Negative prices and inconsistent positive-quantity cancellation codes are adjustment rows.",
                           "Missing customer IDs are retained for transaction analysis.",
                           "Money and sales definitions require business validation before warehouse KPI publication."],
        }
        (temp/"profile.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
        if output.exists():
            if not replace: raise FileExistsError(output)
            backup=Path(tempfile.mkdtemp(prefix=".backup-",dir=output.parent))
            backup.rmdir()
            output.rename(backup)
        try: temp.rename(output)
        except Exception:
            if backup is not None and not output.exists(): backup.rename(output)
            raise
        if backup is not None: shutil.rmtree(backup)
        return report
    finally:
        if temp.exists(): shutil.rmtree(temp)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--replace",action="store_true",help="Explicitly replace an existing complete staging run")
    args=parser.parse_args()
    report=ingest(args.input,args.output,replace=args.replace)
    print(json.dumps(report,indent=2,ensure_ascii=False))

if __name__=="__main__": main()
