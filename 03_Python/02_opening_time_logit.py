import os
import psycopg2
import pandas as pd

# 1. PostgreSQL connection settings (update password before running)

DB_CONFIG = {
    "host": os.getenv("PGHOST", "localhost"),
    "port": os.getenv("PGPORT", "5432"),
    "dbname": os.getenv("PGDATABASE", "itsm_sla_analytics"),
    "user": os.getenv("PGUSER", "postgres"),
    "password": os.getenv("PGPASSWORD", ""),
}
# 2. Extract first-event predictors (staging) + final outcome (fact_incidents)
QUERY = """
WITH first_ev AS (
    SELECT DISTINCT ON (number)
           number,
           category AS open_category,
           priority AS open_priority,
           contact_type AS open_contact_type,
           location AS open_location,
           u_symptom AS open_symptom,
           assignment_group AS initial_assignment_group
    FROM staging.incident_events
    ORDER BY number, sys_updated_at, sys_mod_count
)
SELECT a.number,
       a.opened_at,
       a.made_sla,
       a.priority AS final_priority,
       a.category AS final_category,
       a.contact_type AS final_contact_type,
       a.location AS final_location,
       a.u_symptom AS final_symptom,
       f.open_priority,
       f.open_category,
       f.open_contact_type,
       f.open_location,
       f.open_symptom,
       f.initial_assignment_group
FROM first_ev f
JOIN analytics.fact_incidents a USING (number)
WHERE a.in_stable_period = TRUE
  AND a.priority IN ('3 - Moderate', '4 - Low');
"""

with psycopg2.connect(**DB_CONFIG) as conn:
    df = pd.read_sql_query(QUERY, conn)

# 3. Binary outcome from FINAL record: 1 = SLA breached, 0 = SLA met
df["breached"] = (~df["made_sla"]).astype(int)

# 4. Scope, outcome, and first-to-final field change checks
print("=== STEP 1: EXTRACTION & SCOPE VERIFICATION ===")
print(f"Total rows extracted : {len(df):,}")
print(f"Total breaches       : {df['breached'].sum():,} ({df['breached'].mean() * 100:.2f}%)")
print(f"Opened date range    : {df['opened_at'].min()}  to  {df['opened_at'].max()}")

print("\n--- First-Event vs. Final-Record Field Changes ---")
field_pairs = [
    ("category", "open_category", "final_category"),
    ("priority", "open_priority", "final_priority"),
    ("contact_type", "open_contact_type", "final_contact_type"),
    ("location", "open_location", "final_location"),
    ("u_symptom", "open_symptom", "final_symptom"),
]
for label, open_col, final_col in field_pairs:
    changed = (df[open_col].fillna("__NULL__") != df[final_col].fillna("__NULL__")).sum()
    print(f"{label:<15} | Changed: {changed:<5} / {len(df):,} ({changed / len(df) * 100:.2f}%)")

print("\n--- Opening Priority Distribution (Feature) vs. Final Cohort ---")
prio_summary = (
    df.groupby("open_priority", dropna=False, as_index=False)
    .agg(incidents=("number", "count"), breaches=("breached", "sum"))
)
prio_summary["breach_rate_pct"] = (prio_summary["breaches"] / prio_summary["incidents"] * 100).round(2)
print(prio_summary.to_string(index=False))

outside_p3_p4 = (~df["open_priority"].isin(["3 - Moderate", "4 - Low"])).sum()
print(f"\nFirst-event priorities outside P3/P4 (limitation count): {outside_p3_p4}")

print("\n--- Missing (NULL) or '?' Check in First-Event Predictors ---")
predictor_cols = [
    "open_priority",
    "open_category",
    "open_contact_type",
    "open_location",
    "open_symptom",
    "initial_assignment_group",
]
for col in predictor_cols:
    null_cnt = df[col].isna().sum()
    q_cnt = (df[col].astype(str).str.strip() == "?").sum()
    print(f"{col:<25} | NULLs: {null_cnt:<5} | '?': {q_cnt:<5} | Unique raw values: {df[col].nunique(dropna=False)}")

# === STEP 2: TEMPORAL SPLIT & LEAKAGE-FREE FEATURE ENGINEERING ===
df["opened_at"] = pd.to_datetime(df["opened_at"])

# 1. Temporal split: Train = 16 Mar - 30 Apr 2016 | Test = 1 May - 31 May 2016
SPLIT_DATE = pd.Timestamp("2016-05-01 00:00:00")
train_df = df[df["opened_at"] < SPLIT_DATE].copy()
test_df = df[df["opened_at"] >= SPLIT_DATE].copy()

