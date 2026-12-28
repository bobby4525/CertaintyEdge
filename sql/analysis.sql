-- Tested against data/warehouse/retailiq.sqlite3.
-- Exact signed amounts are stored in 1/10000 GBP. Display only at final aggregation.

-- 1. Source event reconciliation: the canonical view plus verified overlap copies
-- must equal the original signed amounts and row counts for each event type.
SELECT event_type, count(*) AS raw_rows,
       sum(CASE WHEN copy_of IS NULL THEN 1 ELSE 0 END) AS canonical_rows,
       sum(CASE WHEN copy_of IS NOT NULL THEN 1 ELSE 0 END) AS matched_copies,
       sum(amount_units) / 10000.0 AS raw_signed_gbp,
       sum(CASE WHEN copy_of IS NULL THEN amount_units ELSE 0 END) / 10000.0 AS canonical_signed_gbp,
       sum(CASE WHEN copy_of IS NOT NULL THEN amount_units ELSE 0 END) / 10000.0 AS copied_signed_gbp
FROM raw_events GROUP BY event_type;

-- 2. Monthly sales and year-over-year comparison. December 2011 is partial.
WITH monthly AS (
  SELECT substr(occurred,1,7) AS month, sum(quantity) AS units, sum(amount_units) AS value
  FROM paid_merchandise_sales GROUP BY 1
)
SELECT a.month, a.units, a.value/10000.0 AS gross_paid_gbp,
       b.value/10000.0 AS prior_year_gbp,
       CASE WHEN a.month='2011-12' THEN NULL
            WHEN b.value>0 THEN 100.0*(a.value-b.value)/b.value END AS yoy_pct
FROM monthly a LEFT JOIN monthly b ON b.month=substr(date(a.month||'-01','-1 year'),1,7)
ORDER BY a.month;

-- 3. Paid sales by country, keep missing countries visible.
SELECT coalesce(nullif(country,''),'[Unknown]') AS country, count(*) AS paid_rows,
       sum(quantity) AS units, sum(amount_units)/10000.0 AS gross_paid_gbp
FROM paid_merchandise_sales GROUP BY 1 ORDER BY gross_paid_gbp DESC;

-- 4. ABC revenue concentration for merchandise candidates.
-- Analytical classification, not a verified operational inventory classification.
WITH totals AS (
  SELECT product_code, sum(amount_units) AS value
  FROM paid_merchandise_sales GROUP BY product_code
), ranks AS (
  SELECT product_code, value,
         sum(value) OVER (ORDER BY value DESC, product_code ROWS UNBOUNDED PRECEDING) AS running,
         sum(value) OVER () AS grand_total FROM totals
)
SELECT product_code, value/10000.0 AS gross_paid_gbp,
       100.0*running/grand_total AS cumulative_pct,
       CASE WHEN 1.0*(running-value)/grand_total<0.8 THEN 'A'
            WHEN 1.0*(running-value)/grand_total<0.95 THEN 'B' ELSE 'C' END AS abc
FROM ranks ORDER BY value DESC, product_code;

-- 5. Recognized-customer coverage by country, not a customer count estimate.
SELECT coalesce(nullif(country,''),'[Unknown]') AS country, count(*) AS paid_rows,
       count(customer_id) AS known_customer_rows,
       100.0*count(customer_id)/count(*) AS known_customer_pct
FROM paid_merchandise_sales GROUP BY 1 ORDER BY paid_rows DESC;
