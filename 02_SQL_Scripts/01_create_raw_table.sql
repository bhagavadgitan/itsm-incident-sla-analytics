
-- Why: Create an untouched raw landing table.
-- All columns are TEXT to preserve the original CSV values.
-- No cleaning, conversion, or removal happens in this layer.

CREATE TABLE IF NOT EXISTS raw.incident_event_log (
    number TEXT,
    incident_state TEXT,
    active TEXT,
    reassignment_count TEXT,
    reopen_count TEXT,
    sys_mod_count TEXT,
    made_sla TEXT,
    caller_id TEXT,
    opened_by TEXT,
    opened_at TEXT,
    sys_created_by TEXT,
    sys_created_at TEXT,
    sys_updated_by TEXT,
    sys_updated_at TEXT,
    contact_type TEXT,
    location TEXT,
    category TEXT,
    subcategory TEXT,
    u_symptom TEXT,
    cmdb_ci TEXT,
    impact TEXT,
    urgency TEXT,
    priority TEXT,
    assignment_group TEXT,
    assigned_to TEXT,
    knowledge TEXT,
    u_priority_confirmation TEXT,
    notify TEXT,
    problem_id TEXT,
    rfc TEXT,
    vendor TEXT,
    caused_by TEXT,
    closed_code TEXT,
    resolved_by TEXT,
    resolved_at TEXT,
    closed_at TEXT
);
