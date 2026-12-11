-- Step 1(b): Stable period overall SLA KPIs
WITH stable_incidents AS (
    SELECT number,
           made_sla
    FROM analytics.fact_incidents
    WHERE in_stable_period = TRUE
)
SELECT COUNT(*) AS total_incidents,
       COUNT(*) FILTER (WHERE NOT made_sla) AS breached_incidents,
       COUNT(*) FILTER (WHERE made_sla) AS met_incidents,
       ROUND(100.0 * COUNT(*) FILTER (WHERE NOT made_sla) / COUNT(*), 2) AS breach_rate_pct
FROM stable_incidents;

