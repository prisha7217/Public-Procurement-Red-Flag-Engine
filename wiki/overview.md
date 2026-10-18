# Overview — What This Wiki Knows

> High-level synthesis. Updated after every major round of ingestion or after a significant phase of the project completes.

---

## Current State (2026-10-18)

- **Week 1 Publisher Selection Audit:** Completed. Ukraine ProZorro (2021 peacetime sample) verified and selected after passing all 12 field completeness criteria (see [[data/publisher-audit-2026-10]]).
- **Week 2 Bronze Layer Relational Extraction:** Completed. Nested OCDS JSON lines are transformed into 6 normalized relational Parquet tables in `data/interim/` (`tenders`, `releases`, `awards`, `contracts`, `tenderers`, `parties`) via `pipeline/parse/flatten.py`. Fully verified by 34 automated unit and data tests (`tests/test_bronze.py`).
- **Week 3 / Phase 3 Silver Layer & Entity Resolution:** Completed. Implemented deduplication and date validation (`deduplicate.py`), currency conversion to EUR and placeholder/anomaly flagging (`flag_values.py`), and entity resolution (`entity_resolution.py`). Deterministically resolved 99.6% of 3,915 parties via official EDRPOU/IPN state registry IDs, with RapidFuzz fuzzy clustering handling unassigned entities. Validated and certified with 61 passing automated tests in `tests/test_silver.py`.
- **Week 4 / Phase 4 Gold Layer & Risk Indicators:** Completed. Implemented peer group assignment with 4-level fallback hierarchy (`peer_groups.py`), 6 core risk indicators (`compute_indicators.py`), peer-group percentile normalization (`normalize.py`), weighted composite scoring with calibrated risk tiers (`composite_score.py`), and value threshold bunching discontinuity tests (`threshold_bunching.py`). Confirmed with **42/42 passing automated tests** in `tests/test_gold.py`.
- **Week 5 / Phase 5 Machine Learning & Anomaly Detection:** Completed. Built a 21-feature ML matrix (`features.py`), fitted an unsupervised Isolation Forest + LOF ensemble (`anomaly.py`) flagging the top 10% (300 contracts) as anomalies, computed exact TreeExplainer SHAP values via a LightGBM surrogate achieving 100% agreement (`explain.py`), and executed 4 label-free validation tests (`validate.py`). Confirmed with **44/44 passing automated tests** in `tests/test_models.py`.
- **Week 6 / Phase 6 Interactive Streamlit Dashboard:** Completed. Built a comprehensive multi-page Streamlit application in `app/` featuring `Home.py` (executive overview, triage KPIs, bivariate concordance plot), `1_Contract_Explorer.py` (interactive search, indicator scorecard, local SHAP explainability bar charts), `2_Buyer_Risk.py` (buyer concentration, spend vs repeat winner bubble plot, buyer audits), `3_Indicators_&_Integrity.py` (correlation heatmaps, McCrary threshold bunching tests), and `4_Methodology_&_Validation.py` (responsible use model card, validation report, innocent explanations catalog).
- **Next Stage:** End-to-end user verification and scaling data pipeline to larger multi-month/multi-year OCDS datasets.

---

## What This Project Does

The Public Procurement Red-Flag Engine is a data pipeline that:

1. **Ingests** OCDS open contracting data (bulk JSON from a chosen publisher)
2. **Resolves** buyer and supplier identities using probabilistic entity matching
3. **Computes** 10+ risk indicators per contract, peer-normalized within comparable groups
4. **Models** anomalies (Isolation Forest) and competition expectations (LightGBM)
5. **Serves** a Streamlit dashboard with contract drill-down, buyer rankings, and methodology

The central finding this wiki will synthesize: **which patterns in procurement data are reliably anomalous, which have innocent explanations, and how can we tell the difference?**

---

## Key Conceptual Pillars

*(To be filled in as concepts are ingested)*

1. **Peer normalization** — the heart of defensible risk scoring. Without it, small rural buyers look worst; with it, comparison is fair.
2. **Entity resolution** — quality here directly controls quality of concentration metrics.
3. **Interpretability over accuracy** — no black boxes; every flag must be explainable.
4. **Validation without labels** — the intellectual challenge of the project.

---

## What's Well Covered

*(None yet — update after 10+ sources ingested)*

## What's Missing / Underexplored

*(None yet — run Phase 9 of llm-wiki after first batch of ingestion)*

---

*Updated: 2026-10-18 | Sources ingested: 0*
