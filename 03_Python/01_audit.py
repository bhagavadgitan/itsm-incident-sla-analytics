"""Incident event-log audit and incident-level reconstruction.

Run from any working directory with:
    python 01_audit.py

The script reads the original event log, rebuilds one final row per incident,
rechecks SLA fields, tests a first-Resolved-event timestamp proxy, reports
right-truncation indicators, assignment-group coverage, and missing-resolution
clustering, then writes the incident-level CSV to the project's 03_Python folder.
"""

from pathlib import Path
import pandas as pd

# Why: Keep all input and output paths explicit so the audit is reproducible.
PROJECT_DIR = Path(
    r"C:\Users\user\OneDrive\Documents\Enterprise_ITSM_Incident_Analytics"
)
RAW_FILE = PROJECT_DIR / "01_Raw_Data" / "incident_event_log.csv"
PYTHON_DIR = PROJECT_DIR / "03_Python"
OUTPUT_FILE = PYTHON_DIR / "incident_audit_output.csv"

# Why: Use the stated source timestamp format rather than ambiguous day-first parsing.
DATE_FORMAT = "%d/%m/%Y %H:%M"

# Why: Define a transparent rule for deciding whether the event timestamp is a
# sufficiently close proxy for the recorded resolved_at timestamp.
PROXY_TOLERANCE_MINUTES = 1
PROXY_MIN_MATCH_RATE = 0.95
PROXY_MAX_MEDIAN_ABS_DIFF_MINUTES = 1.0


def parse_timestamp(series: pd.Series) -> pd.Series:
    """Parse source timestamps using the documented day/month/year format."""
    cleaned = series.replace("?", pd.NA)
    return pd.to_datetime(cleaned, format=DATE_FORMAT, errors="coerce")


def print_section(title: str) -> None:
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)


# Why: Stop early with a clear message if the expected source file is not present.
if not RAW_FILE.exists():
    raise FileNotFoundError(
        f"Source CSV not found: {RAW_FILE}\n"
        "Check PROJECT_DIR and RAW_FILE at the top of this script."
    )

# Why: Create the destination folder so the output is written to the project,
# not to whichever directory happens to be the current Python working directory.
PYTHON_DIR.mkdir(parents=True, exist_ok=True)

# Why: Load the complete event-level dataset before reconstructing incidents.
df = pd.read_csv(RAW_FILE, low_memory=False)
print_section("SOURCE DATA")
print(f"Input file: {RAW_FILE}")
print(f"Event rows and columns: {df.shape}")

required_columns = {
    "number", "incident_state", "sys_updated_at", "sys_mod_count",
    "made_sla", "opened_at", "resolved_at", "closed_at",
    "priority", "impact", "urgency", "category",
    "assignment_group", "location",
}
missing_columns = sorted(required_columns.difference(df.columns))
if missing_columns:
    raise KeyError(f"Required columns missing from source CSV: {missing_columns}")

# Why: Parse event timestamps explicitly and report any source values that did
# not match the expected format.
df["sys_updated_at_parsed"] = parse_timestamp(df["sys_updated_at"])
failed_event_dates = int(
    (df["sys_updated_at"].notna() & df["sys_updated_at"].ne("?") &
     df["sys_updated_at_parsed"].isna()).sum()
)
print(f"Unparsed sys_updated_at values: {failed_event_dates}")

# Why: Sort each incident chronologically, using sys_mod_count as the tie-breaker,
# then retain its final event row.
df["_sys_mod_count_num"] = pd.to_numeric(df["sys_mod_count"], errors="coerce")
df_ordered = df.sort_values(
    ["number", "sys_updated_at_parsed", "_sys_mod_count_num"],
    kind="mergesort",
)
final_records = (
    df_ordered.groupby("number", sort=False, as_index=False)
    .tail(1)
    .copy()
    .reset_index(drop=True)
)

# Why: Parse incident-level timestamps with the same explicit source format.
for column in ["opened_at", "resolved_at", "closed_at"]:
    final_records[f"{column}_parsed"] = parse_timestamp(final_records[column])

# Why: Confirm the final-record reconstruction has one row per unique incident.
print_section("FINAL INCIDENT SNAPSHOT VALIDATION")
print(f"Final dataset shape before added audit fields: {final_records.shape}")
print(f"Unique incident IDs: {final_records['number'].nunique()}")
print(f"Duplicate incident IDs: {final_records['number'].duplicated().sum()}")
print("Final incident states:")
print(final_records["incident_state"].value_counts(dropna=False).to_string())

