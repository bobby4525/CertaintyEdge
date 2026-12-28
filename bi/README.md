# CertaintyEdge | Power BI research report

**Status:** native Power BI Project source (PBIP, enhanced PBIR report, TMSL semantic model) generated and checked offline. On 2026-12-28, screenshots from a Windows Power BI Desktop session showed data and visuals rendering on all four report pages after refresh. This is a visual smoke check, not a comprehensive slicer or DAX regression test. No published Power BI Service report or standalone PBIX is claimed.

## Open on Windows
1. Download or clone the complete repository. Keep this folder's contents together.
2. Open `CertaintyEdge BI.pbip` in a current Power BI Desktop version supporting the enhanced report format. Enable Power BI project/PBIR support if your version requires it.
3. Choose **Home → Refresh** to populate the local model. The Power Query import partitions contain the aggregate data snapshot, so there are no data source credentials, local warehouse server or cloud connection to configure.
4. Inspect the four report tabs. Check the headline sales total against £19,699,784.97, the total product-week observations against 12,000, and the default scenario against the web studio. Save as PBIX if desired after successful refresh.
5. If Desktop rejects a definition, report the exact error; Microsoft documents the project format but schema/structural tests cannot substitute for Desktop execution. As a fallback, the embedded aggregate tables can be extracted via `python scripts/export_powerbi_csv.py` and imported using Get Data → Text/CSV.

## Report
- **Commercial overview:** positive paid merchandise sales, units, sale lines, average realized unit price; month and country slicers.
- **Product portfolio:** 15 highest-value product codes across the entire historical dataset, with all remaining items included in an explicit Other group. Named-product ranking, month/country filtering.
- **Forecast quality:** weighted product-week MAE, measured interval coverage, forecast and baseline comparison across the three disjoint test windows.
- **Inventory decisions:** six policies, 27 cost/capacity settings, three test windows; DAX restricts aggregation to one scenario (9:1/20%/5 default).

All revenue is gross positive paid merchandise sales, before returns/cancellations and excluding fees and adjustments. The last month is partial. Product group selection is descriptive over the whole history and is independent of the forecasting cohort. Forecast charts aggregate observed and median forecasts by week, while accuracy uses individual SKU-week errors. Simulated inventory costs are hypothetical units, not real GBP savings. Sales facts are monthly × country × product group; only aggregated results are embedded. The forecast and decision facts remain separate, at their own grains.

Model: seven one-to-many relationships, explicit DAX measures, distinct sales/forecast/decision facts and related dimensions. The snapshot uses native Power Query M compressed JSON with explicit type conversion. No workbook, invoice IDs or customer IDs are included.

## Reproduce / verify
The project is generated from the original SQLite warehouse and committed research results:
```sh
python scripts/build_powerbi.py --warehouse /path/to/retailiq.sqlite3
python -m unittest discover -s tests -v
```
The builder checks the warehouse fingerprint, exact paid merchandise and monthly totals, weighted forecast metrics, and all policy totals. The unit tests decode the model's embedded data, reconcile it to the original research, check dimension keys, report bindings and canvas bounds. A Windows Desktop visual smoke check has now confirmed that all four pages render. Exhaustive interactive filter and DAX regression checks remain outstanding. No change to the existing public research website: https://bobby4525.github.io/CertaintyEdge/

Source: Daqing Chen (2012), Online Retail II, UCI Machine Learning Repository, CC BY 4.0, https://doi.org/10.24432/C5CG6D. Report format reference: https://learn.microsoft.com/en-us/power-bi/developer/embedded/projects-enhanced-report-format.