print("\n=== STEP 2: TEMPORAL TRAIN / TEST SPLIT & FEATURE PREP ===")
print(f"Train (16 Mar - 30 Apr): {len(train_df):,} rows | Breaches: {train_df['breached'].sum():,} ({train_df['breached'].mean() * 100:.2f}%)")
print(f"Test  (01 May - 31 May): {len(test_df):,} rows | Breaches: {test_df['breached'].sum():,} ({test_df['breached'].mean() * 100:.2f}%)")
print(f"Total check            : {len(train_df) + len(test_df):,} rows | {train_df['breached'].sum() + test_df['breached'].sum():,} breaches")

# 2. Clock/calendar features known at ticket creation (NO week or date trend)
for part in (train_df, test_df):
    part["open_hour"] = part["opened_at"].dt.hour.astype(str)
    part["open_weekday"] = part["opened_at"].dt.day_name()

# 3. Clean NULLs and pool rare levels (< 50 tickets) using TRAINING counts only
def prepare_features(train_raw, test_raw, min_count=50):
    tr = train_raw.copy()
    te = test_raw.copy()

    cat_cols = [
        "open_priority",
        "open_category",
        "open_contact_type",
        "open_location",
        "open_symptom",
        "initial_assignment_group",
    ]
    pool_cols = [
        "open_category",
        "open_location",
        "open_symptom",
        "initial_assignment_group",
    ]

    for col in cat_cols:
        tr[col] = tr[col].fillna("Unknown").astype(str).str.strip()
        te[col] = te[col].fillna("Unknown").astype(str).str.strip()

    for col in pool_cols:
        counts = tr[col].value_counts()
        keep_levels = set(counts[counts >= min_count].index)
        # Keep 'Unknown' explicit if it appears at least min_count times; otherwise pool into 'Other'
        tr[col] = tr[col].where(tr[col].isin(keep_levels), "Other")
        te[col] = te[col].where(te[col].isin(keep_levels), "Other")

    # Set most frequent training level as reference baseline for each categorical variable
    X_train_list = []
    X_test_list = []
    ref_levels = {}

    for col in cat_cols:
        ref = tr[col].value_counts().idxmax()
        ref_levels[col] = ref
        levels = [ref] + [lvl for lvl in sorted(tr[col].unique()) if lvl != ref]

        tr_cat = pd.Categorical(tr[col], categories=levels)
        te_cat = pd.Categorical(te[col], categories=levels)

        tr_dummies = pd.get_dummies(tr_cat, prefix=col, drop_first=True, dtype=float)
        te_dummies = pd.get_dummies(te_cat, prefix=col, drop_first=True, dtype=float)

        X_train_list.append(tr_dummies)
        X_test_list.append(te_dummies)

    X_train = pd.concat(X_train_list, axis=1)
    X_test = pd.concat(X_test_list, axis=1)
    return X_train, X_test, ref_levels

X_train, X_test, ref_levels = prepare_features(train_df, test_df, min_count=50)

print(f"\nDesign matrix shape (min_count=50) -> X_train: {X_train.shape} | X_test: {X_test.shape}")
print("Reference baselines (dropped level per feature):")
for k, v in ref_levels.items():
    print(f"  {k:<25} -> {v}")

# === STEP 3: FIT LOGISTIC REGRESSION (HC1 ROBUST ERRORS + POOLING FALLBACK) ===
import numpy as np
import statsmodels.api as sm
from statsmodels.tools.sm_exceptions import PerfectSeparationError

y_train = train_df["breached"].values
y_test = test_df["breached"].values

def fit_logit_with_fallback(train_raw, test_raw, y_tr):
    for threshold in (50, 100):
        X_tr, X_te, refs = prepare_features(train_raw, test_raw, min_count=threshold)
        X_tr_const = sm.add_constant(X_tr, has_constant="add")
        X_te_const = sm.add_constant(X_te, has_constant="add")
        try:
            model = sm.Logit(y_tr, X_tr_const)
            res = model.fit(disp=False, maxiter=200, cov_type="HC1")
            converged = bool(res.mle_retvals.get("converged", False))
            max_abs_b = float(np.nanmax(np.abs(res.params)))
            max_se = float(np.nanmax(res.bse))
            if converged and max_abs_b <= 10.0 and max_se <= 10.0:
                return res, X_tr_const, X_te_const, refs, threshold
            print(f"[Info] min_count={threshold} unstable/non-convergent (converged={converged}, max|b|={max_abs_b:.2f}, max_se={max_se:.2f}). Raising threshold...")
        except (PerfectSeparationError, np.linalg.LinAlgError) as err:
            print(f"[Info] min_count={threshold} raised {type(err).__name__}. Raising threshold...")
    raise RuntimeError("Logit failed to converge cleanly even at min_count=100.")

logit_res, X_train_c, X_test_c, ref_levels, used_min_count = fit_logit_with_fallback(
    train_df, test_df, y_train
)

