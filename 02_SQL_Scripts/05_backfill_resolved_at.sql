-- Why: Backfill missing resolved_at values from the earliest
-- Resolved event, flag imputed records, and recalculate duration.

BEGIN;

WITH first_resolved AS (
    SELECT
        number,
        MIN(sys_updated_at) AS first_resolved_event_at
    FROM staging.incident_events
    WHERE incident_state = 'Resolved'
    GROUP BY number
)
UPDATE analytics.fact_incidents AS f
SET
    resolved_at = r.first_resolved_event_at,
    resolved_at_imputed = TRUE,
    resolved_at_source = 'first_resolved_event',
    resolution_hours =
        EXTRACT(EPOCH FROM (
            r.first_resolved_event_at - f.opened_at
        )) / 3600.0
FROM first_resolved AS r
WHERE f.number = r.number
  AND f.resolved_at IS NULL
  AND r.first_resolved_event_at IS NOT NULL;

COMMIT;