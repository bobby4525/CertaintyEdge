# Phase 1 — real-data audit findings

## Verified dataset

Source: user-supplied Online Retail II workbook from UCI. See data dictionary for original attribution and license. The source workbook was ingested without modification. SHA-256: bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980.

| Measure | Actual result (before overlap removal) |
|---|---:|
| Input line items | 1,067,371 |
| Accepted into staging | 1,067,371 |
| Quarantined by structural validation | 0 |
| Unique invoice IDs | 53,628 |
| Unique product codes | 5,304 |
| Known customer IDs | 5,942 |
| Countries | 43 |
| Missing customer identifiers | 243,007 |
| Missing descriptions | 4,382 |
| Sale-type rows | 1,044,415 |
| Return/cancellation rows | 22,950 |
| Adjustment rows | 6 |
| First timestamp | 2009-12-01 07:45:00 |
| Last timestamp | 2011-12-09 12:50:00 |

Amounts reconcile to the staging profile. These are transaction-line totals, not validated retailer financial statements. Source definition: sale is a positive-quantity event with nonnegative price and without an inconsistent cancellation code. Special charges and zero-price lines can still be included in that event class at this stage.

## Key issues

1. **Exact export overlap.** The date windows overlap for December 1–9, 2010. Each worksheet has 22,523 records in the common timestamp window, all matching by normalized source fields and multiplicity. The candidate removal of one export copy per matched occurrence would reduce staged rows to 1,044,848. Net sale-plus-return difference: GBP 377,488.45. See ADR 0002. Raw data remains intact.
2. **Other repeats.** 32,907 duplicate-like normalized fingerprint groups contain 34,335 extra rows beyond the first occurrence in each group; this number must not be added to the cross-sheet match count. There can be legitimate same-sheet repeated lines. Preserve those pending review.
3. **Missing identifiers.** 243,007 rows lack customer IDs (22.77% of input rows). Do not discard these from product or invoice analytics. Restrict only customer-specific analyses to known customers and report cohort coverage.
4. **Non-merchandise activity.** Product codes include postage (POST, DOT), manual lines (M), carriage (C2), discounts (D), samples (S), bank charges, adjustments and other codes. A nonnumeric code is not automatically non-merchandise; some encode physical products. Build an explicit, documented analyst-review mapping during warehouse development.
5. **Zero-price quantity events.** 2,745 sale-type rows at zero price account for 252,259 positive units. They may include samples, stock movements or other non-revenue activity. Retain them in source staging; isolate them from the initial paid-product-demand modeling cohort and evaluate sensitivity to this rule.
6. **Signed returns.** The 22,950 return/cancellation lines require their own reporting and should not be naively counted as positive demand. Observed positive sales remain a proxy for demand because lost sales and historical stock availability are unknown.
7. **Partial months.** December 2011 contains only nine days of data. Do not compare it as a full month against November. December 2010 is currently affected by the duplicated export window.

## Forecast readiness (pre-cleaning diagnostic)

| Product activity | Count |
|---|---:|
| At least one positive-quantity sale-type day | 4,984 |
| At least 28 distinct active days | 3,409 |
| At least 90 distinct active days | 2,024 |
| At least 365 distinct active days | 285 |

These counts are based on staged sale events and are not a final paid-merchandise cohort. A product with 90 active days may still have a short span or unreliable history. Final cohort selection requires deduplication, special-code classification, calendar coverage, missing-day handling and temporal tests. Sparse items justify explicit review/abstention rules instead of forcing predictions on every code.

## Recommended next milestone

Build a PostgreSQL warehouse with raw/staging and canonical event layers, issue/lineage mapping, exact decimal money, product and customer dimensions, and an explicit classification table. Implement the overlap resolution with multiset matching and lineage linkage. Reconcile results, then construct the forecast cohort and chronological splits.

The decision engine remains a hypothesis: it will compare simple and uncertainty-aware policies using a transparent inventory simulator. No forecast results or inventory improvements have been demonstrated yet.
