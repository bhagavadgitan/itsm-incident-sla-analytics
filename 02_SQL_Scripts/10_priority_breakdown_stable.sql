WITH priority_base AS (
    SELECT CASE
               WHEN priority IN ('1 - Critical', '2 - High') THEN 'P1-P2 (Ceiling / Descriptive)'
               ELSE 'P3-P4 (Analytical Focus)'
           END AS priority_tier,
           priority,
           made_sla,
           resolution_hours,
           resolved_at_imputed
    FROM analytics.fact_incidents
    WHERE in_stable_period = TRUE
)
SELECT priority_tier,
       priority,
       COUNT(*) AS incidents,
       COUNT(*) FILTER (WHERE NOT made_sla) AS breaches,
       ROUND(100.0 * COUNT(*) FILTER (WHERE NOT made_sla) / COUNT(*), 2) AS breach_rate_pct,
       COUNT(*) FILTER (WHERE resolution_hours IS NOT NULL) AS resolved_with_backfill_n,
       ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours))::numeric, 2) AS median_hrs_with_backfill,
       ROUND((PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY resolution_hours))::numeric, 2) AS p90_hrs_with_backfill,
       COUNT(*) FILTER (WHERE NOT resolved_at_imputed AND resolution_hours IS NOT NULL) AS recorded_only_n,
       ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours) FILTER (WHERE NOT resolved_at_imputed))::numeric, 2) AS median_hrs_recorded_only,
       ROUND((PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY resolution_hours) FILTER (WHERE NOT resolved_at_imputed))::numeric, 2) AS p90_hrs_recorded_only
FROM priority_base
GROUP BY priority_tier, priority
ORDER BY priority_tier, priority;