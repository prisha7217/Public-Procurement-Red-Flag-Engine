# Wiki Index — Public Procurement Red-Flag Engine

> **What this is:** The LLM-maintained knowledge base for this project. Every concept, source, entity, and decision relevant to the pipeline lives here. The wiki compounds over time — insights from conversations are captured as pages; source summaries are linked to the concepts they inform; questions are filed and answered.
>
> **How it works:** The LLM writes and maintains all pages. You (Prisha) curate sources, ask questions, and direct analysis. Never edit wiki pages manually — ask the LLM to update them.

---

## Page Inventory

### 📚 Sources
*Summary pages for every paper, report, or reference read*

| Page | Topic | Status |
|------|-------|--------|
| [[sources/ocds-standard]] | OCDS specification and field reference | 🔲 To ingest |
| [[sources/fazekas-corruption-risk-indicators]] | Mihály Fazekas — procurement red flags | 🔲 To ingest |
| [[sources/digiwhist-report]] | DIGIWHIST project methodology | 🔲 To ingest |
| [[sources/ocp-red-flags-guidance]] | Open Contracting Partnership guidance | 🔲 To ingest |
| [[sources/fellegi-sunter-1969]] | Probabilistic record linkage theory | 🔲 To ingest |
| [[sources/splink-documentation]] | Splink library — probabilistic matching | 🔲 To ingest |
| [[sources/duckdb-documentation]] | DuckDB analytical SQL engine | 🔲 To ingest |

### 🧠 Concepts
*Foundational ideas and technical concepts used in the pipeline*

| Page | Description | Status |
|------|-------------|--------|
| [[concepts/ocds-data-model]] | OCDS structure: ocid, releases, parties, tender, award, contract | ✅ Written |
| [[concepts/entity-resolution]] | Probabilistic record linkage — Fellegi-Sunter, blocking, scoring, clustering | ✅ Written |
| [[concepts/peer-normalization]] | Why comparison within peer groups matters; group construction | ✅ Written |
| [[concepts/risk-indicators]] | What a procurement red flag is; 6 core indicator definitions | ✅ Written |
| [[concepts/composite-score]] | Heuristic weights (Fazekas-inspired), percentile calibration, and risk tiers | ✅ Written |
| [[concepts/isolation-forest]] | How Isolation Forest and LOF detect anomalies | ✅ Written |
| [[concepts/lightgbm-shap]] | Gradient boosting surrogate + SHAP explanations | ✅ Written |
| [[concepts/validation-without-labels]] | Multi-pronged validation when ground truth is absent | ✅ Written |
| [[concepts/bronze-silver-gold]] | Layered data warehouse pattern | ✅ Written |
| [[concepts/threshold-bunching]] | Bandwidth test for value clustering near legal thresholds | ✅ Written |
| [[concepts/herfindahl-hirschman-index]] | HHI concentration index — definition and procurement use | ✅ Written |
| [[concepts/competition-expectation-model]] | GroupKFold OOF residual flagging of unexpectedly uncompetitive tenders | ✅ Written |
| [[concepts/responsible-use-of-risk-scores]] | Ethical boundaries, triage protocols, model cards, and innocent explanations | ✅ Written |

### 🏢 Entities
*Publisher profiles, key organizations*

| Page | Type | Status |
|------|------|--------|
| [[entities/ukraine-prozorro]] | OCDS Publisher | 🔲 To write |
| [[entities/georgia-publisher]] | OCDS Publisher | 🔲 To write |
| [[entities/uk-contracts-finder]] | OCDS Publisher | 🔲 To write |
| [[entities/open-contracting-partnership]] | Standard body | 🔲 To write |

### ❓ Questions
*Open research questions to investigate*

| Page | Status |
|------|--------|
| [[questions/publisher-selection-audit]] | ✅ Answered — Ukraine ProZorro selected |
| [[questions/er-blocking-strategy]] | ✅ Answered — EDRPOU registry first + RapidFuzz fallback |
| [[questions/peer-group-minimum-size]] | ✅ Answered — 4-level fallback hierarchy ($N \ge 10$) |
| [[questions/weight-sensitivity-approach]] | ✅ Answered — 500 Dirichlet draws ($\rho = 0.9153$) |

### 📊 Data
*Publisher audits, field completeness reports*

| Page | Status |
|------|--------|
| [[data/publisher-audit-2026-10]] | ✅ Completed — ProZorro 2021 passed (12/12 fields) |

### 🔗 Connections
*Synthesis pages linking concepts across sources*

| Page | Status |
|------|--------|
| [[connections/er-and-concentration-metrics]] | 🔲 Week 3 — how ER errors propagate to HHI |
| [[connections/peer-groups-and-fairness]] | 🔲 Week 4 — small buyers, remote regions |

### 📝 Overview
*High-level synthesis of everything the wiki knows*

- [[overview]] — updated after every major phase

---

## Log

See [[log]] for the chronological record of all wiki operations.

---

*Last updated: 2026-10-19 | Dataset: 10,000 tenders (ProZorro June 2021) | Concepts written: 13 | Questions answered: 4 | Data audits: 1 | Tests passing: 218/218*

