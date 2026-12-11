-- =====================================================================
-- 06_reconciliation.sql
-- Purpose : Prove the database matches the Day 1 Python audit.
-- Run     : After scripts 01-05. Every row in section A must read PASS.
-- =====================================================================

-- A. Count and integrity checks ---------------------------------------
WITH checks AS (
  SELECT 'raw event rows' AS check_name, COUNT(*)::numeric AS actual, 141712::numeric AS expected
    FROM raw.incident_event_log
  UNION ALL SELECT 'staging event rows', COUNT(*), 141712 FROM staging.incident_events
  UNION ALL SELECT 'incidents in fact', COUNT(*), 24918 FROM analytics.fact_incidents
  UNION ALL SELECT 'duplicate incident IDs', COUNT(*) - COUNT(DISTINCT number), 0 FROM analytics.fact_incidents
  UNION ALL SELECT 'breaches (made_sla = false)', COUNT(*) FILTER (WHERE NOT made_sla), 9115 FROM analytics.fact_incidents
  UNION ALL SELECT 'met (made_sla = true)', COUNT(*) FILTER (WHERE made_sla), 15803 FROM analytics.fact_incidents
  UNION ALL SELECT 'in analysis window', COUNT(*) FILTER (WHERE in_analysis_window), 24644 FROM analytics.fact_incidents
  UNION ALL SELECT 'backfilled resolved_at', COUNT(*) FILTER (WHERE resolved_at_imputed), 1543 FROM analytics.fact_incidents
  UNION ALL SELECT 'still missing resolved_at', COUNT(*) FILTER (WHERE resolved_at IS NULL), 13 FROM analytics.fact_incidents
  UNION ALL SELECT 'negative durations', COUNT(*) FILTER (WHERE resolution_hours < 0), 0 FROM analytics.fact_incidents
  UNION ALL SELECT 'durations over 30 days', COUNT(*) FILTER (WHERE resolution_hours > 720), 1149 FROM analytics.fact_incidents
  UNION ALL SELECT 'negative reassignment counts', COUNT(*) FILTER (WHERE reassignment_count < 0), 0 FROM analytics.fact_incidents
  UNION ALL SELECT 'negative reopen counts', COUNT(*) FILTER (WHERE reopen_count < 0), 0 FROM analytics.fact_incidents
)
SELECT check_name, actual, expected,
       CASE WHEN actual = expected THEN 'PASS' ELSE 'CHECK' END AS result
FROM checks;

-- B. Breach rate by priority. Python audit: 98.15 / 99.51 / 35.46 / 15.89 ----
SELECT priority,
       COUNT(*) AS incidents,
       ROUND(100.0 * COUNT(*) FILTER (WHERE NOT made_sla) / COUNT(*), 2) AS breach_rate_pct
FROM analytics.fact_incidents
GROUP BY priority
ORDER BY priority;

-- C. Average distinct groups touched. Python audit: 1.5514 ---------------------
SELECT ROUND(AVG(distinct_groups_touched), 4) AS avg_groups_touched
FROM analytics.fact_incidents;

-- D. Median resolution hours by priority after backfill.
--    Python audit: Critical 80.24 | High 38.23 | Moderate 15.05 | Low 1.65 ------
SELECT priority,
       ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours))::numeric, 2) AS median_hours
FROM analytics.fact_incidents
GROUP BY priority
ORDER BY priority;