# Build full Odds Ratio table (with HC1 robust CIs and p-values)
conf = logit_res.conf_int(alpha=0.05)
or_df = pd.DataFrame({
    "feature": logit_res.params.index,
    "coef": logit_res.params.values,
    "robust_se": logit_res.bse.values,
    "odds_ratio": np.exp(logit_res.params.values),
    "ci_lower_95": np.exp(conf[0].values),
    "ci_upper_95": np.exp(conf[1].values),
    "p_value": logit_res.pvalues.values,
})

print("\n=== STEP 3: LOGISTIC REGRESSION FIT (HC1 ROBUST ERRORS) ===")
print(f"Pooling threshold used : min_count = {used_min_count}")
print(f"Predictors fitted      : {X_train_c.shape[1] - 1} dummy features (+ intercept)")
print(f"Converged              : {logit_res.mle_retvals.get('converged')} | Pseudo R2 (McFadden): {logit_res.prsquared:.4f}")

# Report ONLY large, statistically significant odds ratios (excluding intercept)
sig_large = or_df[
    (or_df["feature"] != "const")
    & (or_df["p_value"] < 0.05)
    & ((or_df["odds_ratio"] >= 1.50) | (or_df["odds_ratio"] <= 0.67))
].copy()
sig_large["abs_log_or"] = sig_large["coef"].abs()
sig_large = sig_large.sort_values("abs_log_or", ascending=False).drop(columns=["abs_log_or"])

print(f"\n--- Large & Significant Predictors (p < 0.05 and OR >= 1.50 or <= 0.67): {len(sig_large)} features ---")
if len(sig_large) > 0:
    disp_cols = ["feature", "odds_ratio", "ci_lower_95", "ci_upper_95", "p_value"]
    print(sig_large[disp_cols].round({"odds_ratio": 3, "ci_lower_95": 3, "ci_upper_95": 3, "p_value": 4}).to_string(index=False))
else:
    print("None met the OR >= 1.50 / <= 0.67 threshold.")

# === STEP 4: OUT-OF-TIME EVALUATION ON MAY 2016 & CSV EXPORT ===
import os
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss

# 1. Predict probabilities on unseen May 2016 test set
test_df = test_df.copy()
test_df = test_df.reset_index(drop=True)
test_df["pred_prob"] = np.asarray(logit_res.predict(X_test_c))

actual_may_rate = float(y_test.mean())
mean_pred_may_rate = float(test_df["pred_prob"].mean())
calibration_gap_pp = (mean_pred_may_rate - actual_may_rate) * 100.0

model_roc_auc = float(roc_auc_score(y_test, test_df["pred_prob"]))
model_pr_auc = float(average_precision_score(y_test, test_df["pred_prob"]))
model_brier = float(brier_score_loss(y_test, test_df["pred_prob"]))

# 2. Baseline 1: Simple Category-Rate Lookup (fit strictly on March-April training data)
tr_cat = train_df["open_category"].fillna("Unknown").astype(str).str.strip()
te_cat = test_df["open_category"].fillna("Unknown").astype(str).str.strip()
cat_counts = tr_cat.value_counts()
keep_cats = set(cat_counts[cat_counts >= used_min_count].index)

tr_cat_pooled = tr_cat.where(tr_cat.isin(keep_cats), "Other")
te_cat_pooled = te_cat.where(te_cat.isin(keep_cats), "Other")

cat_lookup = (
    pd.DataFrame({"cat": tr_cat_pooled, "breached": y_train})
    .groupby("cat")["breached"]
    .mean()
)
fallback_tr_rate = float(y_train.mean())
test_df["cat_lookup_prob"] = te_cat_pooled.map(cat_lookup).fillna(fallback_tr_rate)

cat_roc_auc = float(roc_auc_score(y_test, test_df["cat_lookup_prob"]))
cat_pr_auc = float(average_precision_score(y_test, test_df["cat_lookup_prob"]))

beats_cat_roc = model_roc_auc > cat_roc_auc
beats_cat_pr = model_pr_auc > cat_pr_auc

print("\n=== STEP 4: OUT-OF-TIME EVALUATION ON MAY 2016 (n = 7,308) ===")
print(f"Actual May breach rate       : {actual_may_rate * 100:.2f}% ({y_test.sum():,} / {len(y_test):,})")
print(f"Mean predicted probability   : {mean_pred_may_rate * 100:.2f}%")
print(f"Calibration gap (Pred - Act) : {calibration_gap_pp:+.2f} percentage points (expected over-prediction from Mar-Apr drift)")
print(f"Brier score                  : {model_brier:.4f}")
print("\n--- Ranking Discrimination vs. Baselines ---")
print(f"Full Logit Model             -> ROC-AUC: {model_roc_auc:.4f} | PR-AUC: {model_pr_auc:.4f}")
print(f"Baseline 1 (Category Lookup) -> ROC-AUC: {cat_roc_auc:.4f} | PR-AUC: {cat_pr_auc:.4f}")
print(f"Baseline 2 (May Breach Rate) -> ROC-AUC: 0.5000 | PR-AUC: {actual_may_rate:.4f}")
print(f"Beats Category Lookup?       -> ROC-AUC: {beats_cat_roc} ({model_roc_auc - cat_roc_auc:+.4f}) | PR-AUC: {beats_cat_pr} ({model_pr_auc - cat_pr_auc:+.4f})")

