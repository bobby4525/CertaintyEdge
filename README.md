# CertaintyEdge v2.0 — Uncertainty-Aware AI for Intelligent Business Decisions

[![CertaintyEdge tests](https://github.com/bobby4525/CertaintyEdge/actions/workflows/tests.yml/badge.svg)](https://github.com/bobby4525/CertaintyEdge/actions/workflows/tests.yml)

**Data analytics, business intelligence and uncertainty-aware forecasting portfolio project.** Formerly developed under the working name RetailIQ. CertaintyEdge is the release brand. This is a read-only research demonstration, not a real inventory management system.

CertaintyEdge links auditable retail transactions to probabilistic seven-day forecasts and explores cost-matched replenishment decisions with an uncertainty-aware, capacity-constrained switching rule.

## Try it online — no installation

**[Open the live CertaintyEdge Research Studio](https://bobby4525.github.io/CertaintyEdge/)**. Explore all 27 cost/capacity/fee combinations, six replenishment policies, three historical test windows and 500 products per window directly in your browser. The read-only demo uses precomputed verified backtests; it does not train models or accept new data. Recruiters can use the simulator and product explorer without Python or an account.

## Power BI business intelligence layer

**[Open the native Power BI project source](bi/README.md)** — four report pages, Power Query import, nine model tables, seven relationships and explicit DAX measures. Uses the same verified historical data, embedded as aggregate snapshots (no raw transactions or customer IDs). The project was checked offline, and on 2026-12-28 screenshots from a Windows Power BI Desktop session showed all four pages rendering populated visuals after refresh. Comprehensive interactive filter/DAX verification and a standalone PBIX export remain outstanding. The live Research Studio above is unchanged.

## Choose how to explore

| Goal | Start here |
|---|---|
| Explore the findings without installing software | [Live Research Studio](https://bobby4525.github.io/CertaintyEdge/) |
| Open the native business intelligence report | [Power BI opening guide](bi/README.md) |
| Review the data science and limitations | [Research methodology](docs/research_v2.md) |
| Understand the technical verification | [Verification record](docs/verification_v2.md) |

## Quick start (verified Python path)

Python 3.12. The bundled aggregate results allow a demo without the source workbook, database service or model retraining. Internet is needed for initial dependency installation.

Windows PowerShell:

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m unittest discover -s tests -v
    .\.venv\Scripts\python.exe -m uvicorn retailiq.app:app --host 127.0.0.1 --port 8000

macOS/Linux:

    python3.12 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python -m unittest discover -s tests -v
    .venv/bin/python -m uvicorn retailiq.app:app --host 127.0.0.1 --port 8000

Open **http://127.0.0.1:8000/lab** (v2 research studio). The original v1 transaction dashboard remains at /. REST API documentation: /docs. Stop the server with Ctrl+C.

Try changing the shortage penalty, switch capacity, switch fee and evaluation window. In the product explorer, examine observed sales, forecast intervals, targets and switching decisions.

## Evidence

| Forecast | Three-window MAE (units/week) | WAPE |
|---|---:|---:|
| Last week | 86.14 | 75.86% |
| Four-week mean | 73.92 | 65.10% |
| Year-ago week (364-day lag) | 118.05 | 103.96% |
| Historical 12-week median | 66.65 | 58.70% |
| ML median | **64.83** | **57.09%** |

- 1,067,371 source rows, 22,523 verified cross-sheet duplicate copies, 1,044,848 canonical records.
- Three disjoint 2011 test windows, 500 training-selected products per fold, 546 distinct products and 12,000 product-weeks overall.
- 12.30% lower MAE vs four-week mean, 2.73% lower vs historical median. The summer fold's ML median is marginally worse than the historical median.
- Nominal 80% interval, observed 90.25% coverage; average width 213.83 units.
- Six replenishment policies, 27 scenario combinations (three shortage penalties, three switch capacities, three switch fees). The proposed calibration-informed gate strictly beats every evaluated alternative in 4 of 27 settings; relative to cost-matched ML alone it is cheaper in 6, ties in 9, and more expensive in 12. These are retrospective simulation results, not actual savings or independent experiments.
- 29 Python tests and 4 JavaScript tests passed locally.

The final autumn window repeats v1's already inspected period, so this is a broader retrospective evaluation, not a fresh independent confirmation. See docs/research_v2.md for details and negative results.

## Architecture

The internal Python namespace `retailiq` and existing environment variable/schema names are retained for compatibility with the v1 pipeline and stored model artifacts.

    UCI source -> validated staging -> exact cross-sheet multiset audit
       -> SQL warehouse: raw lineage, canonical events, paid daily aggregation
       -> chronological features -> pooled gradient-boosted quantile models
       -> calibration-informed fallback rule -> inventory scenario simulation
       -> versioned FastAPI endpoints -> no-build UI / optional React studio

The SQL warehouse is verified on SQLite with integer money units. The optional React studio's dependency installation and production build passed in [GitHub Actions](https://github.com/bobby4525/CertaintyEdge/actions/runs/52244320380), alongside the Python and JavaScript test jobs. The optional PostgreSQL migration and Docker build remain unverified. The hosted research studio was opened in a live browser and its scenario and product controls were exercised; the local API, assets and JavaScript helper behavior were also tested.

## Optional React studio (production build verified in CI)

Requires Node 22 and npm network access. While the API runs, use:

    npm --prefix frontend install
    npm --prefix frontend run dev

Open http://127.0.0.1:5173/studio/ . The Vite proxy sends /api requests to the local API. For a bundled same-origin build:

    npm --prefix frontend run build

Restart the Python server and open /studio/. The existing /lab remains available without an npm build.

## Optional PostgreSQL warehouse (migration not yet verified)

The database is separate from the read-only dashboard: it is the analytical source of truth if you run the migration yourself. The dashboard reads versioned aggregate result artifacts, not PostgreSQL directly.

After rebuilding SQLite, install requirements-postgres.txt, create a local PostgreSQL database, and set RETAILIQ_POSTGRES_DSN in your environment (never commit credentials). The migration creates a new retailiq schema in a transaction, bulk-copies tables in dependency order, and reconciles exact source/target counts and monetary totals. Existing schemas cause failure rather than a destructive overwrite.

    python -m retailiq.postgres --sqlite data/warehouse/retailiq.sqlite3 --check-source
    python -m retailiq.postgres --sqlite data/warehouse/retailiq.sqlite3

The first command was executed on the actual SQLite source. Target PostgreSQL migration requires independent verification.

## Rebuild from the source dataset

Download the original file from [UCI](https://archive.ics.uci.edu/dataset/502/online+retail+ii), extract to data/raw/online_retail_II.xlsx. Verified supplied workbook SHA-256: bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980. The workbook and raw warehouse are not distributed in this package. Allow at least 1 GB of free disk.

With the virtual environment active:

    python -m retailiq.rebuild --input data/raw/online_retail_II.xlsx --output data/rebuilds/run1

The wrapper refuses existing run folders. It reconstructs v1 and v2 results. Each actual stage was executed separately on the supplied data; the combined wrapper was not rerun from the raw workbook after assembly. Serve new results by setting RETAILIQ_RESULTS to data/rebuilds/run1/results before starting uvicorn.

## Deployment

A Dockerfile and optional Compose setup are included. See docs/deployment.md. Remote CI and the React production build passed. The [public research studio](https://bobby4525.github.io/CertaintyEdge/) is hosted for free on GitHub Pages; its static export is reproducible with `python scripts/build_public_demo.py` and deployed by the Pages workflow. Container deployment, PostgreSQL target migration and live external FastAPI hosting remain unverified. No paid hosting service has been created.

## Repository guide

- retailiq/ — data ingestion, overlapping worksheet audit, warehouse, forecasting, decision simulation, research, API and optional PostgreSQL adapter.
- retailiq/static/ — no-build dashboards, shared JS helpers and styling.
- frontend/ — React components, Vite config.
- sql/ — tested analytical queries and optional migration DDL.
- results/ — actual measured experiment aggregates, prediction tables, model artifacts and source reconciliation report.
- tests/ — Python and Node test suite.
- docs/research_v2.md — scientific method, results and limitations.
- docs/portfolio.md — resume and interview preparation.
- docs/verification_v2.md — verification record.
- docs/deployment.md — local, container and publication steps.
- docs/v1_readme.md — original v1 scope and findings.

## Attribution and limitations

Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D . CC BY 4.0. The original workbook is not redistributed. The project does not contain private employer data. Historical paid sales are a demand proxy; actual inventory, lead times, lost sales, human reviewer outcomes and real costs are absent. Hypothetical policy costs must not be interpreted as real currency or business savings. No academic novelty or production deployment is claimed.
