# Research v2: chronology, stronger baselines and a capacity-constrained switch

## Research question

Can a calibration-informed choice between a pooled ML demand quantile and a simple historical quantile improve a simulated asymmetric inventory cost trade-off within a limited intervention budget? This is a portfolio research hypothesis, not a claim of originality.

## Protocol

Three expanding-history evaluations use 500 SKUs selected by paid training-period units with at least 90 active days. Candidate sets differ, yielding 546 distinct SKUs. All forecasts use only observations strictly preceding the origin. Each target is total paid observed sales over seven days. Dates are explicit and test targets are nonoverlapping.

| Fold | Last training target | First–last calibration target | First–last test target | Test rows |
|---|---|---|---|---:|
| Spring | 2011-02-27 | 2011-03-01 – 2011-04-25 | 2011-05-01 – 2011-06-25 | 4,000 |
| Summer | 2011-04-24 | 2011-05-01 – 2011-06-25 | 2011-07-01 – 2011-08-25 | 4,000 |
| Autumn | 2011-07-31 | 2011-08-01 – 2011-09-25 | 2011-10-01 – 2011-11-25 | 4,000 |

Exact dates and example counts are stored in results/research_report.json. Unused days remain available as historical features in subsequent origins, not as targets. The autumn test repeats v1's already examined window, and all windows are from the same historical dataset; no claim of a prospective external validation.

Point baselines: last week, prior four-week mean, 364-day lag (same weekday alignment), median of 12 prior nonoverlapping weeks. The ML models are pooled HistGradientBoostingRegressors at q10, q50, q80, q90 and q95, with v1 parameters, fit only on each training fold. Quantiles are sorted and clipped nonnegative; output precision is normalized at eight decimal places before gates/simulation so serialized forecasts reproduce decisions exactly. Pooled 80% intervals use the v1 nonnegative residual expansion calibrated on that fold. Temporal/cross-SKU dependence invalidates any blanket formal exchangeability claim.

## Results

Overall MAE: 86.14 naive, 73.92 four-week mean, 118.05 year-ago week, 66.65 historical median, 64.83 ML median. ML vs four-week mean: 12.30% lower. ML vs stronger historical median: 2.73% lower. Summer: historical median MAE 57.075 vs ML 57.096, a marginal loss. Mean interval width 213.83 units, observed coverage 90.25% vs nominal 80%; conservative/wide intervals require careful interpretation.

For each ratio r in {4,9,19}, compare cost-matched quantiles (r/(r+1): q80, q90, q95) from both methods, alongside last-week and four-week mean targets. Stock starts at zero each fold, immediately arrives, carries forward, and unmet units are lost. One holding unit per ending stock unit-week and r cost units per unmet unit. Switch fees are hypothetical {0,5,20}; weekly intervention caps are {10%,20%,40%}.

Proposed gate: calibration-only cutpoints divide the ratio of interval width to max(median,1) into tertiles, crossed with activity (<8 days of paid sales in preceding 28 days). For each of six groups calculate the mean difference in one-period asymmetric target loss between the ML and empirical quantile. Require a minimum support of 100 calibration rows and mean advantage greater than the fee. Rank by advantage, then uncertainty, then SKU, enforce a per-origin cap. The control gate selects top relative-uncertainty rows within the same cap, then switches to the same empirical quantile. A simulation switch is not a real human decision. One-period group estimates do not model multi-week carryover, which can cause adverse results.

At 20% maximum capacity and fee 5:

| Policy | 4:1 cost units | 9:1 cost units | 19:1 cost units |
|---|---:|---:|---:|
| Last week | 2,563,442 | 4,738,467 | 9,088,517 |
| Four-week mean | 2,300,410 | 4,597,010 | 9,190,210 |
| Empirical quantile | 2,062,056 | 3,329,046 | 5,023,256 |
| ML quantile | 1,974,930 | 3,116,458 | 4,512,170 |
| Uncertainty-only switch | 1,994,574 | 3,112,211 | 4,524,632 |
| Calibration-informed switch | 1,974,930 | 3,120,016 | 4,537,396 |

At 9:1, the adaptive rule switches 580 examples vs 2,400 for the uncertainty control; it incurs slightly higher cost than either the control or ML. At 4:1 the rule switches none and ties ML. Across 27 configurations it strictly wins against all alternatives in 4, beats ML in 6, ties ML in 9, loses to ML in 12. These configurations reuse outcomes and do not constitute independent statistical replications.

The gate's mixed performance is useful negative evidence: uncertainty and calibration loss estimates are not guaranteed to identify multi-week cost improvements. The portfolio differentiator is transparent evaluation of decisions, not an invented universal win. Future work should include real inventory/lead-time data, prospective external evaluation, gate stability across product categories, actual reviewer labor and outcome data, cost-sensitive sequential modeling and statistical uncertainty for comparisons.
