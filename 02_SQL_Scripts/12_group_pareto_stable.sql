-- step4
WITH p3_p4_groups AS (
    SELECT COALESCE(NULLIF(TRIM(assignment_group), '?'), 'Unknown') AS raw_group,
           made_sla
    FROM analytics.fact_incidents
    WHERE in_stable_period = TRUE
      AND priority IN ('3 - Moderate', '4 - Low')
),
group_totals AS (
    SELECT raw_group,
           COUNT(*) AS group_incidents
    FROM p3_p4_groups
    GROUP BY raw_group
),
bucketed AS (
    SELECT CASE
               WHEN g.raw_group = 'Unknown' THEN 'Unknown'
               WHEN gt.group_incidents < 100 THEN 'Other (small groups)'
               ELSE g.raw_group
           END AS final_group,
           CASE
               WHEN g.raw_group <> 'Unknown' AND gt.group_incidents >= 100 THEN 1
               ELSE 0
           END AS is_ranked,
           g.made_sla
    FROM p3_p4_groups g
    JOIN group_totals gt ON g.raw_group = gt.raw_group
),
aggregated AS (
    SELECT final_group,
           is_ranked,
           COUNT(*) AS incidents,
           COUNT(*) FILTER (WHERE NOT made_sla) AS breaches
    FROM bucketed
    GROUP BY final_group, is_ranked
)
SELECT CASE
           WHEN is_ranked = 1 THEN RANK() OVER (PARTITION BY is_ranked ORDER BY breaches DESC)
           ELSE NULL
       END AS rank,
       final_group,
       incidents,
       breaches,
       ROUND(100.0 * breaches / incidents, 2) AS breach_rate_pct,
       ROUND(100.0 * breaches / SUM(breaches) OVER (), 2) AS share_of_breaches_pct,
       ROUND(
           100.0 * SUM(breaches) OVER (ORDER BY is_ranked DESC, breaches DESC, final_group)
           / SUM(breaches) OVER (),
           2
       ) AS cumulative_breach_share_pct
FROM aggregated
ORDER BY is_ranked DESC, breaches DESC, final_group;