import os
import psycopg2
import numpy as np
import pandas as pd

# 1. PostgreSQL connection settings (blank password for local trust auth; safe for GitHub)
DB_CONFIG = {
    "host": os.getenv("PGHOST", "localhost"),
    "port": os.getenv("PGPORT", "5432"),
    "dbname": os.getenv("PGDATABASE", "itsm_sla_analytics"),
    "user": os.getenv("PGUSER", "postgres"),
    "password": os.getenv("PGPASSWORD", ""),
}

# 2. Pull verified P3 & P4 stable-period cohort from analytics.fact_incidents
# Note: assignment_group and category reflect final record values (same as Day 3)
QUERY = """
SELECT
    number,
    opened_at,
    made_sla,
    priority,
    category AS final_category,
    assignment_group AS final_group,
    reassignment_count,
    reopen_count,
    distinct_groups_touched,
    resolution_hours
FROM analytics.fact_incidents
WHERE in_stable_period = TRUE
  AND priority IN ('3 - Moderate', '4 - Low');
"""

with psycopg2.connect(**DB_CONFIG) as conn:
    df = pd.read_sql_query(QUERY, conn)

df["breached"] = (~df["made_sla"]).astype(int)
df["final_group"] = df["final_group"].fillna("Unknown").astype(str).str.strip()
df["final_category"] = df["final_category"].fillna("Unknown").astype(str).str.strip()
df["reassignment_count"] = df["reassignment_count"].fillna(0).astype(int)

total_tickets = len(df)
total_breaches = int(df["breached"].sum())
overall_rate = float(df["breached"].mean())

print("=== DAY 5: CATEGORY-ADJUSTED O/E RATIOS, DESCRIPTIVE TIERS & EXCESS BREACHES ===")
print("Dataset note: Public anonymised ServiceNow log (UCI), not Tata Communications or telecom data.")
print("Method note : All findings reflect statistical associations, not causal effects.")
print(f"Cohort      : {total_tickets:,} P3/P4 stable-period tickets | {total_breaches:,} breaches ({overall_rate * 100:.2f}%)")

rng = np.random.default_rng(42)
N_BOOT = 2000

# ==============================================================================
# PART A: OBSERVED / EXPECTED (O/E) BREACH RATIO FOR FINAL GROUPS (100+ TICKETS)
# Expected = sum over final_category of (group tickets in category * peer category breach rate excluding Group 70)
# ==============================================================================
peer_df = df[df["final_group"] != "Group 70"].copy()
peer_overall_rate = float(peer_df["breached"].mean())
peer_cat_rates = peer_df.groupby("final_category")["breached"].mean()

# Map peer category breach rate to every ticket (fallback to peer_overall_rate if a category had only Group 70)
df["peer_expected_prob"] = df["final_category"].map(peer_cat_rates).fillna(peer_overall_rate)

group_counts = df["final_group"].value_counts()
eligible_groups = group_counts[group_counts >= 100].index.tolist()

part_a_rows = []
boot_obs_by_group = {}
expected_by_group = {}

for grp in eligible_groups:
    sub = df[df["final_group"] == grp]
    n_grp = len(sub)
    obs_breaches = int(sub["breached"].sum())
    obs_rate = float(sub["breached"].mean())
    exp_breaches = float(sub["peer_expected_prob"].sum())
    oe_ratio = obs_breaches / exp_breaches

    # Resample group's tickets 2,000 times via rng.binomial (benchmark uncertainty ignored)
    boot_obs = rng.binomial(n=n_grp, p=obs_rate, size=N_BOOT)
    boot_oe = boot_obs / exp_breaches

    ci_low = float(np.percentile(boot_oe, 2.5))
    ci_high = float(np.percentile(boot_oe, 97.5))
    above_1 = bool(ci_low > 1.0)

    boot_obs_by_group[grp] = boot_obs
    expected_by_group[grp] = exp_breaches

    part_a_rows.append({
        "final_group": grp,
        "tickets": n_grp,
        "observed_breaches": obs_breaches,
        "expected_breaches_excl_g70": round(exp_breaches, 2),
        "obs_breach_rate_pct": round(obs_rate * 100, 2),
        "exp_breach_rate_pct": round((exp_breaches / n_grp) * 100, 2),
        "oe_ratio": round(oe_ratio, 3),
        "oe_ci_low_95": round(ci_low, 3),
        "oe_ci_high_95": round(ci_high, 3),
        "ci_entirely_above_1": above_1,
        "benchmark_note": "Peer final_category rate excl. Group 70; benchmark uncertainty ignored",
    })

