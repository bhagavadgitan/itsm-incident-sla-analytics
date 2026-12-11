-- Why: Create one incident-level record using the latest event,
-- calculate initial resolution duration, and preserve data-quality flags.

CREATE TABLE IF NOT EXISTS analytics.fact_incidents AS
WITH final_events AS (
    SELECT DISTINCT ON (number)
        *
    FROM staging.incident_events
    ORDER BY
        number,
        sys_updated_at DESC,
        sys_mod_count DESC
),
group_counts AS (
    SELECT
        number,
        COUNT(DISTINCT assignment_group) AS distinct_groups_touched
    FROM staging.incident_events
    GROUP BY number
)
SELECT
    f.*,

    COALESCE(g.distinct_groups_touched, 0) AS distinct_groups_touched,

    CASE
        WHEN f.opened_at >= TIMESTAMP '2016-02-29 00:00:00'
         AND f.opened_at <  TIMESTAMP '2016-06-01 00:00:00'
        THEN TRUE
        ELSE FALSE
    END AS in_analysis_window,

    CASE
        WHEN f.resolved_at IS NOT NULL
        THEN EXTRACT(EPOCH FROM (f.resolved_at - f.opened_at)) / 3600.0
        ELSE NULL
    END AS resolution_hours,

    FALSE AS resolved_at_imputed,

    CASE
        WHEN f.resolved_at IS NOT NULL THEN 'source'
        ELSE 'missing'
    END AS resolved_at_source

FROM final_events f
LEFT JOIN group_counts g
    ON f.number = g.number;