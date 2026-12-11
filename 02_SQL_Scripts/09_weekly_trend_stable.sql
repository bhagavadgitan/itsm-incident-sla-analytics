-- Step 1(c): Weekly incident volume and SLA breach trend (Stable period only)
WITH weekly_stable AS (
    SELECT DATE_TRUNC('week', opened_at)::date AS week_start,
           COUNT(*) AS incidents,
           COUNT(*) FILTER (WHERE NOT made_sla) AS breaches,
           COUNT(*) FILTER (WHERE made_sla) AS met
    FROM analytics.fact_incidents
    WHERE in_stable_period = TRUE
    GROUP BY DATE_TRUNC('week', opened_at)::date
)
SELECT week_start,
       incidents,
       breaches,
       met,
       ROUND(100.0 * breaches / incidents, 2) AS breach_rate_pct
FROM weekly_stable
ORDER BY week_start;