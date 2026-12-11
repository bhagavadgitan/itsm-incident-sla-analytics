# Enterprise ITSM Incident Analytics: SLA Performance & Improvement Opportunities

An end-to-end analysis of **where service-level agreements (SLAs) are missed, what goes with those misses, and where ticket time is lost**, built on a public ServiceNow incident log with PostgreSQL, Python and Power BI.

> **Scope note:** this project uses a public, anonymised **IT service-management** dataset. It is **not** Tata Communications data and **not** telecom network data. The methods are framed for enterprise service assurance, but nothing here claims to describe any telecom operator.

---

## Table of contents

1. [Key findings](#1-key-findings)
2. [Business problem and objectives](#2-business-problem-and-objectives)
3. [Data source](#3-data-source)
4. [Relevance to enterprise telecom service operations](#4-relevance-to-enterprise-telecom-service-operations)
5. [Approach](#5-approach)
6. [Key methodological decisions](#6-key-methodological-decisions)
7. [Detailed results](#7-detailed-results)
8. [Dashboard](#8-dashboard)
9. [Recommendations](#9-recommendations)
10. [Limitations](#10-limitations)
11. [Repository structure](#11-repository-structure)
12. [How to reproduce](#12-how-to-reproduce)
13. [Tools and skills demonstrated](#13-tools-and-skills-demonstrated)
14. [Possible extensions](#14-possible-extensions)
15. [License, acknowledgements and contact](#15-license-acknowledgements-and-contact)

---

## 1. Key findings

Analysis window: incidents opened **16 Mar to 31 May 2016** (19,872 incidents). Modelling and group comparisons use the **19,340 Moderate and Low priority (P3/P4)** incidents in that window.

| # | Finding | Evidence |
|---|---|---|
| 1 | **About 1 in 4 incidents missed its SLA.** | 26.13% of 19,872 incidents (5,193 breaches); 24.13% for P3/P4 |
| 2 | **Critical and High incidents almost always miss.** | P1 98.17% (218 incidents), P2 99.36% (314 incidents): 2.7% of volume, about 10% of breaches |
| 3 | **Misses are spread widely, not concentrated in a few teams.** | Top 5 final groups hold 35.9% of P3/P4 breaches; 31 groups are needed to reach 79.8% |
| 4 | **14 final groups end up with more breaches than their ticket mix predicts.** | Bootstrap 95% CI of observed/expected ratio entirely above 1.0; about 463 excess breaches (95% CI 406 to 521; 9.9% of P3/P4 breaches), likely an over-estimate |
| 5 | **Some problem categories miss far more than others.** | Categories 46, 53, 26 and 42 hold 46% of P3/P4 breaches; Category 34 has the highest reliable rate (62.0%) |
| 6 | **Incidents passed between teams miss more** (descriptive only). | Breach rate rises from 11.8% (no reassignment) to 73.8% (4+); long tickets also get reassigned more |
| 7 | **Time is lost at several stages, not one.** | For breached tickets: 32.5% in Active, 30.7% waiting in New, 25.7% awaiting user information, 9.7% awaiting vendor |
| 8 | **Opening-time attributes flag about half the risk early.** | Out-of-time test on May 2016: ROC-AUC 0.766; top 20% of tickets by predicted risk hold 46.1% of May breaches |
| 9 | **The SLA flag behaved inconsistently before 16 Mar 2016**, so those 4,772 incidents are reported separately. | Incidents resolved within 1 hour were marked breached 62.6% of the time before 16 Mar versus 1.3% after |

**In one sentence:** SLA misses in this operation are widespread rather than driven by a few teams, and they go with urgent priority, certain problem categories and handoffs between teams; opening details can flag about half the risk early, but most of the outcome is decided after a ticket is opened.

---

## 2. Business problem and objectives

**Situation.** A service organisation receives thousands of incident tickets. Some are resolved quickly; others take long, get passed between teams, or miss their SLA. Counting tickets does not show where to intervene.

**Central question.** *Which factors are associated with SLA failures, where do the breaches concentrate, and where is time lost?*

| Objective | Question answered |
|---|---|
| Measure SLA performance | How often are SLAs missed, and how does this vary by priority, category, team and time? |
| Find where breaches concentrate | Are misses driven by a few teams or spread widely? |
| Compare teams fairly | Which final groups miss more than their ticket mix would predict? |
| Test early-warning potential | What is known at ticket opening that is associated with a later breach? |
| Locate lost time | In which workflow states do breached tickets spend their time? |
| Report honestly | What can and cannot be concluded from this data? |

---

## 3. Data source

| Item | Detail |
|---|---|
| Dataset | **Incident Management Process Enriched Event Log** (UCI Machine Learning Repository, dataset 498) |
| Link | https://archive.ics.uci.edu/dataset/498/incident+management+process+enriched+event+log |
| Origin | Audit-system log of a ServiceNow instance used by an IT company, enriched with data from a relational database, anonymised |
| Size | 141,712 event rows, 36 attributes, **24,918 unique incidents** |
| Coverage | Incidents opened 29 Feb 2016 to 16 Feb 2017; 98.9% (24,644) opened by 31 May 2016 |
| License | CC BY 4.0 |
| Format | CSV, one row per **event** (an update to an incident), not one row per incident |

**Important properties of the data**

- It is an **event log**: each incident appears in several rows as its state changes, so counting rows would count incidents repeatedly.
- Free-text fields are removed. Unknown values are stored as `?`.
- There are **no SLA targets, no costs or penalties, no customer identifiers** and no confirmed network-restoration times.
- Several administrative fields are almost entirely blank (for example `cmdb_ci` is 99.8% unknown), so asset-recurrence analysis was dropped.
- The dataset was designed for process mining and completion-time prediction, not for management reporting. The conclusions here are bounded accordingly.

*Please see the dataset page for the original donor citation.*

---

## 4. Relevance to enterprise telecom service operations

The data is generic IT service management, but the questions are the same ones asked in B2B service assurance. The mapping below is conceptual and every item is a **proxy**.

| In this dataset | Telecom equivalent | Status |
|---|---|---|
| Incident | Network trouble ticket | Conceptual mapping |
| `opened_at` to `resolved_at` | Fault report to resolution (MTTR proxy) | Not confirmed service restoration time |
| `made_sla` | Contractual SLA achievement | Proxy; targets are hidden |
| Final assignment group | NOC or support team | Final group, not root cause |
| Reassignment count | Handoffs between support tiers | Descriptive only |
| Reopen count | Rejected resolutions or rework | Not a true first-time-fix rate |

---

## 5. Approach

```
Raw event log (CSV, 141,712 rows)
      |
      v
Python audit            -> understand grain, quality, SLA field, scope
      |
      v
PostgreSQL              -> raw  ->  staging  ->  analytics.fact_incidents (one row per incident)
      |
      v
SQL analysis            -> SLA rates, priority, category, groups, fair comparison, handoffs, time in state
      |
      v
Python modelling        -> opening-time logistic regression, out-of-time test, bootstrap intervals
      |
      v
Power BI + this report  -> findings, limits, recommendations
```

| Stage | What was done | Main output |
|---|---|---|
| 1. Audit (Python) | Profiled the file, rebuilt one record per incident, tested the SLA field, quantified missing values | Audit script and note; scope and feasibility decisions |
| 2. Database (PostgreSQL) | Built raw, staging and analytics layers with rerunnable scripts; reconciled to the audit | `analytics.fact_incidents`, 13 reconciliation checks passing |
| 3. Measurement (SQL) | SLA rates overall, weekly, by priority, category, final group; fair group comparison; handoff patterns | Result tables for the dashboard |
| 4. Modelling (Python) | Logistic regression using only opening-time information; temporal train/test split | Odds ratios, May test metrics, risk deciles |
| 5. Uncertainty and impact (Python) | Bootstrap confidence intervals; excess-breach estimate | Flagged groups with intervals |
| 6. Time in state (SQL) | Time each incident spent in each workflow state before first resolution | Where breached tickets spend time |
| 7. Reporting | Dashboard and documentation | This repository |

---

## 6. Key methodological decisions

These decisions come from the audit and shape every result. They are listed here because a reader needs them to judge the numbers.

**1. One row per incident.** The final record of each incident is the row with the latest `sys_updated_at`, with ties broken by `sys_mod_count`. Counting event rows instead would put the breach rate near 6.5% rather than the incident-level 36.6% (whole file).

**2. Interpreting `made_sla`.** The dataset documentation describes the field as showing whether the incident "exceeded" the target SLA. The data contradicts a literal reading: 24,917 of 24,918 incidents are `True` at their first record, the value changes to `False` at closure for about 9,100 incidents, and `True` incidents resolve in a median of about 0.7 hours versus about 207 hours for `False`. This project therefore treats **`True` as SLA met and `False` as SLA breached**. This is an inference from the data, not a documented fact.

**3. An anomalous opening period.** Before 16 Mar 2016 the flag behaved inconsistently: incidents resolved within 1 hour were marked breached 62.6% of the time, against 1.3% from 16 Mar onward, and the daily breach rate sat at 95 to 100% for ten days before dropping in one day. The cause is unknown. The 4,772 incidents opened 29 Feb to 15 Mar (80.20% breach rate) are reported separately and excluded from the main analysis.

**4. Missing resolution times.** 1,556 incidents had no `resolved_at`. For 1,543 of them the time of the first `Resolved` event was used instead (it matched the recorded value exactly in 97.6% of known cases, median difference 0 minutes). Each is flagged (`resolved_at_imputed`); 13 remain missing. Results are checked with and without the backfill.

**5. No target leakage.** An SLA breach is judged on elapsed time, so resolution duration cannot explain a breach. Duration, closure time, reassignment and reopen counts, and the final assignment group are **excluded from the model**. All model features come from each incident's **first event**; the outcome comes from the final record. Fields that changed after opening were checked (symptom 5.4%, category 2.7%, priority 0.24%, location 0.22%, contact type 0%).

**6. Fair team comparison.** A team that handles harder ticket types will miss more for that reason. Each group's observed breaches are compared with the number expected from its category mix, using category breach rates from all groups **except Group 70** (which handles 43% of tickets at a 9% breach rate and would otherwise distort the benchmark).

**7. Honest evaluation.** The model is trained on 16 Mar to 30 Apr and tested on May 2016 (never random splits), compared with a simple category-rate lookup, and judged mainly on ranking. Calendar features were removed after a check showed they added almost nothing.

---

## 7. Detailed results

### 7.1 SLA performance by priority (16 Mar to 31 May 2016)

| Priority | Incidents | Breaches | Breach rate |
|---|---|---|---|
| 1 - Critical | 218 | 214 | 98.17% |
| 2 - High | 314 | 312 | 99.36% |
| 3 - Moderate | 18,853 | 4,648 | 24.65% |
| 4 - Low | 487 | 19 | 3.90% |
| **All** | **19,872** | **5,193** | **26.13%** |

P1 and P2 sit at a ceiling, so they are reported descriptively. The breach rate also fell over the period, from about 40% in late March to roughly 18 to 34% (mostly 20 to 25%) from April.

### 7.2 Problem categories (P3/P4)

| Category | Incidents | Breaches | Breach rate |
|---|---|---|---|
| Category 46 | 1,938 | 766 | 39.5% |
| Category 53 | 2,056 | 558 | 27.1% |
| Category 26 | 2,732 | 496 | 18.2% |
| Category 42 | 3,104 | 339 | 10.9% |
| Category 34 | 405 | 251 | 62.0% |

The first four hold the most breaches by volume; Category 34 has the highest rate among categories with a meaningful number of incidents. Category definitions are anonymised.

### 7.3 Final assignment groups

- No strong concentration: the top five groups hold 35.9% of P3/P4 breaches.
- Group 70 has the most breaches only because it handles 8,271 tickets (43%); its breach rate is 9.0%.
- After adjusting for category mix, **14 final groups** have an observed/expected ratio whose 95% bootstrap interval lies entirely above 1.0. Their combined excess is about **463 breaches** (95% CI 406 to 521), described as an **upper-end estimate** because the groups were selected for looking worst.
- "Final group" is where the ticket ended, **not** where the delay started.

### 7.4 Handoffs (P3, descriptive only)

| Reassignments | Incidents | Breach rate |
|---|---|---|
| 0 | 10,870 | 11.8% |
| 1 | 4,580 | 30.3% |
| 2 to 3 | 2,384 | 51.6% |
| 4+ | 1,019 | 73.8% |

72.5% of Moderate-priority breaches (3,369 of 4,648) occurred in tickets reassigned at least once. These counts accumulate as a ticket drags on, so the pattern may reflect duration rather than cause.

### 7.5 Opening-time risk model (out-of-time test, May 2016)

Logistic regression (`statsmodels`, HC1 robust errors) on first-event attributes: priority, category, contact type, location, symptom and initial assignment group.

| Metric | Model | Category-rate lookup | May base rate |
|---|---|---|---|
| ROC-AUC | **0.766** | 0.698 | 0.500 |
| PR-AUC | **0.453** | 0.336 | 0.204 |

- Trained on 12,032 tickets (26.4% breach); tested on 7,308 tickets (20.4% breach).
- **Top 20% of tickets by predicted risk:** 46.0% breach rate, holding 687 of 1,491 May breaches (46.1%). **Bottom 20%:** 38 breaches (2.6%).
- Pseudo R² is 0.17, so most of the outcome is decided after opening.
- Predicted probabilities over-estimate May (mean 25.9% versus 20.4% actual) because breach rates fell between March-April and May. **Use the scores for ranking, not as literal probabilities.**
- Odds ratios are measured against reference levels (for example Group 70, the lowest-breach large group) and overlap across features, so single odds ratios should not be over-read.

### 7.6 Where the time goes (time in state, up to first resolution, P3/P4)

17,586 incidents with measurable time before resolution. Hours are calendar hours.

| State | Share of breached tickets' time | Avg. hours per breached ticket entering | Avg. hours per met ticket entering |
|---|---|---|---|
| Active | 32.5% | 263 | 9 |
| New (waiting to be picked up) | 30.7% | 202 | 11 |
| Awaiting User Info | 25.7% | 284 | 29 |
| Awaiting Vendor | 9.7% | 1,260 | 38 |

No single state dominates. Breached tickets are longer in every state by definition, so the **mix** is the informative part. Only 192 breached tickets (4%) entered Awaiting Vendor, but they averaged about 52 days. Many ticketing systems pause the SLA clock while waiting on a user or vendor; that rule is not visible here, so these hours describe where time went, not what the SLA counted.

---

## 8. Dashboard

`04_PowerBI/ITSM_SLA_Executive_Dashboard.pbix` has three pages:

1. **Executive Overview:** key rates, weekly trend, breach rate by priority, scope and data-hygiene note.
2. **Operational Bottlenecks:** observed/expected ratio for the flagged final groups, breach rate by reassignment tier, excess-breach estimate.
3. **Early-Warning Triage Model:** May test metrics and risk-decile capture.

*TODO: add screenshots here (for example `docs/img/page1.png`).*

---

## 9. Recommendations

Each recommendation follows **finding, evidence, action, owner**, and is an association-based suggestion to investigate, not a proven fix.

| Finding | Evidence | Suggested action | Owner (role) |
|---|---|---|---|
| Critical and High tickets almost never meet SLA | 98.2% and 99.4% breach | Check whether the targets are realistic and review escalation | Service Operations Manager |
| Misses are broad, not concentrated | Top 5 groups hold 36% of breaches | Pursue general handling improvements, not only a few teams | Incident Management Lead |
| 14 groups exceed expected breaches | About 463 excess (likely over-estimate) | Review handling in the flagged groups | Group managers |
| Some categories miss far more | Categories 46, 53, 26, 42 by volume; 34 by rate | Review targets and resourcing for those categories | Service owners |
| Tickets miss more as handoffs increase | 11.8% to 73.8% | Review routing and first-time assignment | Service Desk Lead |
| A third of breached time is spent before work starts | About 8 days in New for breached tickets | Review triage and first-response speed | Service Desk Lead |
| A small vendor tail is very long | 192 tickets, about 52 days each | Escalate vendor tickets past a set age | Vendor Manager |
| The SLA flag was unreliable before 16 Mar | 62.6% versus 1.3% | Check how SLA status is recorded | Platform administrator |

---

## 10. Limitations

- **Public IT data, not telecom or Tata data.** Findings do not describe any operator.
- **Associations, not causes.** Nothing here proves why a ticket breached.
- **SLA targets are hidden.** `made_sla` is a recorded flag whose rule is unknown; targets likely vary by category and priority.
- **`made_sla` is strongly tied to resolution time** (AUC about 0.92 within Moderate tickets), so duration is never used to explain breaches.
- **Resolution time is a ticket timestamp difference**, not confirmed service restoration.
- **Final group is not root cause.** Group 70 and Group 64 may be fast-closing or catch-all groups.
- **The anomalous first two weeks are unexplained** and excluded from the main analysis.
- **Three months of data.** 98.9% of incidents were opened between March and May 2016; the log appears to contain only closed incidents.
- **Selection effect in the excess-breach estimate.** Groups were flagged because they looked worst, so the estimate likely over-states what could be avoided.
- **Model scope.** 31 tickets opened as Critical or High and were later downgraded; 19.6% of tickets have no opening symptom and are modelled as "Unknown". Predicted probabilities drift from May reality.
- **No costs, penalties or customers** in the data, so no financial impact is estimated.

---

## 11. Repository structure

```
Enterprise_ITSM_Incident_Analytics/
|
|-- 01_Raw_Data/
|   `-- incident_event_log.csv            # original file (kept unmodified)
|
|-- 02_SQL_Scripts/                       # run in numbered order
|   |-- 01_create_raw_table.sql
|   |-- 02_create_staging_table.sql
|   |-- 03_load_staging_data.sql
|   |-- 04_create_fact_incidents.sql
|   |-- 05_backfill_resolved_at.sql
|   |-- 06_reconciliation.sql             # 13 checks, all expected to PASS
|   |-- 07_stable_period_flag.sql
|   |-- ...                               # Day 3 analysis scripts
|   `-- 15_time_in_state.sql
|
|-- 03_Python/
|   |-- 01_audit.py
|   |-- 02_opening_time_logit.py
|   `-- 03_day5_ci_and_scenarios.py
|
|-- 04_PowerBI/
|   `-- ITSM_SLA_Executive_Dashboard.pbix
|
|-- 05_Reports/
|   |-- day3_results/                     # SLA measurement tables (CSV)
|   |-- day4_results/                     # model outputs (CSV)
|   |-- day5_results/                     # bootstrap intervals (CSV)
|   `-- executive_summary.pdf             # one-page summary
|
`-- README.md
```

*Adjust file names to match your repository.*

---

## 12. How to reproduce

**Requirements:** PostgreSQL, Python 3 with `pandas`, `numpy`, `psycopg2`, `statsmodels` and `scikit-learn`, and Power BI Desktop.

1. **Get the data.** Download the CSV from the UCI link above into `01_Raw_Data/`. Do not edit it.
2. **Audit.** Run `python 03_Python/01_audit.py`.
3. **Build the database.** Create a database named `itsm_sla_analytics`, then run the scripts in `02_SQL_Scripts/` in numbered order. Set the CSV path where the load script expects it.
4. **Validate.** Run `06_reconciliation.sql`. Every check should read `PASS` (expected: 24,918 incidents, 9,115 breaches, 1,543 backfilled, 13 still missing).
5. **Analyse.** Run the analysis scripts, then `python 03_Python/02_opening_time_logit.py` and `python 03_Python/03_day5_ci_and_scenarios.py`.
6. **View.** Open the `.pbix` and refresh it from the CSVs in `05_Reports/`.

**Database credentials.** The Python scripts read the PostgreSQL connection from environment variables (`PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`). **Never commit a password.**

---

## 13. Tools and skills demonstrated

- **PostgreSQL:** layered modelling (raw, staging, analytics), `DISTINCT ON`, window functions (`LEAD`, `SUM() OVER`), `PERCENTILE_CONT`, CTEs, reconciliation checks
- **Python:** pandas profiling, logistic regression with robust errors, temporal validation, bootstrap resampling
- **Power BI:** executive and operational dashboard pages
- **Analytical practice:** data auditing, leakage control, indirect standardisation (observed versus expected), uncertainty quantification, and stating limits clearly

---

## 14. Possible extensions

- Infer the hidden SLA targets by locating where breach probability jumps for each priority or category.
- Model resolution time directly (the dataset's intended outcome) from opening attributes.
- Investigate what changed on 16 Mar 2016 using process-mining tools.
- Measure waiting time within states that likely pause SLA clocks, if such rules can be obtained.
- Repeat the approach on real telecom trouble-ticket data where available.

---

## 15. License, acknowledgements and contact

- **Data:** Incident Management Process Enriched Event Log, UCI Machine Learning Repository, licensed **CC BY 4.0**. Please credit the original donors via the dataset page.
- **Code and documentation:** *TODO: choose a license (for example MIT) and add a `LICENSE` file.*
- **Author:** *TODO: your name, LinkedIn and GitHub links.*

*This is an independent portfolio project built on public data. It is not affiliated with, and does not use data from, any telecommunications operator.*
