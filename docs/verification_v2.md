# Verification record — v2.0

Completed in the development workspace:
- Real source warehouse reconciliation retained. The optional PostgreSQL source fingerprint was executed on the actual SQLite database. 1,067,371 raw, 1,044,848 canonical, 22,523 copies; exact money and totals in results/postgres_source_reconciliation.json.
- Three actual chronological model backtests completed on 12,000 product-weeks. All 27 cost/capacity/fee scenarios evaluated with six policies. Positive and negative results retained.
- 29 Python tests passed, including API endpoints, causal input features, chronological windows, exact serialized decision recomputation, no test outcomes in gate selection, per-week caps, source fingerprint and inventory conservation across all scenarios.
- Four Node helper tests passed; JS and React source syntax checked with Node. Both v1 and v2 no-build html and JS assets served from FastAPI.
- Existing v1 data, metrics and model artifacts preserved.

Subsequent public repository verification:
- [GitHub Actions release run](https://github.com/bobby4525/CertaintyEdge/actions/runs/52244320380) completed successfully: Python dependencies and tests, Node helper tests, React dependency installation and production build.

Public demo verification:
- [GitHub Pages](https://bobby4525.github.io/CertaintyEdge/) loaded in a browser: four KPI cards, six policy rows, 500 SKU choices per fold, eight forecast/decision rows. Changed shortage penalty, capacity, fee, evaluation window, SKU window and SKU; confirmed results and product dates updated without visible errors.
- [Pages build and deployment](https://github.com/bobby4525/CertaintyEdge/actions/runs/52245928374) succeeded. The [reproducible automated deployment](https://github.com/bobby4525/CertaintyEdge/actions/runs/52246014930) and [latest project CI](https://github.com/bobby4525/CertaintyEdge/actions/runs/52246014891) also succeeded.
- Static demo presents original precomputed historical backtests; the local Python API remains available for the full application.

Not verified:
- React dependency installation and production build were verified by CI; browser-level visual and interaction checks remain outstanding.
- PostgreSQL server and psycopg unavailable. Source-side fingerprint verified; no actual PostgreSQL target migration.
- Docker not available; Dockerfile/Compose provided, not built or run.
- Raw-to-v2 convenience rebuild wrapper not rerun end-to-end after assembly.
- No public FastAPI server deployment.  No actual business costs or forecast-driven operations. No claim of established research novelty.
