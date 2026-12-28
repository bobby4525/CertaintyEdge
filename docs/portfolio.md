# Portfolio and interview guide (v2)

**CertaintyEdge | Uncertainty-Aware Retail Decision Intelligence**

Resume bullets (use after personally reviewing and running the project):
- Built an auditable Python/SQL pipeline processing 1.07M UCI retail transactions, reconciling 22.5K overlapping exports while retaining raw-row lineage and exact monetary totals.
- Evaluated pooled quantitative demand forecasts on 12K product-weeks across three chronological backtests, reducing MAE 12.3% vs four-week mean and 2.7% vs historical median.
- Implemented a FastAPI research dashboard comparing six replenishment policies across 27 hypothetical cost/capacity scenarios, with an explainable calibration-informed fallback and 33 passing automated tests (29 Python, 4 JavaScript).

Explain the stack accurately: SQLite, Python, pandas, scikit-learn, FastAPI, HTML/CSS/JS were exercised locally. React dependency installation and production build passed on GitHub Actions; runtime browser interaction has not been verified. PostgreSQL migration and Docker remain supplied but unverified. Do not describe these as deployed or runtime-tested integrations.

Interview rehearsal:
1. Why deduplicate exact matched multiset copies and not every identical line?
2. Why choose each cohort using its training period only?
3. Explain point MAE versus quantile pinball loss and empirical interval coverage.
4. Explain why the critical quantile is r/(r+1) for asymmetric one-period loss, and why multi-week carryover complicates that target.
5. Describe the gate's six groups, estimated cost advantage, capacity cap, and the reason to charge a switch fee.
6. Explain the negative result: adaptive strictly wins 4 of 27 settings, ties or loses in others. Why is one-period calibration advantage not sufficient for sequential cost improvement?
7. Show how API and JS use full-cohort ranking for product drill-down, not a misleading single-SKU decision.
8. Describe what real business data (actual availability, lead times, costs, sales censoring, review outcome) would be needed.

This work used AI coding assistance. Personally run, read and modify the code and understand the experimental method before using it to demonstrate your own capabilities. Never claim real retailer savings, a published paper, academic novelty, or a deployed system that has not been verified.
