# Source and staging definitions

Source: Daqing Chen (2012), Online Retail II [Dataset], UCI Machine Learning Repository, DOI: 10.24432/C5CG6D. CC BY 4.0. https://archive.ics.uci.edu/dataset/502/online+retail+ii

The UCI description reports 1,067,371 observations. That is a source description, not the output of this project's ingestion run. Run the profile against the actual workbook before using counts on a resume.

| Canonical field | Source header aliases | Staging interpretation |
|---|---|---|
| invoice_id | Invoice / InvoiceNo | Text identifier, cancellation codes may start with C |
| product_code | StockCode | Text identifier, not necessarily numeric |
| description | Description | Text; empty allowed and profiled |
| quantity | Quantity | Signed integral quantity; zero/invalid values quarantined |
| invoice_date | InvoiceDate | Local timestamp as provided; no invented timezone |
| unit_price_gbp | Price / UnitPrice | Finite decimal GBP price, retaining source precision |
| customer_id | Customer ID / CustomerID | Text; missing value retained for overall transaction analysis |
| country | Country | Text; missing value retained and profiled |

Derived fields:

- source_sha256, source_sheet, source_row: stable source provenance.
- event_type: sale, return_or_cancellation, adjustment. A negative price or cancellation with a positive quantity is flagged as adjustment, not normal quantity demand.
- line_amount_gbp: exact Decimal calculation of quantity × unit price.
- Rejected rows retain the raw mapped values and specific rejection reasons.

The staging policy preserves duplicate-looking rows (same invoice/product/price/qty) because identical-looking line items can represent legitimate events. Explicit duplicate audit and warehouse uniqueness rules are a Phase 2 decision. Special stock codes (postage/fees/etc.) are retained until their semantics are reviewed.

CSV inputs must have unambiguous ISO timestamps. XLSX date cells are read directly as local timestamps.

No definitive revenue, inventory service level or forecast claim may be made from this phase's synthetic fixtures. The public dataset has transaction information but not a complete historical inventory position or lead-time data.
