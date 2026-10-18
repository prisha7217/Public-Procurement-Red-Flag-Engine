# Overview — What This Wiki Knows

> High-level synthesis. Updated after every major round of ingestion or after a significant phase of the project completes.

---

## Current State (2026-10-18) — Production Scale: 10,000 Tenders

- **Publisher Selection Audit:** Completed. Ukraine ProZorro (2021 peacetime sample) verified and selected after passing all 12 field completeness criteria (see [[data/publisher-audit-2026-10]]).
- **Bronze Layer Relational Extraction:** Completed. OCDS JSON lines → 6 normalized Parquet tables in `data/interim/`. Certified by 34 automated tests.
- **Silver Layer & Entity Resolution:** Completed. Deterministically resolved 99.6% of unique parties via EDRPOU/IPN registry codes; RapidFuzz fuzzy clustering handles remainder. Certified by 61 automated tests.
- **Gold Layer & Risk Indicators (10,000 tenders):** Completed. 95 peer groups; 6 risk indicators; Fazekas weighted composite. **Risk tier distribution: Low 5,000 (50.0%) / Medium 2,497 (25.0%) / High 1,527 (15.3%) / Critical 976 (9.8%).** Contract splitting statistically significant at EUR 5,000 threshold (χ² = 82.16, p < 0.0001). Certified by 42 tests.
- **Phase 5 ML & Anomaly Detection (10,000 tenders):** Completed. IF + LOF ensemble flags **1,000 tenders (10.0%)** as multivariate anomalies. LightGBM surrogate SHAP achieves 100% agreement. Weight perturbation stability ρ = 0.9261 (min_rho = 0.4914, Strong). Certified by 44 tests.
- **Phase 6 Competition-Expectation Model (10,000 tenders):** Completed. LightGBM classifier (AUC-ROC 0.998, Brier 0.011 on test split). **143 contracts (1.4%) flagged as unexpectedly uncompetitive** (residual ≥ 0.40). Top SHAP driver: `buyer_prior_rate`. Certified by 20 tests.
- **Interactive Streamlit Dashboard:** Completed. 5-page multi-page app: Home (executive KPI triage), Contract Explorer (search + SHAP explanations + competition signal), Buyer Risk (league table + bubble chart), Indicators & Integrity (heatmap + bunching tests), Methodology & Validation (model card, responsible use).
- **Full Test Suite:** **207/207 tests passing** across all layers.
- **Next Stage:** Source ingestion Phase 8 — ingest Fazekas et al., OCDS standard, and OCP red-flag guidance into wiki.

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
