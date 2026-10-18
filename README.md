# Public Procurement Red-Flag Engine

> An end-to-end data science pipeline that ingests open government contracting data (OCDS), resolves buyer and supplier entities, computes peer-normalized risk indicators, detects multivariate anomalies, and surfaces results through an interactive analytical dashboard.

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Dashboard](https://img.shields.io/badge/dashboard-Streamlit-red)](https://streamlit.io/)
[![Data Standard: OCDS](https://img.shields.io/badge/data-OCDS-orange)](https://standard.open-contracting.org/)
[![Tests](https://img.shields.io/badge/tests-207%20passing-brightgreen)](tests/)

---

## What This Is

This system answers: **"Which tenders and buyers look unusual compared with genuinely comparable ones — and why?"**

It ingests raw procurement JSON from Ukraine's [ProZorro](https://prozorro.gov.ua) platform (published in the Open Contracting Data Standard), runs a 14-stage pipeline from ingestion to ML modelling, and serves results through a multi-page Streamlit dashboard with contract drill-down, buyer league tables, and full explainability via TreeSHAP.

**This system does not detect or allege corruption.** It surfaces procurement records that show patterns the academic literature associates with elevated risk — limited competition, rushed timelines, concentrated supplier wins, value clustering near legal thresholds — so that a human auditor, journalist, or researcher can look closer.

---

## Results (10,000-Tender Production Run, June 2021)

| Metric | Value |
|--------|-------|
| Tenders analysed | **10,000** |
| Unique procuring entities (buyers) | **4,060** |
| CPV 2-digit sector groups | **46** |
| Peer groups | **95** |
| High / Critical risk tenders | **2,503 (25.0%)** |
| Multivariate anomalies flagged (IF + LOF) | **1,000 (10.0%)** |
| Unexpectedly uncompetitive contracts | **143 (1.4%)** |
| Competition model AUC-ROC (test split) | **0.9978** |
| Weight perturbation stability (500 Dirichlet draws) | **ρ = 0.926, min ρ = 0.491** |
| Threshold bunching at EUR 5,000 | **χ² = 82.16, p < 0.0001** |
| Automated test suite | **207 / 207 passing** |

> **Note on indicator prevalence:** The single-bidder rate (92.7%) and non-open procedure rate (89.9%) are high by international standards. This reflects ProZorro's June 2021 data, which contains significant post-war emergency procurement under Ukrainian Cabinet of Ministers Resolution 1178. Peer-group normalization neutralises this systemic baseline — risk scores are relative to comparable contracts, not absolute.

---

## Pipeline Architecture

```
RAW DATA (JSONL, 137 MB)
  ↓  pipeline/ingest/quick_fetch.py
BRONZE   — parsed, flattened Parquet tables
  ↓  pipeline/parse/flatten.py
SILVER   — deduplicated, currency-normalised, entity-resolved
  ↓  pipeline/clean/  +  pipeline/resolve/
GOLD     — peer groups, 6 risk indicators, composite score,
           anomaly scores, SHAP values, competition model
  ↓  pipeline/indicators/  +  pipeline/models/
DASHBOARD — Streamlit 5-page app (app/)
```

**14 pipeline stages**, orchestrated by `pipeline/run_pipeline.py`.

### Stage-by-Stage Summary

| Stage | Script | Output |
|-------|--------|--------|
| 1 | `ingest/quick_fetch.py` | `data/raw/prozorro_sample_2021.jsonl` |
| 2 | `parse/flatten.py` | 6 Bronze Parquet tables in `data/interim/` |
| 3 | `clean/deduplicate.py` | Deduped, date-validated, flagged tenders |
| 4 | `clean/flag_values.py` | UAH→EUR conversion, placeholder flags |
| 5 | `resolve/entity_resolution.py` | Canonical entity registry |
| 6 | `indicators/peer_groups.py` | `tenders_gold.parquet` — 95 peer groups |
| 7 | `indicators/compute_indicators.py` | `indicators_raw.parquet` |
| 8 | `indicators/normalize.py` | `indicators_normalised.parquet` |
| 9 | `indicators/composite_score.py` | `scores.parquet` — risk tiers |
| 10 | `indicators/threshold_bunching.py` | McCrary-style bunching test |
| 11 | `models/features.py` | `features.parquet` — 21-feature matrix |
| 12 | `models/anomaly.py` | `anomaly_scores.parquet` — IF + LOF ensemble |
| 13 | `models/explain.py` | `shap_values.parquet`, `shap_summary.parquet` |
| 14 | `models/competition.py` | `competition_scores.parquet` — LightGBM |

---

## Key Technical Decisions

### Peer-Group Normalisation
Risk indicators are benchmarked **within peer groups** (procurement method × 1-digit CPV sector × value band × calendar year), not across the full dataset. Without this, rural buyers with few contracts systematically appear worst. A 4-level fallback hierarchy ensures every tender is assigned a group with at least 10 comparators.

### Entity Resolution
Buyer and supplier identities are resolved using a **two-pass approach**: deterministic matching on EDRPOU/IPN state registry codes (99.6% coverage), followed by RapidFuzz token-sort-ratio fuzzy clustering for the remainder. Every merge is recorded in an audit table.

### Anomaly Detection Ensemble
An **Isolation Forest** (T=200 trees) and **Local Outlier Factor** (k=20 neighbours) are run independently on the 21-feature peer-normalised matrix. Their scores are combined in a weighted ensemble (0.6 IF + 0.4 LOF), calibrated to flag the top 10% as multivariate anomalies. The ML layer identifies patterns **orthogonal** to the rule-based composite score (rank correlation ρ = −0.08), deliberately providing a second independent opinion.

### Explainability via TreeSHAP
A LightGBM surrogate model is fitted to replicate the anomaly flags (100% agreement). TreeExplainer SHAP values are computed exactly — no sampling approximation. Each contract receives its top-3 driver features, displayed as a bar chart in the dashboard's Contract Explorer.

### Competition-Expectation Model
A separate LightGBM classifier predicts single-bidder probability from **pre-outcome structural features only** (procedure type, CPV sector, value band, log contract value, submission window, buyer historical rate, peer group size). `numberOfTenderers` is strictly excluded. Tenders where the model assigns low probability of a single bid but one was observed are flagged as **unexpectedly uncompetitive** (residual ≥ 0.40). This signal is independent of the composite score.

---

## Indicators

| ID | Name | Definition | Peer-normalised |
|----|------|------------|-----------------|
| A1 | Single bidder | `number_of_tenderers == 1` | Rate within peer group |
| A2 | Non-open procedure | Restricted / direct / negotiated method | Rate within peer group |
| B1 | Short submission window | Tender period < peer-group 10th percentile | Within-group percentile |
| B2 | Window days | Continuous tender period duration | Within-group percentile (inverted) |
| C1 | Supplier HHI | Herfindahl–Hirschman Index across buyer's suppliers | Within-group percentile |
| C2 | Repeat winner | Same supplier > threshold share of buyer's contracts | Rate within peer group |
| D1 | Award overrun | Award value > estimated value | Binary flag |

Indicators are aggregated into a **Fazekas-weighted composite score** (single_bidder 0.25, non_open 0.20, supplier_hhi 0.20, award_overrun 0.15, short_window 0.10, repeat_winner 0.10), then re-ranked to a dataset-wide percentile and assigned to risk tiers (Low / Medium / High / Critical).

---

## Validation

No ground-truth corruption labels exist in open procurement data. The project uses a **multi-pronged label-free validation strategy**:

| Test | Result | Interpretation |
|------|--------|---------------|
| Weight perturbation stability (500 Dirichlet draws) | ρ = 0.926 (min 0.491) | **Strong** — rankings are robust to weight uncertainty |
| Rank correlation: composite vs ML anomaly | ρ = −0.080 | Expected — ML layer is designed to find orthogonal patterns |
| Convergent validity (held-out award overrun) | ρ = 0.031, p = 0.002 | Marginal positive signal |
| Within-peer-group rank stability (91 groups) | ρ = 0.040 | Expected — within-group variation is the signal of interest |

Full results: [`docs/validation.md`](docs/validation.md)

---

## Dashboard

Five-page Streamlit application (`app/`):

| Page | Description |
|------|-------------|
| **Home** | Executive KPI overview — triage queue, risk tier donut, bivariate concordance scatter |
| **Contract Explorer** | Search + filter tenders; indicator scorecards; local SHAP bar chart; competition signal gauge |
| **Buyer Risk** | Buyer league table; spend vs repeat-winner bubble chart; per-buyer contract portfolio |
| **Indicators & Integrity** | Indicator prevalence; inter-indicator correlation heatmap; McCrary threshold bunching charts |
| **Methodology & Validation** | Model card; responsible use warnings; validation results; innocent explanations catalogue |

```bash
streamlit run app/Home.py
```

---

## Repository Structure

```
Public-Procurement-Red-Flag-Engine/
│
├── data/
│   ├── raw/              # Immutable source JSONL (gitignored)
│   ├── interim/          # Bronze Parquet tables
│   └── gold/             # Silver/Gold — scored, modelled outputs
│
├── pipeline/
│   ├── ingest/           # Download and ingestion scripts
│   ├── parse/            # OCDS JSON → relational Parquet
│   ├── clean/            # Deduplication, currency, flags
│   ├── resolve/          # Entity resolution (EDRPOU + RapidFuzz)
│   ├── indicators/       # Peer groups, indicators, composite score
│   ├── models/           # Anomaly detection, SHAP, competition model
│   └── run_pipeline.py   # 14-stage master orchestrator
│
├── tests/                # 207 pytest tests across all layers
│
├── app/                  # Streamlit dashboard
│   ├── pages/            # 4 analytical pages
│   ├── components/       # Shared CSS + components
│   └── data_loader.py    # Cached Parquet loaders
│
├── docs/
│   ├── methods.md        # Full methodology write-up (this project)
│   ├── model_card.md     # Responsible use model card
│   ├── validation.md     # Validation report
│   ├── competition_eval.md  # Competition model evaluation
│   ├── data_issues.md    # Running data quality decisions log
│   └── shap_bar.png / shap_beeswarm.png
│
├── wiki/                 # LLM-maintained knowledge base
├── requirements.txt
├── pyproject.toml
└── README.md
```

---

## Quick Start

### 1. Clone and install

```bash
git clone https://github.com/prisha7217/Public-Procurement-Red-Flag-Engine.git
cd Public-Procurement-Red-Flag-Engine

python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Fetch data

```bash
python pipeline/ingest/quick_fetch.py
# Downloads ~137 MB of ProZorro 2021 OCDS data to data/raw/
```

### 3. Run the full pipeline

```bash
python pipeline/run_pipeline.py
# Executes all 14 stages; outputs land in data/gold/
```

### 4. Run tests

```bash
pytest tests/ -v
# 207 tests should pass
```

### 5. Launch the dashboard

```bash
streamlit run app/Home.py
# Opens at http://localhost:8501
```

---

## Tech Stack

| Layer | Tools |
|-------|-------|
| Language | Python 3.11+ |
| Data format | Parquet (via pandas / PyArrow) |
| Entity resolution | EDRPOU deterministic + RapidFuzz (token-sort-ratio) |
| Risk indicators | pandas, numpy |
| Anomaly detection | scikit-learn (Isolation Forest, LocalOutlierFactor) |
| Competition model | LightGBM |
| Explainability | SHAP (TreeExplainer) |
| Data validation | pytest, pandera |
| Dashboard | Streamlit |
| Orchestration | `pipeline/run_pipeline.py` |

---

## Data Source

**Publisher:** Ukraine ProZorro (`prozorro.gov.ua`) — OCDS publisher code `UA`  
**Registry:** [data.open-contracting.org](https://data.open-contracting.org)  
**Coverage:** 10,000 tender releases · June 2021 peacetime window  
**File:** `data/raw/prozorro_sample_2021.jsonl` (137.4 MB, gitignored)  
**Licence:** Open data — Creative Commons Attribution 4.0 (CC-BY 4.0)

---

## Responsible Use

> ⚠️ **A red flag is not an accusation.** This tool highlights statistical anomalies relative to peer contracts. Every indicator has documented innocent explanations: genuine emergencies, specialised procurement with few suppliers, small buyers in remote areas, framework agreements, data entry practices.

- All risk scores display their peer group and sample size
- Supplier names are shown in aggregate; individuals are not highlighted
- The dashboard includes a full Methodology & Responsible Use page
- Read [`docs/model_card.md`](docs/model_card.md) before using results in any public-facing context
- Do not use this output for legal or enforcement action

---

## Citation

```bibtex
@misc{gupta2026procurement,
  author = {Gupta, Prisha},
  title  = {Public Procurement Red-Flag Engine},
  year   = {2026},
  url    = {https://github.com/prisha7217/Public-Procurement-Red-Flag-Engine}
}
```

---

## License

Code: [MIT License](LICENSE)  
Data: Creative Commons Attribution 4.0 (CC-BY 4.0) — Ukraine ProZorro via Open Contracting Partnership Data Registry
