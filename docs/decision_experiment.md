# Proposed experiment: uncertainty-aware inventory decision engine

## Research question

Does a policy that accounts for demand uncertainty and flags weak evidence outperform a policy relying only on point forecasts under transparent, simulated inventory costs and replenishment constraints?

## Three policies to compare

1. **Simple heuristic baseline:** fixed safety-stock / reorder-point rule estimated from training data.
2. **Point-forecast policy:** replenish for predicted demand over the lead-time horizon plus a fixed safety-stock rule.
3. **Uncertainty-aware candidate:** forecast a demand distribution or quantiles, choose an admissible order quantity that minimizes estimated asymmetric holding and shortage costs, and send cases with weak validation or sparse data to a human review queue.

Use equal demand scenarios, initial stock, costs, order limits and lead times for all policies. Lead time and costs are simulation parameters rather than dataset facts. Make scenarios repeatable using documented seeds.

## Proposed inputs and decisions

- Forecast demand quantiles or a calibrated interval (not a guarantee).
- Lead time, shelf capacity, per-unit holding and shortage penalties, order quantity constraints.
- Candidate order quantities including no order, point-forecast reorder and uncertainty-aware reorder.
- Output predicted cost, estimated service-rate trade-offs, review flag/reason, and a scenario table with best/worst sensitivity cases.

The interface explains which inputs drive the decision, what changes when assumptions change, and where the model has little evidence. A scenario comparison is not a causal estimate about a real retailer.

## Validation

- Split by **calendar time**, never by random transaction row.
- Fit predictors only on training data; keep calibration and final test periods isolated.
- Selection and thresholds are chosen without looking at final test performance.
- Report daily/weekly forecast error (MAE and scale-aware metric), quantile loss where relevant, empirical calibration coverage and interval width by product subgroup.
- For the simulator, treat historical positive observed sales as a proxy for demand. Because actual unmet demand is not recorded, explicitly note possible censoring.
- Cost model and scenario parameters must be visible and editable.
- Evaluate policies on held-out dates and repeated simulated scenarios; report total cost, service level, stockouts, inventory and escalation/review rate.
- A candidate that fails to improve simulated decision outcomes is a legitimate result. Report it, investigate its weaknesses, and avoid selectively choosing favorable scenarios.

## What makes this portfolio project different

The system links prediction quality to the decision it drives, quantifies uncertainty and shows when an operator should review a recommendation. It is more substantial than another forecasting notebook or simple POS dashboard. It is not yet a new scientific method; academic novelty requires a literature review, comparison against relevant existing methods and evidence of an actual contribution.
