# ADR 0001: auditable staging precedes the data warehouse

**Status:** accepted for Phase 1.

We will read source workbooks as a stream and produce clean and rejected CSV staging files plus a profile JSON and SHA-256 source digest. Reconciliation is checked before a run is published. We will not immediately load unprofiled data into a production-style database.

**Rationale:** portable, low dependency, memory-efficient, transparent and easy to debug. The public workbook is large enough to make streaming useful. The design preserves source row identifiers and signed event semantics, enabling an auditable PostgreSQL load later.

**Consequences:** CSV is intermediate storage rather than the future query serving layer. Phase 2 will define warehouse keys, types, migrations and duplicate policies based on the real data profile. Amounts use decimal precision rather than premature rounding.
