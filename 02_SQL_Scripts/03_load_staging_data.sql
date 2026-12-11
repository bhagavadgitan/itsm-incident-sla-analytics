
-- Why: Load every raw event into staging with explicit data-type conversions.
-- The raw source table is never modified.
-- '?' placeholders become SQL NULL.
-- Priority remains TEXT to preserve descriptive labels.

INSERT INTO staging.incident_events (
    number, incident_state, active,
    reassignment_count, reopen_count, sys_mod_count, made_sla,
    caller_id, opened_by, opened_at,
    sys_created_by, sys_created_at,
    sys_updated_by, sys_updated_at,
    contact_type, location, category, subcategory, u_symptom,
    cmdb_ci, impact, urgency, priority,
    assignment_group, assigned_to, knowledge,
    u_priority_confirmation, notify, problem_id, rfc,
    vendor, caused_by, closed_code, resolved_by,
    resolved_at, closed_at
)
SELECT
    NULLIF(number, '?'),
    NULLIF(incident_state, '?'),
    NULLIF(active, '?')::BOOLEAN,
    NULLIF(reassignment_count, '?')::INTEGER,
    NULLIF(reopen_count, '?')::INTEGER,
    NULLIF(sys_mod_count, '?')::INTEGER,
    NULLIF(made_sla, '?')::BOOLEAN,
    NULLIF(caller_id, '?'),
    NULLIF(opened_by, '?'),
    TO_TIMESTAMP(NULLIF(opened_at, '?'), 'DD/MM/YYYY HH24:MI')
        AT TIME ZONE current_setting('TimeZone'),
    NULLIF(sys_created_by, '?'),
    TO_TIMESTAMP(NULLIF(sys_created_at, '?'), 'DD/MM/YYYY HH24:MI')
        AT TIME ZONE current_setting('TimeZone'),
    NULLIF(sys_updated_by, '?'),
    TO_TIMESTAMP(NULLIF(sys_updated_at, '?'), 'DD/MM/YYYY HH24:MI')
        AT TIME ZONE current_setting('TimeZone'),
    NULLIF(contact_type, '?'),
    NULLIF(location, '?'),
    NULLIF(category, '?'),
    NULLIF(subcategory, '?'),
    NULLIF(u_symptom, '?'),
    NULLIF(cmdb_ci, '?'),
    -- Why: Preserve descriptive classification labels from the source.
	NULLIF(impact, '?'),
	NULLIF(urgency, '?'),
	NULLIF(priority, '?'),
    NULLIF(assignment_group, '?'),
    NULLIF(assigned_to, '?'),
    NULLIF(knowledge, '?')::BOOLEAN,
    NULLIF(u_priority_confirmation, '?')::BOOLEAN,
	NULLIF(notify, '?'),    
	NULLIF(problem_id, '?'),
    NULLIF(rfc, '?'),
    NULLIF(vendor, '?'),
    NULLIF(caused_by, '?'),
    NULLIF(closed_code, '?'),
    NULLIF(resolved_by, '?'),
    TO_TIMESTAMP(NULLIF(resolved_at, '?'), 'DD/MM/YYYY HH24:MI')
        AT TIME ZONE current_setting('TimeZone'),
    TO_TIMESTAMP(NULLIF(closed_at, '?'), 'DD/MM/YYYY HH24:MI')
        AT TIME ZONE current_setting('TimeZone')
FROM raw.incident_event_log;
