# Verification — v1.0

## Completed
- Real supplied workbook ingested and audited; exact cross-sheet overlap verified.
- Full real SQLite warehouse constructed with monetary and row reconciliation; canonical paid-sales aggregation produced.
- Three quantile models trained on 37,000 examples, calibrated on 4,000, evaluated on 4,000 held-out product-weeks.
- Five inventory policies evaluated under three cost ratios. Unit accounting reconciles.
- 20 unit/integration tests passed using Python 3.12. Includes synthetic warehouse lineage fixture, exact money, causal features, split separation, calibration statistic, sequential stock balances, packaged-data consistency and FastAPI endpoints.
- JavaScript parsed successfully with Node syntax check. Local API and static assets exercised via FastAPI TestClient.

## Not verified
- Chromium wrapper is installed but executable missing; a live browser visual/interaction test could not be performed.
- Full rebuild convenience wrapper was assembled after individual stages ran; it was not rerun end to end on the entire source. It uses the same stage functions.
- GitHub Actions not executed remotely; dependencies were tested in the provided Python environment, not clean-installed on Windows.
- No production deployment, PostgreSQL service, React app, authentication or load/concurrency test.
- Real operational effectiveness and academic originality not established.

The portable package excludes the original workbook, raw customer identifiers, the full raw transaction warehouse and staging artifacts. Included are aggregated historical product-level data, forecast tables, experiment reports, model weights and code. The public dataset can be redownloaded with citation.

- All five analytical SQL queries executed on the real warehouse, with database quick and foreign-key checks.
