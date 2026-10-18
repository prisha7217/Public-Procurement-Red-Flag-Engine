# Overview — What This Wiki Knows

> High-level synthesis. Updated after every major round of ingestion or after a significant phase of the project completes.

---

## Current State (2026-10-18)

- **Week 1 Publisher Selection Audit:** Completed. Ukraine ProZorro (2021 peacetime sample) verified and selected after passing all 12 field completeness criteria (see [[data/publisher-audit-2026-10]]).
- **Week 2 Bronze Layer Relational Extraction:** Completed. Nested OCDS JSON lines are transformed into 6 normalized relational Parquet tables in `data/interim/` (`tenders`, `releases`, `awards`, `contracts`, `tenderers`, `parties`) via `pipeline/parse/flatten.py`. Fully verified by 34 automated unit and data tests (`tests/test_bronze.py`).
- **Week 3 / Phase 3 Silver Layer & Entity Resolution:** Completed. Implemented deduplication and date validation (`deduplicate.py`), currency conversion to EUR and placeholder/anomaly flagging (`flag_values.py`), and entity resolution (`entity_resolution.py`). Deterministically resolved 99.6% of 3,915 parties via official EDRPOU/IPN state registry IDs, with RapidFuzz fuzzy clustering handling unassigned entities. Validated and certified with 61 passing automated tests in `tests/test_silver.py`.
- **Next Stage:** Week 4 / Phase 4 Gold Layer: Risk indicator calculation (Single-bidder rate, Supplier concentration / HHI, Period compression, Value threshold bunching) and Peer-group normalization.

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