# Why: Quantify which final states differ from the older sys_mod_count-only
# reconstruction, so the timestamp-plus-modification-count tie-break is visible.
final_by_mod_only = (
    df.sort_values(["number", "_sys_mod_count_num"], kind="mergesort")
    .groupby("number", sort=False)
    .tail(1)[["number", "incident_state"]]
    .rename(columns={"incident_state": "state_mod_count_only"})
)
reconstruction_comparison = final_records[["number", "incident_state"]].merge(
    final_by_mod_only, on="number", how="inner"
)
state_differences = reconstruction_comparison.loc[
    reconstruction_comparison["incident_state"].ne(
        reconstruction_comparison["state_mod_count_only"]
    )
]
print(
    "Incidents where timestamp + sys_mod_count differs from sys_mod_count-only: "
    f"{len(state_differences)}"
)
if not state_differences.empty:
    print("Different final-state combinations:")
    print(
        pd.crosstab(
            state_differences["incident_state"],
            state_differences["state_mod_count_only"],
            dropna=False,
        ).to_string()
    )

# ---------------------------------------------------------------------------
# 1. made_sla: rerun on the corrected final incident snapshots.
# ---------------------------------------------------------------------------
print_section("1. made_sla — CORRECTED INCIDENT-LEVEL RESULTS")
print("Incident counts by final made_sla value:")
print(final_records["made_sla"].value_counts(dropna=False).to_string())

# Why: Compare observed resolution-time medians for True and False, using only
# records with an actually recorded resolved_at timestamp at this stage.
final_records["resolution_hours_observed"] = (
    final_records["resolved_at_parsed"] - final_records["opened_at_parsed"]
).dt.total_seconds() / 3600
print("\nObserved resolution hours by made_sla:")
print(
    final_records.groupby("made_sla", dropna=False)["resolution_hours_observed"]
    .agg(["count", "median", "mean"])
    .to_string()
)

# Why: Compare priority mix and the False rate within each priority on the
# corrected final incident-level records.
sla_priority = final_records.groupby("priority", dropna=False).agg(
    incidents=("number", "nunique"),
    made_sla_true=("made_sla", lambda values: values.eq(True).sum()),
    made_sla_false=("made_sla", lambda values: values.eq(False).sum()),
)
sla_priority["false_rate_pct"] = (
    sla_priority["made_sla_false"] / sla_priority["incidents"] * 100
)
print("\nPriority × made_sla counts and False rate (all incidents):")
print(sla_priority.to_string())
print(
    "\nOverall incident-level made_sla=False rate: "
    f"{final_records['made_sla'].eq(False).mean() * 100:.2f}% "
    "(incident-level denominator; not event-row-level)"
)

# Why: Show the joint priority/SLA median table, not just the overall medians.
print("\nObserved resolution hours by priority × made_sla:")
print(
    final_records.groupby(["priority", "made_sla"], dropna=False)[
        "resolution_hours_observed"
    ].agg(["count", "median", "mean"]).to_string()
)

# Why: Determine whether made_sla changes between events in the same incident,
# and show the first-to-final value transition counts.
ordered_sla = df_ordered.groupby("number", sort=False).agg(
    first_made_sla=("made_sla", "first"),
    final_made_sla=("made_sla", "last"),
    distinct_made_sla_values=("made_sla", "nunique"),
)
print("\nIncidents with more than one made_sla value:")
print(int(ordered_sla["distinct_made_sla_values"].gt(1).sum()))
print("First-to-final made_sla transitions:")
print(pd.crosstab(
    ordered_sla["first_made_sla"], ordered_sla["final_made_sla"], dropna=False
).to_string())

# ---------------------------------------------------------------------------
# 2. Right-truncation indicators.
# ---------------------------------------------------------------------------
print_section("2. OPENED_AT COVERAGE AND RIGHT-TRUNCATION INDICATORS")
opened = final_records["opened_at_parsed"]
print(f"Earliest opened_at: {opened.min()}")
print(f"Latest opened_at:   {opened.max()}")
print(f"Latest event timestamp in source: {df['sys_updated_at_parsed'].max()}")
print("Monthly incident counts by opened_at:")
monthly_counts = (
    final_records.dropna(subset=["opened_at_parsed"])
    .assign(open_month=lambda data: data["opened_at_parsed"].dt.to_period("M"))
    .groupby("open_month")["number"]
    .nunique()
)
print(monthly_counts.to_string())

