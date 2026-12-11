-- =====================================================================
-- 07_stable_period_flag.sql
-- Purpose : Add a flag marking the stable analysis period.
-- Why     : Before 16 Mar 2016 the made_sla flag behaved abnormally.
--           Incidents resolved within 1 hour were marked breached 62.6% of
--           the time (vs 1.3% from 16 Mar onward), so 29 Feb to 15 Mar is
--           treated as a separate anomalous period.
-- Run     : After scripts 01-06.
-- =====================================================================

ALTER TABLE analytics.fact_incidents
    ADD COLUMN IF NOT EXISTS in_stable_period boolean;

UPDATE analytics.fact_incidents
SET in_stable_period = (opened_at >= TIMESTAMP '2016-03-16'
                        AND opened_at <  TIMESTAMP '2016-06-01');

-- Check. Expected: stable = 19872, early = 4772 (together 24644 = analysis window).
SELECT COUNT(*) FILTER (WHERE in_stable_period)                         AS stable,
       COUNT(*) FILTER (WHERE in_analysis_window AND NOT in_stable_period) AS early
FROM analytics.fact_incidents;
