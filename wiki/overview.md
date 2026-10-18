# Overview — What This Wiki Knows

> High-level synthesis. Updated after every major round of ingestion or after a significant phase of the project completes.

---

## Current State (2026-10-18) — Production Scale: 10,000 Tenders

- **Publisher Selection Audit:** Completed. Ukraine ProZorro (2021 peacetime sample) verified and selected after passing all 12 field completeness criteria (see [[data/publisher-audit-2026-10]]).
- **Bronze Layer Relational Extraction:** Completed. OCDS JSON lines → 6 normalized Parquet tables in `data/interim/`. Certified by 34 automated tests.
- **Silver Layer & Entity Resolution:** Completed. Deterministically resolved 99.6% of unique parties via EDRPOU/IPN registry codes; RapidFuzz fuzzy clustering handles remainder. Certified by 61 automated tests.
- **Gold Layer & Risk Indicators (10,000 tenders):** Completed. 95 peer groups (97.0% resolved at finest Level 0); 6 risk indicators; heuristic composite inspired by Fazekas et al. (2016). **Risk tier capacity budget: Low 5,000 (50.0%) / Medium 2,497 (25.0%) / High 1,527 (15.3%) / Critical 976 (9.8%).** Threshold bunching statistically significant at statutory cliffs: 50,000 UAH ($b = +3.53, p < 0.0001$) and 200,000 UAH ($b = +4.07, p < 0.0001$); non-statutory placebos (100k & 350k UAH) confirm absence of artifactual jumps ($p > 0.25$). Concentration metrics guarded by $N \ge 5$ buyer history filters.
- **Phase 5 ML & Anomaly Detection (10,000 tenders):** Completed. IF + LOF ensemble allocates **1,000 tenders (10.0%)** to multivariate anomaly triage budget. LightGBM surrogate evaluated on 80/20 train/test split achieves **99.9% held-out agreement** (Brier 0.0025 vs. 0.0900 naive baseline). TreeSHAP values explain surrogate's approximation of decision boundary. Weight perturbation stability ρ = 0.9261 (min_rho = 0.4914) demonstrates weight-insensitivity of rank order.
- **Phase 6 Competition-Expectation Model (10,000 tenders):** Completed & Remediated. LightGBM classifier with GroupKFold by `buyer_id` (OOF AUC-ROC 0.9573, PR-AUC 0.9950, Brier 0.0438 vs null baseline 0.0675, Brier Skill Score +0.3517). Target leakage remediated by removing `buyer_prior_rate` and evaluating out-of-fold across unseen buyers (label-shuffle sanity AUC: 0.5207 ≈ 0.50). **125 contracts (1.25%) flagged as unexpectedly uncompetitive** (residual ≥ 0.40). Top SHAP drivers: `method_limited`, `log_value_eur`, `peer_group_n`.
- **Interactive Streamlit Dashboard:** Completed. 5-page multi-page app: Home (executive KPI triage), Contract Explorer (search + SHAP explanations + competition signal), Buyer Risk (league table + bubble chart with $N \ge 5$ reliability badges), Indicators & Integrity (heatmap + econometric bunching tests), Methodology & Validation (model card, responsible use, FOP/IPN privacy masking).
- **Full Test Suite:** **213/213 tests passing** across all layers (including bronze, silver, gold, models, econometric bunching, and IPN privacy masking).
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