# Why: Check whether incidents near the end of the observed event window are
# still non-closed or lack a closure timestamp in the reconstructed snapshot.
observation_end = df["sys_updated_at_parsed"].max()
late_window_start = observation_end - pd.Timedelta(days=30)
final_records["closed_at_parsed"] = parse_timestamp(final_records["closed_at"])
late_window = final_records.loc[final_records["opened_at_parsed"] >= late_window_start]
print(f"\nLast-30-day window starts: {late_window_start}")
print(f"Incidents opened in last 30 days: {late_window['number'].nunique()}")
print(
    "Last-30-day incidents without closed_at: "
    f"{late_window['closed_at_parsed'].isna().sum()}"
)
print(
    "Last-30-day incidents not in Closed state: "
    f"{(~late_window['incident_state'].eq('Closed')).sum()}"
)
print(
    "All final incidents without closed_at: "
    f"{final_records['closed_at_parsed'].isna().sum()}"
)
print(
    "All final incidents not in Closed state: "
    f"{(~final_records['incident_state'].eq('Closed')).sum()}"
)
print(
    "Note: these are indicators within the supplied event log; they cannot reveal "
    "incidents omitted entirely after the observation window."
)

# ---------------------------------------------------------------------------
# 3. Assignment group, location, and groups touched.
# ---------------------------------------------------------------------------
print_section("3. ASSIGNMENT_GROUP, LOCATION, AND GROUPS TOUCHED")
for column in ["assignment_group", "location"]:
    masked = final_records[column].isna() | final_records[column].astype("string").eq("?")
    print(f"{column} masked: {int(masked.sum())} / {len(final_records)} "
          f"({masked.mean() * 100:.2f}%)")

# Why: Exclude '?' and null placeholders when counting real assignment groups
# and determining which groups have enough incidents for a reasonably sized comparison.
valid_group = final_records["assignment_group"].notna() & final_records[
    "assignment_group"
].astype("string").ne("?")
group_counts = (
    final_records.loc[valid_group]
    .groupby("assignment_group")["number"]
    .nunique()
    .sort_values(ascending=False)
)
print(f"\nNumber of named final assignment groups: {group_counts.size}")
print(f"Named groups with at least 100 incidents: {int(group_counts.ge(100).sum())}")
print("Final assignment-group counts (top 15; use this as a FINAL-group Pareto):")
print(group_counts.head(15).to_string())

# Why: Count distinct known assignment groups touched across the full event history;
# this is different from the final assignment group and is not a causal attribution.
clean_event_groups = df["assignment_group"].mask(
    df["assignment_group"].isna() | df["assignment_group"].astype("string").eq("?")
)
groups_touched = clean_event_groups.groupby(df["number"]).nunique().rename(
    "distinct_assignment_groups_touched"
)
final_records = final_records.merge(
    groups_touched,
    left_on="number",
    right_index=True,
    how="left",
)
final_records["distinct_assignment_groups_touched"] = (
    final_records["distinct_assignment_groups_touched"].fillna(0).astype(int)
)
print("\nDistinct assignment groups touched per incident:")
print(final_records["distinct_assignment_groups_touched"].describe().to_string())

# Why: Show the actual event sequence for the cited example so that the group
# movement can be inspected rather than attributing the incident to its final group.
example_id = "INC0019396"
example_columns = [
    "number", "sys_updated_at", "incident_state", "assignment_group", "sys_mod_count"
]
print(f"\nAssignment-group event history for {example_id}:")
example_history = (
    df.loc[
        df["number"].eq(example_id),
        example_columns + ["sys_updated_at_parsed", "_sys_mod_count_num"],
    ]
    .sort_values(["sys_updated_at_parsed", "_sys_mod_count_num"], kind="mergesort")
)
print(example_history[example_columns].to_string(index=False))

