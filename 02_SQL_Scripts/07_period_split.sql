-- Step 1(a): Anomalous vs. Stable period comparison (ties to 24,644 window)
SELECT CASE
           WHEN in_stable_period = TRUE THEN 'Stable period (16 Mar - 31 May 2016)'
           ELSE 'Anomalous period (29 Feb - 15 Mar 2016, descriptive only)'
       END AS period_type,
       COUNT(*) AS total_incidents,
       COUNT(*) FILTER (WHERE NOT made_sla) AS breached_incidents,
       COUNT(*) FILTER (WHERE made_sla) AS met_incidents,
       ROUND(100.0 * COUNT(*) FILTER (WHERE NOT made_sla) / COUNT(*), 2) AS breach_rate_pct
FROM analytics.fact_incidents
WHERE in_analysis_window = TRUE
GROUP BY in_stable_period
ORDER BY in_stable_period DESC;

