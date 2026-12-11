-- step 5
WITH p3_p4_base AS (
    SELECT COALESCE(NULLIF(TRIM(assignment_group), '?'), 'Unknown') AS raw_group,
           COALESCE(NULLIF(TRIM(category), '?'), 'Unknown') AS raw_category,
           made_sla
    FROM analytics.fact_incidents
    WHERE in_stable_period = TRUE
      AND priority IN ('3 - Moderate', '4 - Low')
),
group_sizes AS (
    SELECT raw_group,
           COUNT(*) AS group_incidents
    FROM p3_p4_base
    GROUP BY raw_group
),
category_rates AS (
    SELECT raw_category,
           1.0 * COUNT(*) FILTER (WHERE NOT made_sla) / COUNT(*) AS cat_rate_all,
           1.0 * COUNT(*) FILTER (WHERE NOT made_sla AND raw_group <> 'Group 70')
               / NULLIF(COUNT(*) FILTER (WHERE raw_group <> 'Group 70'), 0) AS cat_rate_excl_g70
    FROM p3_p4_base
    GROUP BY raw_category
),
group_cat_cells AS (
    SELECT CASE
               WHEN b.raw_group = 'Unknown' THEN 'Unknown'
               WHEN gs.group_incidents < 100 THEN 'Other (small groups)'
               ELSE b.raw_group
           END AS final_group,
           CASE
               WHEN b.raw_group <> 'Unknown' AND gs.group_incidents >= 100 THEN 1
               ELSE 0
           END AS is_ranked,
           b.raw_category,
           COUNT(*) AS cell_incidents,
           COUNT(*) FILTER (WHERE NOT b.made_sla) AS cell_obs_breaches,
           COUNT(*) * cr.cat_rate_all AS cell_exp_all,
           COUNT(*) * COALESCE(cr.cat_rate_excl_g70, cr.cat_rate_all) AS cell_exp_excl_g70
    FROM p3_p4_base b
    JOIN group_sizes gs ON b.raw_group = gs.raw_group
    JOIN category_rates cr ON b.raw_category = cr.raw_category
    GROUP BY 1, 2, 3, cr.cat_rate_all, cr.cat_rate_excl_g70
),
group_standardised AS (
    SELECT final_group,
           is_ranked,
           SUM(cell_incidents) AS incidents,
           SUM(cell_obs_breaches) AS observed_breaches,
           ROUND(SUM(cell_exp_all)::numeric, 2) AS exp_breaches_all,
           ROUND(SUM(cell_exp_excl_g70)::numeric, 2) AS exp_breaches_excl_g70
    FROM group_cat_cells
    GROUP BY final_group, is_ranked
)
SELECT final_group,
       incidents,
       observed_breaches,
       exp_breaches_all,
       ROUND((observed_breaches / NULLIF(exp_breaches_all, 0))::numeric, 2) AS oe_ratio_all,
       ROUND((observed_breaches - exp_breaches_all)::numeric, 2) AS obs_minus_exp_all,
       exp_breaches_excl_g70,
       ROUND((observed_breaches / NULLIF(exp_breaches_excl_g70, 0))::numeric, 2) AS oe_ratio_excl_g70,
       ROUND((observed_breaches - exp_breaches_excl_g70)::numeric, 2) AS obs_minus_exp_excl_g70
FROM group_standardised
ORDER BY is_ranked DESC, oe_ratio_excl_g70 DESC;