# ---------------------------------------------------------------------------
# 4. Test the first Resolved event timestamp as a resolved_at proxy.
# ---------------------------------------------------------------------------
print_section("4. FIRST RESOLVED EVENT — PROXY VALIDATION")
resolved_events = df.loc[
    df["incident_state"].eq("Resolved"),
    ["number", "sys_updated_at_parsed", "_sys_mod_count_num"],
].sort_values(
    ["number", "sys_updated_at_parsed", "_sys_mod_count_num"],
    kind="mergesort",
)
first_resolved = (
    resolved_events.drop_duplicates("number", keep="first")
    .rename(columns={"sys_updated_at_parsed": "first_resolved_event_at"})
    [["number", "first_resolved_event_at"]]
)
final_records = final_records.merge(first_resolved, on="number", how="left")

known_resolved = final_records["resolved_at_parsed"].notna()
# Why: Preserve which incidents originally lacked resolved_at, even if a validated
# event timestamp is later used to populate the parsed timestamp.
final_records["resolved_at_was_missing"] = ~known_resolved
proxy_available_known = known_resolved & final_records["first_resolved_event_at"].notna()
proxy_missing_known = known_resolved & final_records["first_resolved_event_at"].isna()
print(f"Incidents with recorded resolved_at: {int(known_resolved.sum())}")
print(
    "Known resolved_at cases with a first Resolved event: "
    f"{int(proxy_available_known.sum())}"
)
print(
    "Known resolved_at cases without a first Resolved event: "
    f"{int(proxy_missing_known.sum())}"
)

# Why: Compare proxy timestamps with recorded resolved_at values on the known cases.
proxy_diff_minutes = (
    final_records.loc[proxy_available_known, "first_resolved_event_at"]
    - final_records.loc[proxy_available_known, "resolved_at_parsed"]
).abs().dt.total_seconds() / 60
if not proxy_diff_minutes.empty:
    within_tolerance_rate = float(
        proxy_diff_minutes.le(PROXY_TOLERANCE_MINUTES).mean()
    )
    median_abs_diff = float(proxy_diff_minutes.median())
    p90_abs_diff = float(proxy_diff_minutes.quantile(0.90))
    exact_match_rate = float(proxy_diff_minutes.eq(0).mean())
    print(f"Exact timestamp match rate: {exact_match_rate * 100:.2f}%")
    print(
        f"Within {PROXY_TOLERANCE_MINUTES} minute(s): "
        f"{within_tolerance_rate * 100:.2f}%"
    )
    print(f"Median absolute difference: {median_abs_diff:.2f} minute(s)")
    print(f"90th percentile absolute difference: {p90_abs_diff:.2f} minute(s)")
else:
    within_tolerance_rate = 0.0
    median_abs_diff = float("inf")
    print("No comparable known cases were found; proxy validation is not possible.")

# Why: Backfill only if the proxy passes the explicit validation thresholds above.
proxy_validated = (
    not proxy_diff_minutes.empty
    and within_tolerance_rate >= PROXY_MIN_MATCH_RATE
    and median_abs_diff <= PROXY_MAX_MEDIAN_ABS_DIFF_MINUTES
)
final_records["resolved_at_imputed"] = False
final_records["resolved_at_source"] = "recorded"
final_records.loc[final_records["resolved_at_parsed"].isna(), "resolved_at_source"] = "missing"
missing_resolved = final_records["resolved_at_parsed"].isna()
proxy_fill_mask = missing_resolved & final_records["first_resolved_event_at"].notna()
print(
    "Originally missing resolved_at cases with a first Resolved event: "
    f"{int(proxy_fill_mask.sum())} / {int(missing_resolved.sum())}"
)

if proxy_validated:
    final_records.loc[proxy_fill_mask, "resolved_at_parsed"] = final_records.loc[
        proxy_fill_mask, "first_resolved_event_at"
    ]
    final_records.loc[proxy_fill_mask, "resolved_at_imputed"] = True
    final_records.loc[
        proxy_fill_mask, "resolved_at_source"
    ] = "first_resolved_event_proxy"
    print(
        "\nProxy passed validation. Backfilled cases: "
        f"{int(proxy_fill_mask.sum())}"
    )
else:
    print(
        "\nProxy did not pass the configured validation thresholds. "
        "No resolved_at values were backfilled."
    )
    print(
        "Review the comparison above before changing PROXY_MIN_MATCH_RATE or "
        "PROXY_MAX_MEDIAN_ABS_DIFF_MINUTES."
    )

