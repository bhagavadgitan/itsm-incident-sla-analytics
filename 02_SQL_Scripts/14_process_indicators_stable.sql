--step6
WITH p3_stable AS (
    SELECT made_sla,
           resolution_hours,
           resolved_at_imputed,
           CASE
               WHEN reassignment_count = 0 THEN '0'
               WHEN reassignment_count = 1 THEN '1'
               WHEN reassignment_count BETWEEN 2 AND 3 THEN '2-3'
               ELSE '4+'
           END AS reassign_bucket,
           CASE
               WHEN reassignment_count = 0 THEN 1
               WHEN reassignment_count = 1 THEN 2
               WHEN reassignment_count BETWEEN 2 AND 3 THEN 3
               ELSE 4
           END AS reassign_sort,
           CASE
               WHEN reopen_count = 0 THEN '0'
               ELSE '1+'
           END AS reopen_bucket,
           CASE
               WHEN reopen_count = 0 THEN 1
               ELSE 2
           END AS reopen_sort,
           CASE
               WHEN distinct_groups_touched <= 1 THEN '0-1'
               WHEN distinct_groups_touched = 2 THEN '2'
               ELSE '3+'
           END AS groups_touched_bucket,
           CASE
               WHEN distinct_groups_touched <= 1 THEN 1
               WHEN distinct_groups_touched = 2 THEN 2
               ELSE 3
           END AS groups_touched_sort
    FROM analytics.fact_incidents
    WHERE in_stable_period = TRUE
      AND priority = '3 - Moderate'
),
combined AS (
    SELECT 'Reassignment count (descriptive only, confounded by ticket duration)' AS indicator,
           reassign_sort AS sort_order,
           reassign_bucket AS bucket,
           COUNT(*) AS incidents,
           COUNT(*) FILTER (WHERE NOT made_sla) AS breaches,
           ROUND(100.0 * COUNT(*) FILTER (WHERE NOT made_sla) / COUNT(*), 2) AS breach_rate_pct,
           ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours))::numeric, 2) AS median_hrs_with_backfill,
           ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours) FILTER (WHERE NOT resolved_at_imputed))::numeric, 2) AS median_hrs_recorded_only
    FROM p3_stable
    GROUP BY reassign_sort, reassign_bucket

    UNION ALL

    SELECT 'Reopen count (descriptive only, confounded by ticket duration)' AS indicator,
           reopen_sort AS sort_order,
           reopen_bucket AS bucket,
           COUNT(*) AS incidents,
           COUNT(*) FILTER (WHERE NOT made_sla) AS breaches,
           ROUND(100.0 * COUNT(*) FILTER (WHERE NOT made_sla) / COUNT(*), 2) AS breach_rate_pct,
           ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours))::numeric, 2) AS median_hrs_with_backfill,
           ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours) FILTER (WHERE NOT resolved_at_imputed))::numeric, 2) AS median_hrs_recorded_only
    FROM p3_stable
    GROUP BY reopen_sort, reopen_bucket

    UNION ALL

    SELECT 'Distinct groups touched (descriptive only, confounded by ticket duration)' AS indicator,
           groups_touched_sort AS sort_order,
           groups_touched_bucket AS bucket,
           COUNT(*) AS incidents,
           COUNT(*) FILTER (WHERE NOT made_sla) AS breaches,
           ROUND(100.0 * COUNT(*) FILTER (WHERE NOT made_sla) / COUNT(*), 2) AS breach_rate_pct,
           ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours))::numeric, 2) AS median_hrs_with_backfill,
           ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours) FILTER (WHERE NOT resolved_at_imputed))::numeric, 2) AS median_hrs_recorded_only
    FROM p3_stable
    GROUP BY groups_touched_sort, groups_touched_bucket
)
SELECT indicator,
       bucket,
       incidents,
       breaches,
       breach_rate_pct,
       median_hrs_with_backfill,
       median_hrs_recorded_only
FROM combined
ORDER BY indicator, sort_order;