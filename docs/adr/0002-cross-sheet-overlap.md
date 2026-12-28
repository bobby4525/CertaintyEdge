# ADR 0002: retain raw provenance and explicitly resolve overlapping exports

**Status:** proposed for Phase 2, supported by real data audit.

## Evidence

The workbook contains two sheets: Year 2009–2010 and Year 2010–2011. Their timestamp ranges overlap from 2010-12-01 08:26:00 to 2010-12-09 20:01:00. Each sheet contains 22,523 rows in the common window. A multiset comparison across all normalized source fields finds 22,523 matched copies, with zero unmatched rows in either sheet. See results/phase1_overlap.json.

Separate within-sheet duplicate-like rows also exist. A blind global drop_duplicates operation risks removing legitimate repeated line items.

## Proposed warehouse policy

- Store every staged line with source hash, sheet and source row as immutable provenance.
- For the fully matching overlapping exports, choose one copy per occurrence of each canonical normalized record. Preserve maximum multiplicity across source sheets, not just distinct rows.
- Link source rows matched to one canonical warehouse row through an audit mapping. Use deterministic preference for the first sheet/order and explicit occurrence numbers. Preserve source-level reconciliation.
- Other identical-looking rows are not automatically removed. Investigate and document their business meaning.
- Reconcile signed amounts by event type before and after overlap resolution. This data-specific deduplication policy must be implemented and tested in Phase 2.

## Candidate impact (not an actual cleaned dataset yet)

Starting staged rows: 1,067,371. Candidate overlapping duplicate copies: 22,523. Candidate row count: 1,044,848.

The duplicated export copies contain GBP 438,852.65 of positive sale amounts and GBP -61,364.20 of returns/cancellations, a net difference of GBP 377,488.45 before non-merchandise classification or adjustment treatment.
