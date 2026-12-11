-- step 3
WITH p3_p4_cleaned AS (
    SELECT COALESCE(NULLIF(TRIM(category), '?'), 'Unknown') AS raw_category,
           made_sla,
           resolution_hours,
           resolved_at_imputed
    FROM analytics.fact_incidents
    WHERE in_stable_period = TRUE
      AND priority IN ('3 - Moderate', '4 - Low')
),
category_counts AS (
    SELECT raw_category,
           COUNT(*) AS cat_total
    FROM p3_p4_cleaned
    GROUP BY raw_category
),
pooled AS (
    SELECT CASE
               WHEN c.raw_category = 'Unknown' THEN 'Unknown'
               WHEN cc.cat_total < 50 THEN 'Other (small categories)'
               ELSE c.raw_category
           END AS category_group,
           c.made_sla,
           c.resolution_hours,
           c.resolved_at_imputed
    FROM p3_p4_cleaned c
    JOIN category_counts cc ON c.raw_category = cc.raw_category
),
summary AS (
    SELECT category_group,
           COUNT(*) AS incidents,
           COUNT(*) FILTER (WHERE NOT made_sla) AS breaches,
           ROUND(100.0 * COUNT(*) FILTER (WHERE NOT made_sla) / COUNT(*), 2) AS breach_rate_pct,
           ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours))::numeric, 2) AS median_hrs_with_backfill,
           ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours) FILTER (WHERE NOT resolved_at_imputed))::numeric, 2) AS median_hrs_recorded_only
    FROM pooled
    GROUP BY category_group
)
SELECT category_group,
       incidents,
       breaches,
       breach_rate_pct,
       CASE
           WHEN breach_rate_pct >= 40.0 THEN 'High breach rate (>=40%)'
           ELSE 'Standard'
       END AS rate_flag,
       median_hrs_with_backfill,
       median_hrs_recorded_only
FROM summary
ORDER BY breaches DESC;