if model_roc_auc > 0.90:
    print("[WARNING] ROC-AUC > 0.90 — audit predictors immediately for target leakage!")

# 3. Operational Triage Deciles (Decile 1 = Top 10% highest risk)
test_df = test_df.sort_values("pred_prob", ascending=False).reset_index(drop=True)
test_df["risk_decile"] = pd.qcut(test_df.index, q=10, labels=range(1, 11)).astype(int)

decile_df = (
    test_df.groupby("risk_decile", as_index=False)
    .agg(
        tickets=("number", "count"),
        actual_breaches=("breached", "sum"),
        actual_breach_rate=("breached", "mean"),
        mean_pred_prob=("pred_prob", "mean"),
    )
)
total_may_breaches = int(y_test.sum())
decile_df["actual_breach_rate_pct"] = (decile_df["actual_breach_rate"] * 100).round(2)
decile_df["mean_pred_rate_pct"] = (decile_df["mean_pred_prob"] * 100).round(2)
decile_df["share_of_breaches_pct"] = (decile_df["actual_breaches"] / total_may_breaches * 100).round(2)
decile_df["cum_breach_capture_pct"] = decile_df["share_of_breaches_pct"].cumsum().round(2)
decile_df["lift_vs_may_avg"] = (decile_df["actual_breach_rate"] / actual_may_rate).round(2)

print("\n--- May 2016 Risk Deciles (Decile 1 = Highest Predicted Risk) ---")
dec_cols = [
    "risk_decile",
    "tickets",
    "actual_breaches",
    "actual_breach_rate_pct",
    "mean_pred_rate_pct",
    "share_of_breaches_pct",
    "cum_breach_capture_pct",
    "lift_vs_may_avg",
]
print(decile_df[dec_cols].to_string(index=False))

# 4. Export Day 4 CSV deliverables
OUT_DIR = r"C:\Users\user\OneDrive\Documents\Enterprise_ITSM_Incident_Analytics\05_Reports\day4_results"
os.makedirs(OUT_DIR, exist_ok=True)

or_export = or_df.copy()
or_export["is_sig_p05"] = or_export["p_value"] < 0.05
or_export["is_large_or"] = (or_export["odds_ratio"] >= 1.50) | (or_export["odds_ratio"] <= 0.67)
or_export.to_csv(os.path.join(OUT_DIR, "01_logit_odds_ratios.csv"), index=False)

metrics_df = pd.DataFrame([
    {"metric": "train_tickets", "value": len(train_df)},
    {"metric": "train_breach_rate_pct", "value": round(float(y_train.mean() * 100), 2)},
    {"metric": "test_may_tickets", "value": len(test_df)},
    {"metric": "test_may_actual_breach_rate_pct", "value": round(actual_may_rate * 100, 2)},
    {"metric": "test_may_mean_pred_prob_pct", "value": round(mean_pred_may_rate * 100, 2)},
    {"metric": "calibration_gap_pp", "value": round(calibration_gap_pp, 2)},
    {"metric": "pooling_min_count", "value": used_min_count},
    {"metric": "model_roc_auc", "value": round(model_roc_auc, 4)},
    {"metric": "model_pr_auc", "value": round(model_pr_auc, 4)},
    {"metric": "model_brier_score", "value": round(model_brier, 4)},
    {"metric": "baseline_cat_lookup_roc_auc", "value": round(cat_roc_auc, 4)},
    {"metric": "baseline_cat_lookup_pr_auc", "value": round(cat_pr_auc, 4)},
    {"metric": "baseline_may_rate_pr_auc", "value": round(actual_may_rate, 4)},
    {"metric": "beats_category_lookup_roc_auc", "value": int(beats_cat_roc)},
    {"metric": "beats_category_lookup_pr_auc", "value": int(beats_cat_pr)},
])
metrics_df.to_csv(os.path.join(OUT_DIR, "02_may_test_metrics.csv"), index=False)

decile_df.drop(columns=["actual_breach_rate", "mean_pred_prob"]).to_csv(
    os.path.join(OUT_DIR, "03_may_risk_deciles.csv"), index=False
)

print(f"\n[Saved] 3 CSV reports exported to: {OUT_DIR}")