print(
    "Missing resolved_at remaining after the conditional backfill: "
    f"{int(final_records['resolved_at_parsed'].isna().sum())}"
)

# Why: Recalculate resolution duration after any validated proxy backfill.
final_records["resolution_hours"] = (
    final_records["resolved_at_parsed"] - final_records["opened_at_parsed"]
).dt.total_seconds() / 3600
print("\nResolution hours by priority after conditional backfill:")
print(
    final_records.groupby("priority")["resolution_hours"]
    .agg(["count", "median", "mean"])
    .to_string()
)

# Why: Locate the remaining missing resolution timestamps by final assignment group
# and priority, so missingness clusters can be reported directly.
missing_by_group = final_records.groupby("assignment_group", dropna=False).agg(
    incidents=("number", "nunique"),
    originally_missing_resolved_at=("resolved_at_was_missing", "sum"),
)
missing_by_group["original_missing_pct"] = (
    missing_by_group["originally_missing_resolved_at"]
    / missing_by_group["incidents"] * 100
)
print("\nOriginally missing resolved_at by FINAL assignment group:")
print(
    missing_by_group.loc[missing_by_group["originally_missing_resolved_at"].gt(0)]
    .sort_values("originally_missing_resolved_at", ascending=False)
    .to_string()
)
print("\nOriginally missing resolved_at by priority:")
missing_by_priority = final_records.groupby("priority").agg(
    incidents=("number", "nunique"),
    originally_missing_resolved_at=("resolved_at_was_missing", "sum"),
)
missing_by_priority["original_missing_pct"] = (
    missing_by_priority["originally_missing_resolved_at"]
    / missing_by_priority["incidents"] * 100
)
print(missing_by_priority.to_string())

# ---------------------------------------------------------------------------
# 5. Priority ceiling-effect context and 6. reproducible final save.
# ---------------------------------------------------------------------------
print_section("5. PRIORITY, IMPACT, URGENCY, AND CATEGORY DISTRIBUTIONS")
for column in ["priority", "impact", "urgency", "category"]:
    print(f"\n{column} distribution:")
    print(final_records[column].value_counts(dropna=False).to_string())

# Why: Compare incident-level made_sla=False rates and resolution medians based on
# recorded or validated-proxy timestamps across priority, impact, urgency, and
# category. Interpret False as a breach only after field polarity is confirmed.
resolved_subset = final_records.loc[final_records["resolved_at_parsed"].notna()]
for column in ["priority", "impact", "urgency", "category"]:
    stratified = resolved_subset.groupby(column, dropna=False).agg(
        resolved_incidents=("number", "nunique"),
        made_sla_false=("made_sla", lambda values: values.eq(False).sum()),
        median_resolution_hours=("resolution_hours", "median"),
    )
    stratified["made_sla_false_rate_pct"] = (
        stratified["made_sla_false"] / stratified["resolved_incidents"] * 100
    )
    print(f"\nResolved-incident SLA indicator by {column}:")
    print(stratified.to_string())

# Why: Keep the final group field explicitly named so downstream Pareto analysis
# is described as a distribution by FINAL assignment group, not as root cause.
final_records["final_assignment_group"] = final_records["assignment_group"]

# Why: Remove only the private numeric sorting helper before exporting.
final_records = final_records.drop(
    columns=[column for column in ["_sys_mod_count_num"] if column in final_records.columns],
    errors="ignore",
)

# Why: Write the output to the project folder using an absolute path.
final_records.to_csv(OUTPUT_FILE, index=False)

print_section("AUDIT OUTPUT SAVED")
print(f"Output file: {OUTPUT_FILE}")
print(f"Output shape: {final_records.shape}")
print(f"Unique incidents: {final_records['number'].nunique()}")
print(f"Duplicate incident IDs: {final_records['number'].duplicated().sum()}")
print(
    "Negative resolution durations: "
    f"{int(final_records['resolution_hours'].lt(0).sum())}"
)
print(
    "Resolution durations over 30 days: "
    f"{int(final_records['resolution_hours'].gt(720).sum())}"
)
print(f"Proxy validated and backfill enabled: {proxy_validated}")
print(f"Rows backfilled: {int(final_records['resolved_at_imputed'].sum())}")
