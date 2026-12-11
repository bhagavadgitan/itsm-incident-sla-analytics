-- Why: Create separate, clearly defined layers for the ITSM data pipeline.
-- IF NOT EXISTS makes this script safe to run again.

CREATE SCHEMA IF NOT EXISTS raw;

CREATE SCHEMA IF NOT EXISTS staging;

CREATE SCHEMA IF NOT EXISTS analytics;