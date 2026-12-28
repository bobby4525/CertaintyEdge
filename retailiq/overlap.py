"""Quantify exact cross-sheet overlap without modifying any staged records."""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from .audit import iter_rows

def fingerprint(r):
    return (r["invoice_id"],r["product_code"],r["description"],int(r["quantity"]),
            r["invoice_date"],format(Decimal(r["unit_price_gbp"]).normalize(),"f"),
            r["customer_id"],r["country"],r["event_type"])

def investigate(staging: Path, output: Path):
    path=staging/"transactions.csv"
    # Restrict pairwise matching to the intersecting sheet time coverage.
    coverage={}
    for r in iter_rows(path):
        s=r["source_sheet"]; ts=r["invoice_date"]
        if s not in coverage:coverage[s]={"first":ts,"last":ts,"rows":0}
        v=coverage[s]; v["first"]=min(v["first"],ts);v["last"]=max(v["last"],ts);v["rows"]+=1
    if len(coverage)!=2:
        raise ValueError("This Phase 1 overlap analysis expects the two original UCI worksheets.")
    a,b=list(coverage); start=max(coverage[a]["first"],coverage[b]["first"])
    end=min(coverage[a]["last"],coverage[b]["last"])
    counts={a:Counter(),b:Counter()}; dates={a:Counter(),b:Counter()}
    if start<=end:
        for r in iter_rows(path):
            if start<=r["invoice_date"]<=end:
                counts[r["source_sheet"]][fingerprint(r)]+=1
                dates[r["source_sheet"]][r["invoice_date"][:10]]+=1
    matched=counts[a]&counts[b]
    amounts=defaultdict(Decimal); event_counts=Counter(); matched_by_date=Counter()
    for item,n in matched.items():
        invoice,code,description,qty,ts,price,customer,country,event=item
        event_counts[event]+=n; amounts[event]+=Decimal(price)*qty*n
        matched_by_date[ts[:10]]+=n
    matched_rows=sum(matched.values())
    totals={s:sum(counts[s].values()) for s in (a,b)}
    result={"coverage":coverage,"overlap_start":start if start<=end else None,
            "overlap_end":end if start<=end else None,
            "overlap_window_rows":totals,
            "matched_normalized_fingerprints":len(matched),
            "candidate_cross_sheet_duplicate_copies":matched_rows,
            "unmatched_rows_by_sheet":{s:totals[s]-matched_rows for s in (a,b)},
            "matched_event_counts":dict(event_counts),
            "matched_signed_amount_gbp":{k:format(v,"f") for k,v in amounts.items()},
            "per_date":[{"date":d,"sheet_a_rows":dates[a][d],"sheet_b_rows":dates[b][d],"matched_copies":matched_by_date[d]}
                        for d in sorted(set(dates[a])|set(dates[b]))],
            "candidate_policy":"For each exact normalized record in the overlapping export windows, retain maximum multiplicity across the two sheets; preserve raw source rows and link matched provenance. Do not drop same-sheet repeats blindly.",
            "qualification":"Matching lines are a deduplication candidate based on overlap evidence, not a verified accounting identity. No records are removed in Phase 1."}
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2);f.write("\n")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--staging",required=True,type=Path);p.add_argument("--output",required=True,type=Path)
    a=p.parse_args();print(json.dumps(investigate(a.staging,a.output),indent=2))

if __name__=="__main__":main()
