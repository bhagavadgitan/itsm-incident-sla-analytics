import os
import psycopg2
import pandas as pd

DB_CONFIG = {
    "host": os.getenv("PGHOST", "localhost"),
    "port": os.getenv("PGPORT", "5432"),
    "dbname": os.getenv("PGDATABASE", "itsm_sla_analytics"),
    "user": os.getenv("PGUSER", "postgres"),
    "password": os.getenv("PGPASSWORD", ""),
}

OUT_DIR = r"C:\Users\user\OneDrive\Documents\Enterprise_ITSM_Incident_Analytics\05_Reports\pbi_overview"
os.makedirs(OUT_DIR, exist_ok=True)

with psycopg2.connect(**DB_CONFIG) as conn:
    # 1. Headline KPIs (Stable P3/P4 cohort, Train vs. May drift, Pre-16 Mar hygiene)
    kpi_df = pd.read_sql_query("""
        SELECT
            COUNT(*) FILTER (WHERE in_stable_period AND priority IN ('3 - Moderate', '4 - Low')) AS stable_p3_p4_tickets,
            COUNT(*) FILTER (WHERE in_stable_period AND priority IN ('3 - Moderate', '4 - Low') AND NOT made_sla) AS stable_p3_p4_breaches,
            ROUND(100.0 * COUNT(*) FILTER (WHERE in_stable_period AND priority IN ('3 - Moderate', '4 - Low') AND NOT made_sla)
                / NULLIF(COUNT(*) FILTER (WHERE in_stable_period AND priority IN ('3 - Moderate', '4 - Low')), 0), 2) AS overall_breach_rate_pct,
            ROUND(100.0 * COUNT(*) FILTER (WHERE in_stable_period AND priority IN ('3 - Moderate', '4 - Low') AND opened_at < '2016-05-01' AND NOT made_sla)
                / NULLIF(COUNT(*) FILTER (WHERE in_stable_period AND priority IN ('3 - Moderate', '4 - Low') AND opened_at < '2016-05-01'), 0), 2) AS mar_apr_breach_rate_pct,
            ROUND(100.0 * COUNT(*) FILTER (WHERE in_stable_period AND priority IN ('3 - Moderate', '4 - Low') AND opened_at >= '2016-05-01' AND NOT made_sla)
                / NULLIF(COUNT(*) FILTER (WHERE in_stable_period AND priority IN ('3 - Moderate', '4 - Low') AND opened_at >= '2016-05-01'), 0), 2) AS may_breach_rate_pct,
            COUNT(*) FILTER (WHERE in_analysis_window AND NOT in_stable_period) AS excluded_pre_mar16_tickets
        FROM analytics.fact_incidents;
    """, conn)

    # 2. Weekly Trend (Stable P3/P4 cohort)
    weekly_df = pd.read_sql_query("""
        SELECT
            DATE_TRUNC('week', opened_at)::date AS week_start,
            CASE WHEN opened_at < '2016-05-01' THEN 'Train (Mar-Apr)' ELSE 'Test (May)' END AS split_period,
            COUNT(*) AS tickets,
            COUNT(*) FILTER (WHERE NOT made_sla) AS breaches,
            ROUND(100.0 * COUNT(*) FILTER (WHERE NOT made_sla) / COUNT(*), 2) AS breach_rate_pct
        FROM analytics.fact_incidents
        WHERE in_stable_period = TRUE
          AND priority IN ('3 - Moderate', '4 - Low')
        GROUP BY 1, 2
        ORDER BY 1;
    """, conn)

    # 3. Priority Tier Breakdown (All stable-period priorities: P1-P4)
    prio_df = pd.read_sql_query("""
        SELECT
            priority,
            CASE WHEN priority IN ('3 - Moderate', '4 - Low') THEN 'Modeled Scope (P3/P4)' ELSE 'Descriptive Ceiling (P1/P2)' END AS scope_group,
            COUNT(*) AS tickets,
            COUNT(*) FILTER (WHERE NOT made_sla) AS breaches,
            ROUND(100.0 * COUNT(*) FILTER (WHERE NOT made_sla) / COUNT(*), 2) AS breach_rate_pct
        FROM analytics.fact_incidents
        WHERE in_stable_period = TRUE
        GROUP BY 1, 2
        ORDER BY 1;
    """, conn)

kpi_df.to_csv(os.path.join(OUT_DIR, "01_executive_kpis.csv"), index=False)
weekly_df.to_csv(os.path.join(OUT_DIR, "02_weekly_p3_p4_trend.csv"), index=False)
prio_df.to_csv(os.path.join(OUT_DIR, "03_priority_breakdown.csv"), index=False)

print(f"[Saved] 3 Page 1 CSVs exported to: {OUT_DIR}")
print("\n--- Priority Breakdown Preview ---")
print(prio_df.to_string(index=False))