part_a_df = pd.DataFrame(part_a_rows).sort_values("oe_ratio", ascending=False).reset_index(drop=True)

print("\n--- Part A: Final Groups with 100+ P3/P4 Tickets — Observed/Expected (O/E) Breach Ratio ---")
print("Note: Expected uses final_category breach rates across all final groups EXCEPT Group 70; benchmark uncertainty is ignored.")
print(f"Group 12 included check: {'Group 12' in set(part_a_df['final_group'])}")
disp_a = [
    "final_group", "tickets", "observed_breaches", "expected_breaches_excl_g70",
    "oe_ratio", "oe_ci_low_95", "oe_ci_high_95", "ci_entirely_above_1"
]
print(part_a_df[disp_a].to_string(index=False))

# ==============================================================================
# PART B: REASSIGNMENT TIERS VS. ZERO-REASSIGNMENT BASELINE (DESCRIPTIVE ONLY)
# ==============================================================================
zero_mask = df["reassignment_count"] == 0
n_zero = int(zero_mask.sum())
obs_zero_rate = float(df.loc[zero_mask, "breached"].mean())

# Use rng.binomial for reference-group resampling to save memory
boot_zero_rates = rng.binomial(n=n_zero, p=obs_zero_rate, size=N_BOOT) / n_zero

tiers = [
    ("0 reassignments (baseline)", df["reassignment_count"] == 0),
    ("1 reassignment", df["reassignment_count"] == 1),
    ("2+ reassignments", df["reassignment_count"] >= 2),
    ("Any reassignment (1+)", df["reassignment_count"] >= 1),
]

part_b_rows = []
for label, mask in tiers:
    n_sub = int(mask.sum())
    b_sub = int(df.loc[mask, "breached"].sum())
    obs_sub_rate = float(df.loc[mask, "breached"].mean())
    obs_ratio = obs_sub_rate / obs_zero_rate

    boot_sub_rates = rng.binomial(n=n_sub, p=obs_sub_rate, size=N_BOOT) / n_sub
    boot_ratios = boot_sub_rates / boot_zero_rates

    part_b_rows.append({
        "reassignment_tier": label,
        "tickets": n_sub,
        "breaches": b_sub,
        "obs_rate_pct": round(obs_sub_rate * 100, 2),
        "rate_ci_low_95_pct": round(float(np.percentile(boot_sub_rates, 2.5)) * 100, 2),
        "rate_ci_high_95_pct": round(float(np.percentile(boot_sub_rates, 97.5)) * 100, 2),
        "rate_ratio_vs_0_reass": round(obs_ratio, 2),
        "ratio_ci_low_95": round(float(np.percentile(boot_ratios, 2.5)), 2),
        "ratio_ci_high_95": round(float(np.percentile(boot_ratios, 97.5)), 2),
        "interpretation": "Descriptive association only (not causal)",
    })

part_b_df = pd.DataFrame(part_b_rows)
print("\n--- Part B: Reassignment Tiers vs. Zero-Reassignment Baseline (Descriptive Only) ---")
disp_b = [
    "reassignment_tier", "tickets", "breaches", "obs_rate_pct",
    "rate_ratio_vs_0_reass", "ratio_ci_low_95", "ratio_ci_high_95"
]
print(part_b_df[disp_b].to_string(index=False))

# ==============================================================================
# PART C: EXCESS BREACHES IN FLAGGED FINAL GROUPS (CI > 1.0) & MODERATE SHARE
# ==============================================================================
flagged_groups = part_a_df.loc[part_a_df["ci_entirely_above_1"], "final_group"].tolist()

obs_flagged_total = sum(int(df.loc[df["final_group"] == g, "breached"].sum()) for g in flagged_groups)
exp_flagged_total = sum(expected_by_group[g] for g in flagged_groups)
excess_breaches_point = obs_flagged_total - exp_flagged_total

