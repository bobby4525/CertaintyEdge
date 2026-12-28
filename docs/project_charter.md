# CertaintyEdge project charter

## Objective

Build a testable, full-stack retail decision-intelligence platform that turns historical transaction data into validated analytics, forecast distributions and explainable inventory decisions. The project must demonstrate analytics, software engineering, data engineering and applied ML. The end goal is a reproducible portfolio project Bobby can explain and operate during interviews.

## Differentiator

The proposed research direction is **uncertainty-aware, explainable decision support with human-review gating**. Most basic dashboard projects stop at past sales or one demand prediction. CertaintyEdge will explicitly answer: Given uncertain demand and stated business constraints, which inventory action performs best in a scenario simulation? When is there insufficient evidence to make an automated recommendation?

This is a differentiator relative to a basic portfolio CRUD app, not a claim of academic novelty. Before making a scholarly novelty claim, review related research and existing methods.

## Scope

- Public transaction data ingestion, immutable source hashes, validation, rejection audit, data profile.
- Warehouse: normalized sales event model with SQL reconciliation and a documented KPI dictionary. PostgreSQL migration and repeatable schema migrations.
- Demand prediction: seasonal-naive and learned forecasting methods with rolling chronological evaluation.
- Decision engine: compare fixed reorder points, a point-forecast policy and uncertainty-aware policies using transparent assumptions.
- Explainability: scenario comparison, trade-off summary, calibrated uncertainty, human-review warning for weak data/model evidence.
- Application: FastAPI and React/TypeScript, API validation, data filtering, responsive dashboard, loading/error states, secure local authorization where needed.
- Infrastructure: test suite, GitHub Actions, reproducible dependency management, Docker deployment instructions and operations documentation.

## Out of scope initially

Production orders or payments, confidential employer data, actual claims about historical stockouts (stock balances and supplier lead times are not provided by the transaction dataset), cloud infrastructure spend, streaming ingestion for its own sake, adding a language model merely to claim AI.

## Phase gates

| Phase | Deliverable | Exit criteria |
|---|---|---|
| 1: Source & profiling | Ingestion CLI, fixture tests, real dataset profile and data dictionary | Every nonblank row staged or quarantined; exact source hash; verified date span; reconciliation; user reviews actual dataset |
| 2: Data warehouse | PostgreSQL schema, migrations, SQL KPIs | Repeatable seed/load, constraints, duplicate handling policy, reconciled amount totals, query tests |
| 3: Forecast | Baselines and trained model | Chronological test protocol; metrics vs naive baseline; no leakage; reproducible artifacts |
| 4: Decision engine | Inventory simulator and action policy | Same exogenous demand scenarios across policies; transparent costs/lead times; report when proposed method loses |
| 5: Application | API, UI, auth as needed | End-to-end workflow, validation, error handling, role checks |
| 6: Hardening | Docker, automated CI, app evaluation | Reproducible launch; unit/integration/UX tests; latency measurements; security limitations stated |
| 7: Portfolio | README, architecture, demo, results, interview prep | A reviewer can reproduce results and Bobby can explain modeling and engineering choices |

Suggested schedule: around six to eight weeks of regular work, not a fixed delivery promise. Advance by exit criteria, not by the calendar.

## Success metrics (to be measured)

- Pipeline: exact row reconciliation and deterministic source hash; report quarantine counts and missing fields.
- Database: money reconciliation by event type, ingestion time and relevant SQL query latency.
- Forecast: MAE and a scale-aware error measure; empirical interval coverage and width; evaluate separately across sparse and high-volume products.
- Decision: simulated total inventory cost per product-day, service level, stockout events, average inventory and review rate; explicitly state all assumptions.
- Software: observed passing tests, latency under a locally documented workload, reproducible runtime and error handling.

No target result is a completed achievement. Record actual results, including unfavorable comparisons.
