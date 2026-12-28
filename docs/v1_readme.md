# RetailIQ v1.0 — Retail Decision Intelligence

A reproducible end-to-end data engineering, applied machine learning, decision science and software engineering portfolio project using the UCI Online Retail II workbook. The local application is a research demonstration, not a live inventory system.

## Run the completed application

The included aggregate experiment artifacts let you run the dashboard **without downloading the dataset or retraining**. Python 3.12 is the tested version. Internet is needed for the initial dependency installation.

**Windows (PowerShell)**

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m unittest discover -s tests -v
    .\.venv\Scripts\python.exe -m uvicorn retailiq.app:app --host 127.0.0.1 --port 8000

**macOS/Linux**

    python3.12 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python -m unittest discover -s tests -v
    .venv/bin/python -m uvicorn retailiq.app:app --host 127.0.0.1 --port 8000

Open http://127.0.0.1:8000 in a browser. API documentation: http://127.0.0.1:8000/docs. Stop the server with Ctrl+C. Use the inventory policy selector to compare cost scenarios and the product explorer to see weekly forecasts and review reasons.

## Actual experiment

- 1,067,371 original transaction rows; 22,523 exactly matched cross-worksheet copies; 1,044,848 canonical rows.
- 1,014,945 paid merchandise candidate rows, 4,877 observed paid products; the training-only selection yields 500 evaluated SKUs.
- 37,000 training, 4,000 calibration and 4,000 held-out product-week examples; inputs strictly precede each seven-day forecast origin.
- Pooled gradient-boosted quantile regressors outperform the last-week and four-week average baselines on held-out MAE.
- Quantile-based inventory policy simulation compares five policies at three shortage-to-holding cost ratios. No operational cost saving is claimed.

| Held-out forecast | MAE (units/week) | WAPE |
|---|---:|---:|
| Last week | 101.88 | 70.24% |
| Four-week average | 87.56 | 60.37% |
| ML median | 78.53 | 54.14% |

The median model has 10.32% lower MAE than the four-week average. Observed coverage of the nominal 80% interval is 90.63%, with an average width of 271.84 units. The calibration margin was zero because the unadjusted intervals already covered at least the calibration target (the one-sided expansion cannot narrow intervals). High coverage is not necessarily optimal when intervals are wide.

The proposed differentiator is a review gate using historical sales sparsity and interval width to flag uncertain cases, with a transparent four-week fallback. It is **not proven academic novelty**. It wins against the other evaluated policies at a 4:1 penalty, but not at 9:1 or 19:1. All results, including negative ones, are retained in results/.

## Architecture

    UCI workbook -> validated staging -> overlap audit
      -> SQLite raw lineage + canonical views -> paid daily aggregation
      -> chronological feature pipeline -> quantile models + intervals
      -> fixed policy counterfactual simulator -> FastAPI -> web dashboard

The warehouse uses integer money units (1/10,000 GBP), rejects structural errors, preserves return and adjustment events, and deduplicates only the fully verified cross-sheet multiset intersection. Existing identical rows inside a worksheet are not independently discarded. Product metadata is heuristic. The app consumes read-only aggregate experiment artifacts. SQLite and the lightweight HTML/CSS/JS client were chosen to keep this demo runnable without services or frontend build tools.

## Reproduce from raw data

Download the original dataset from the [UCI Online Retail II page](https://archive.ics.uci.edu/dataset/502/online+retail+ii) and extract it to data/raw/online_retail_II.xlsx. The actual supplied source hash was bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980. Source, staging and the 239 MB database are omitted from the portable demo. Allow at least 1 GB of free disk for the full rebuild.

In the activated virtual environment, run:

    python -m retailiq.rebuild --input data/raw/online_retail_II.xlsx --output data/rebuilds/run1

This rebuilds raw ingestion, audit, overlap, warehouse, models, simulation and API artifacts in a new output folder. It refuses an existing run directory. Serve the new results rather than the bundled results:

    # macOS/Linux; in PowerShell use the following alternative
    RETAILIQ_RESULTS=data/rebuilds/run1/results python -m uvicorn retailiq.app:app --host 127.0.0.1 --port 8000

    # PowerShell
    $env:RETAILIQ_RESULTS="data/rebuilds/run1/results"
    python -m uvicorn retailiq.app:app --host 127.0.0.1 --port 8000

Use the virtual environment Python for these commands. The individual stages were run in the development workspace against the real workbook; the new convenience rebuild wrapper shares those stages but was not itself rerun on the entire workbook after assembly. The shipped model file is trusted local output; never load untrusted joblib files.

## Code and documentation

- retailiq/ingest.py, audit.py, overlap.py, warehouse.py: data quality, exact reconciliation and analytical warehouse.
- retailiq/forecast.py: cohort selection, causal features, chronological splits, training, calibration and evaluation.
- retailiq/decision.py: sequential stock accounting, scenario analysis, review-gated policy.
- retailiq/app.py and retailiq/static/: read-only REST API, dashboards and product explorer.
- retailiq/rebuild.py: reproducible full-run entry point.
- sql/analysis.sql: five runnable analytical SQL queries (reconciliation, sales trends, countries, ABC concentration and ID completeness).
- tests/: 20 automated tests; .github/workflows/: CI definition (not yet run on GitHub).
- results/: actual aggregate outputs, held-out forecasts, cohort, trained model artifacts.
- docs/verification.md: verification and limitations.
- docs/experiment_results.md: findings, assumptions, candid negative results.
- docs/portfolio.md: honest resume wording and interview preparation.

## Scope and attribution

Observed paid sales are only a demand proxy; the dataset does not provide true stock levels, supplier lead times, lost demand, lead-time variability or operating costs. Simulation uses assumed cost units and zero lead time. Historical data end in 2011; no current forecasting or production deployment is claimed. No distributed database, cloud deployment, authentication, live data ingestion or independent browser verification was completed. SQLite is the working implementation; a PostgreSQL/React migration is a future extension, not part of the verified stack.

Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D . CC BY 4.0. Source workbook not redistributed in this package.