# Aggregate 2,000 bootstrap draws of (Observed - Expected) summed across all flagged final groups
boot_excess_total = np.zeros(N_BOOT, dtype=float)
for g in flagged_groups:
    boot_excess_total += (boot_obs_by_group[g] - expected_by_group[g])

excess_ci_low = float(np.percentile(boot_excess_total, 2.5))
excess_ci_high = float(np.percentile(boot_excess_total, 97.5))

# Descriptive statistic: Share of Moderate (3 - Moderate) breaches in tickets with 1+ reassignments
mod_df = df[df["priority"] == "3 - Moderate"]
mod_total_breaches = int(mod_df["breached"].sum())
mod_reass_1plus_breaches = int(mod_df.loc[mod_df["reassignment_count"] >= 1, "breached"].sum())
mod_reass_1plus_share_pct = (mod_reass_1plus_breaches / mod_total_breaches) * 100.0

CAVEAT_LABEL = (
    "if these groups matched the peer benchmark for their ticket mix; "
    "association not cause; likely an overestimate because the groups are selected for looking worst"
)

part_c_df = pd.DataFrame([
    {
        "metric": "excess_breaches_in_flagged_final_groups",
        "flagged_groups_count": len(flagged_groups),
        "flagged_final_groups": ", ".join(flagged_groups),
        "observed_breaches": obs_flagged_total,
        "expected_breaches": round(exp_flagged_total, 2),
        "point_estimate": round(excess_breaches_point, 1),
        "ci_low_95": round(excess_ci_low, 1),
        "ci_high_95": round(excess_ci_high, 1),
        "pct_of_all_p3_p4_breaches": round((excess_breaches_point / total_breaches) * 100, 2),
        "caveat_and_scope": CAVEAT_LABEL,
    },
    {
        "metric": "moderate_breaches_with_1plus_reassignments_descriptive",
        "flagged_groups_count": np.nan,
        "flagged_final_groups": "All P3 (3 - Moderate) incidents",
        "observed_breaches": mod_reass_1plus_breaches,
        "expected_breaches": np.nan,
        "point_estimate": round(mod_reass_1plus_share_pct, 2),
        "ci_low_95": np.nan,
        "ci_high_95": np.nan,
        "pct_of_all_p3_p4_breaches": round((mod_reass_1plus_breaches / total_breaches) * 100, 2),
        "caveat_and_scope": "Descriptive statistic only: share (%) of all 3 - Moderate breaches occurring in tickets with 1+ reassignments",
    },
])

print("\n--- Part C: Excess Breaches in Flagged Final Groups & Descriptive Moderate Reassignment Share ---")
print(f"Flagged final groups (95% CI > 1.0): {len(flagged_groups)} groups -> {', '.join(flagged_groups)}")
print(f"Excess breaches (Observed - Expected): {excess_breaches_point:.1f} (95% CI: {excess_ci_low:.1f} to {excess_ci_high:.1f}) | {excess_breaches_point / total_breaches * 100:.2f}% of all P3/P4 breaches")
print(f"Label: {CAVEAT_LABEL}")
print(f"Descriptive Moderate share (1+ reassignments): {mod_reass_1plus_breaches:,} / {mod_total_breaches:,} Moderate breaches ({mod_reass_1plus_share_pct:.2f}%)")

# ==============================================================================
# EXPORT DAY 5 CSVs FOR POWER BI
# ==============================================================================
OUT_DIR = r"C:\Users\user\OneDrive\Documents\Enterprise_ITSM_Incident_Analytics\05_Reports\day5_results"
os.makedirs(OUT_DIR, exist_ok=True)

part_a_df.to_csv(os.path.join(OUT_DIR, "01_final_group_oe_bootstrap_ci.csv"), index=False)
part_b_df.to_csv(os.path.join(OUT_DIR, "02_reassignment_tiers_descriptive_ci.csv"), index=False)
part_c_df.to_csv(os.path.join(OUT_DIR, "03_excess_breaches_and_moderate_share.csv"), index=False)

print(f"\n[Saved] 3 Day 5 CSV reports exported to: {OUT_DIR}")