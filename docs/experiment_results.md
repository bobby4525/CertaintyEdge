# Final v1.0 experiment results

## Question
Can uncertainty-aware inventory decisions improve a historical cost/service trade-off over naive demand targets, and when does a transparent review fallback help? The review rule is an exploratory design, not a published research novelty. It was fixed before the reported evaluation. The test is a retrospective simulation, not a randomized field experiment.

## Data and features
The UCI source spans Dec 2009–Dec 2011. The model selects 500 SKUs by training-period paid sales units, restricted to at least 90 active days. Positive paid merchandise candidates are aggregated over days; no recorded sale is represented by zero observed units, not necessarily zero actual demand. Returns and fees remain in the canonical warehouse but do not count as positive paid demand. All features end immediately before the origin: rolling totals, weekly lags, variability, maximum, active days, recency, calendar seasonality. Future target = actual observed units for the next seven days. Global pooled regressors at q10, q50, q90 use training examples only. Noncrossing sorting and zero clipping are applied. Calibration uses the finite-sample split residual quantile of nonnegative misses outside the raw interval. It can only expand the interval and gave a zero margin in this experiment. Temporal and cross-SKU dependence mean formal exchangeability guarantees do not apply.

## Strict date windows
Training: 2010-03-01 to 2011-07-31 (74 full weeks, 37,000 examples).
Calibration: 2011-08-01 to 2011-09-25 (8 weeks, 4,000 examples).
Test: 2011-10-01 to 2011-11-25 (8 weeks, 4,000 examples).
Unused dates between periods and the incomplete December month are not targets. Historical observations before each origin are available, including prior test weeks, consistent with rolling-origin deployment. No test outcomes enter model fitting or interval calibration. This is a single split, not evidence of universal generalization.

## Forecast
MAE: weekly persistence 101.88; four-week mean 87.56; ML median 78.53. WAPE: 70.24%, 60.37%, 54.14%, respectively. Relative reduction vs four-week mean: 10.32% MAE. Nominal interval 80%; held-out coverage 90.625%; width 271.84 units. Review rate 40.325%. Broad intervals and high review volume are important costs not captured by the simple cost model.

## Decisions
Inventory starts at zero per SKU and policy. Each week receives an order immediately, to an integer ceiling of a forecast-derived target if above current inventory. Observed demand is served up to available stock; excess demand is lost; end inventory carries forward. Holding cost = 1 per ending unit per week. Shortage cost = 4, 9 or 19 per lost unit. No procurement costs, real delays, labor or disposal costs. For the review gate, if historical active days <4 in the preceding 28 days or prediction interval width / max(q50, 1) >3, the four-week-average target is used in place of q90. This is only a fallback proxy for human review, whose true efficacy and cost are unknown. q90 is a fixed target in every scenario (not separately optimized to each ratio).

| Fixed policy | Cost 4:1 | Cost 9:1 | Cost 19:1 | Fill rate |
|---|---:|---:|---:|---:|
| Last week | 1,015,526 | 1,901,396 | 3,673,136 | 69.46% |
| Four-week average | 934,609 | 1,883,659 | 3,781,759 | 67.28% |
| ML median | 992,707 | 2,111,222 | 4,348,252 | 61.44% |
| ML q90 | 918,343 | 1,278,993 | 2,000,293 | 87.57% |
| Review-gated q90 | 842,978 | 1,280,063 | 2,154,233 | 84.93% |

The best evaluated fixed policy at 4:1 is review-gated q90. At 9:1 and 19:1 it is the ungated q90. At 9:1, ML q90 cost is 32.10% below the four-week baseline in this hypothetical simulation, and review-gated q90 has 2.63 percentage points lower fill rate than ungated q90, with slightly higher cost. The median forecasting model reduces predictive error but does not necessarily reduce business costs: asymmetric loss makes stocking at a median unsuitable here. This is the key business insight.

## Threats to validity and next steps
Data lack stockouts, availability, true demand, actual costs and real human responses. Product screening is rule-based, a selected high-volume cohort biases toward established products, and calendar coverage is short. A few extreme sales may drive error. Calibration does not guarantee nominal coverage with dependent data. Review rule flags 40% of examples and would require capacity planning. Compare simple empirical quantile baselines, intermittent-demand methods, repeated chronological folds, per-category coverage, nonzero lead times, review costs and a fresh dataset before claiming robust policy superiority. No claims about revenue gains or real retailer savings.
