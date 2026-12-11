
-- Why: Create a typed staging table while preserving all 36 source fields.
-- The raw table remains unchanged.
-- Unknown values will be converted to NULL during the next loading step.

CREATE TABLE IF NOT EXISTS staging.incident_events (
    number TEXT,
    incident_state TEXT,
    active BOOLEAN,
    reassignment_count INTEGER,
    reopen_count INTEGER,
    sys_mod_count INTEGER,
    made_sla BOOLEAN,
    caller_id TEXT,
    opened_by TEXT,
    opened_at TIMESTAMP,
    sys_created_by TEXT,
    sys_created_at TIMESTAMP,
    sys_updated_by TEXT,
    sys_updated_at TIMESTAMP,
    contact_type TEXT,
    location TEXT,
    category TEXT,
    subcategory TEXT,
    u_symptom TEXT,
    cmdb_ci TEXT,
    impact INTEGER,
    urgency INTEGER,
    priority INTEGER,
    assignment_group TEXT,
    assigned_to TEXT,
    knowledge BOOLEAN,
    u_priority_confirmation BOOLEAN,
    notify BOOLEAN,
    problem_id TEXT,
    rfc TEXT,
    vendor TEXT,
    caused_by TEXT,
    closed_code TEXT,
    resolved_by TEXT,
    resolved_at TIMESTAMP,
    closed_at TIMESTAMP
);
