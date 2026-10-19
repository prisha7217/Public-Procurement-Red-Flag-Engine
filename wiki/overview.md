# Overview — What This Wiki Knows

> High-level synthesis. Updated after every major round of ingestion or after a significant phase of the project completes.

---

## Current State (2026-10-19) — Production Scale: 10,000 Tenders

- **Publisher Selection Audit:** Completed. Ukraine ProZorro (2021 peacetime sample) verified and selected after passing all 12 field completeness criteria (see [[data/publisher-audit-2026-10]]).
- **Bronze Layer Relational Extraction:** Completed. OCDS JSON lines → 6 normalized Parquet tables in `data/interim/`. Certified by 34 automated tests.
- **Silver Layer & Entity Resolution:** Completed. Deterministically resolved 99.6% of unique parties via EDRPOU/IPN registry codes; RapidFuzz fuzzy clustering handles remainder. Audited for name-ID collisions and fuzzy precision (Fix 14): 1-to-many orthographic variation identified in registry IDs; fuzzy precision certified at 94.0% on hand-audited sample.
- **Gold Layer & Risk Indicators (10,000 tenders):** Completed. 95 peer groups (97.0% resolved at finest Level 0); 6 risk indicators; heuristic composite inspired by Fazekas et al. (2016). **Risk tier capacity budget: Low 5,000 (50.0%) / Medium 2,497 (25.0%) / High 1,527 (15.3%) / Critical 976 (9.8%).** Threshold bunching statistically significant at statutory cliffs: 50,000 UAH ($b = +3.53, p < 0.0001$) and 200,000 UAH ($b = +4.07, p < 0.0001$); non-statutory placebos confirm absence of positive cliffs (100k: $p = 0.2893$; 350k: $b = -0.43, p = 0.0300$ two-sided deficit; Fix 13). Concentration metrics guarded by $N \ge 5$ buyer history filters with exact reporting (Fix 15: 519 buyers / 12.8% eligible covering 4,079 contracts / 40.8%; 3,541 low-volume buyers dynamically renormalized). Sample mechanism documented as chronological pilot cohort from June 1, 2021 (Fix 16).
- **Phase 5 ML & Anomaly Detection (10,000 tenders):** Completed. IF + LOF ensemble allocates **1,000 tenders (10.0%)** to multivariate anomaly triage budget. LightGBM surrogate evaluated on 80/20 train/test split achieves **99.9% held-out agreement** (Brier 0.0025 vs. 0.0900 naive baseline). TreeSHAP values explain surrogate's approximation of decision boundary. Weight perturbation stability ρ = 0.9261 (min_rho = 0.4914) demonstrates weight-insensitivity of rank order.
- **Phase 6 Competition-Expectation Model (1,011 competitive tenders):** Completed & Remediated. Restricted to competitive procedures where bidding competition was solicited (Fix 8). LightGBM classifier with GroupKFold by `buyer_id` across 720 buyers (OOF AUC-ROC **0.6264**, PR-AUC **0.4104** vs. 0.3225 prevalence baseline, Brier 0.2143 vs. 0.2185 null baseline, Brier Skill Score **+0.0191**). Method-only baseline ablation (Fix 9) yields AUC 0.4656, proving structural features add **+0.1608 incremental AUC lift**. Missingness proxy leakage eliminated (`window_is_null` dropped in Fix 10); top drivers are contract value (`log_value_eur`, 1.055) and window duration (`tender_window_log`, 0.425). Target leakage prevented (label-shuffle sanity AUC: **0.4908** ≈ 0.50). Residual threshold rationalized to $\ge 0.60$ (Fix 11) to eliminate saturation (the old 0.40 cutoff flagged 94.5% of single bids); legacy 125/143 figures purged.
- **Interactive Streamlit Dashboard:** Completed. 5-page multi-page app: Home (executive KPI triage), Contract Explorer (search + SHAP explanations + competition signal), Buyer Risk (league table + bubble chart with $N \ge 5$ reliability badges), Indicators & Integrity (heatmap + econometric bunching tests), Methodology & Validation (model card, responsible use, FOP/IPN privacy masking).
- **Full Test Suite:** **218 automated tests passing** across all layers (including bronze, silver, gold, models, econometric bunching, IPN privacy masking, and ER accuracy audit).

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

*Updated: 2026-10-19 | Sources ingested: 0*
