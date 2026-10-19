# Public Procurement Red-Flag Engine

> An end-to-end data science pipeline that ingests open government contracting data (OCDS), resolves buyer and supplier entities, computes peer-normalized risk indicators, detects multivariate anomalies, and surfaces results through an interactive analytical dashboard.

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Dashboard](https://img.shields.io/badge/dashboard-Streamlit-red)](https://streamlit.io/)
[![Data Standard: OCDS](https://img.shields.io/badge/data-OCDS-orange)](https://standard.open-contracting.org/)
[![Tests](https://img.shields.io/badge/tests-218%20passing-brightgreen)](tests/)

---

## What This Is

This system answers: **"Which tenders and buyers look unusual compared with genuinely comparable ones — and why?"**

It ingests raw procurement JSON from Ukraine's [ProZorro](https://prozorro.gov.ua) platform (published in the Open Contracting Data Standard), runs a 14-stage pipeline from ingestion to ML modelling, and serves results through a multi-page Streamlit dashboard with contract drill-down, buyer league tables, and surrogate explainability via TreeSHAP.

**This system does not detect or allege corruption.** It surfaces procurement records that show patterns the academic literature associates with elevated risk — limited competition, rushed timelines, concentrated supplier wins, value clustering near legal thresholds — so that a human auditor, journalist, or researcher can look closer.

![Executive Intelligence Dashboard Overview](image/page%201.png)

---

## Results (10,000-Tender Sample, June 2021)

### Empirical Findings & Model Validation

| Metric | Empirical Finding / Validation Result | Status |
|--------|---------------------------------------|--------|
| Tenders analysed | **10,000** | Pilot chronological cohort from June 1, 2021 |
| Unique procuring entities (buyers) | **4,060** | Entity resolved |
| Eligible buyers for concentration ($N \ge 5$) | **519 / 4,060 (12.8%)** | Covers 4,079 contracts (40.8%); 3,541 low-volume buyers dynamically renormalized |
| CPV 2-digit sector groups | **46** | Classified |
| Peer groups | **95** | Multi-level fallback |
| Competition model Out-Of-Fold AUC-ROC | **0.6264** (PR-AUC: 0.4104 vs 0.3225 null) | Competitive subset (1,011 tenders); GroupKFold by buyer; no leakage detected in label-shuffle checks |
| Brier Skill Score vs Null Baseline | **+0.0191** (Brier: 0.2143 vs 0.2185) | Probability calibration on competitive procedures |
| Unexpectedly uncompetitive contracts flagged | **Residual $\ge 0.60$** (configurable) | Rationalized in Fix 11 to isolate top ~75% surprising single-bid outcomes; avoids 94.5% saturation at 0.40 |
| Threshold bunching at statutory cliffs (50k & 200k UAH) | **$b = +3.53$ & $+4.07$ ($p < 0.0001$)** | Excess mass consistent with threshold-responsive behavior |
| Placebo threshold falsification (100k & 350k UAH) | **$p = 0.2893$ & $0.0300$ (no positive cliff)** | No excess mass observed at placebo thresholds |
| Weight perturbation stability (500 Dirichlet draws) | **$\rho = 0.926$** | Rank order robust to indicator weight specification (weight-insensitivity; not external construct validity) |
| Automated test suite | **218 / 218 passing** | 218 automated tests passing |



### Operational Triage Parameters (Investigative Bandwidth Budgets)

The system distinguishes empirical findings from pre-configured operational capacity limits:

| Parameter | Operational Setting | Rationale |
|---|---|---|
| **High / Critical Risk Capacity** | Top 25.0% | Pre-set threshold (75th & 90th percentiles of composite score) calibrated to anti-corruption agency review bandwidth |
| **Anomaly Contamination Budget** | Top 10.0% | Pre-set Isolation Forest + LOF quantile cutoff to isolate the most extreme geometric feature outliers |

> **Note on baseline market conditions:** The single-bidder rate (92.7%) and non-open procedure rate (89.9%) are high in June 2021 peacetime baseline data. Peer-group normalization neutralises this systemic baseline — risk scores are relative to comparable contracts within the same sector and value band, not absolute.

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
| 10 | `indicators/threshold_bunching.py` | Chetty/Kleven polynomial counterfactual bunching estimator with placebo controls |
| 11 | `models/features.py` | `features.parquet` — 21-feature matrix |
| 12 | `models/anomaly.py` | `anomaly_scores.parquet` — IF + LOF ensemble |
| 13 | `models/explain.py` | `shap_values.parquet`, `shap_summary.parquet` |
| 14 | `models/competition.py` | `competition_scores.parquet` — LightGBM |

---

## Key Technical Decisions

### Peer-Group Normalisation
Risk indicators are benchmarked **within peer groups** defined primarily at Level 0 by **procurement method × 2-digit CPV sector × value band × calendar year** (46 sectors; 97.0% of tenders resolved at this tier), not across the full dataset. Without this, rural buyers with few contracts systematically appear worst. A 4-level fallback hierarchy cascades to 1-digit CPV (Level 1), method × band × year (Level 2), and method × year (Level 3) to guarantee that every tender has at least 10 comparators.

### Entity Resolution
Buyer and supplier identities are resolved using a **two-pass approach**: deterministic matching on EDRPOU/IPN state registry codes (99.6% coverage), followed by RapidFuzz token-sort-ratio fuzzy clustering for the remainder. Every merge is recorded in an audit table.

### Anomaly Detection Ensemble
An **Isolation Forest** (T=200 trees) and **Local Outlier Factor** (k=20 neighbours) are run independently on the 21-feature peer-normalised matrix. Their scores are combined in a weighted ensemble (0.6 IF + 0.4 LOF), calibrated to allocate the top 10% as a multivariate anomaly triage budget. The ML layer isolates structurally distinct contract patterns from the rule-based composite score (rank correlation ρ = −0.08); low concordance indicates that the two mechanisms prioritize different subsets, providing complementary triage inputs rather than mutual validation.

### Surrogate Explainability via TreeSHAP
A LightGBM surrogate model is fitted on an 80/20 stratified train/test split to replicate the unsupervised anomaly flags (**99.9% held-out agreement**, Brier 0.0025 vs. 0.0900 naive baseline). TreeExplainer SHAP values are computed exactly to explain the surrogate's approximation of the ensemble decision boundary (not the black-box ensemble directly). Each contract receives its top-3 driver features, displayed as a bar chart in the dashboard's Contract Explorer.

### Competition-Expectation Model
A separate LightGBM classifier predicts single-bidder probability across competitive procedures (1,011 tenders, 32.2% base rate; direct awards excluded) using **17 pre-outcome structural features** (procedure type, CPV 1-digit sector, value band, log contract value, log submission window duration, peer group market depth; `window_is_null` and buyer historical rates are strictly excluded to prevent leakage). Evaluated via 5-fold GroupKFold by buyer (OOF AUC-ROC **0.626**, PR-AUC **0.410**), the model provides a **+0.161 AUC lift over a method-only baseline** (AUC 0.466), confirming competition expectations are driven by genuine economic fundamentals. Top drivers: contract value (`log_value_eur`, SHAP 1.055) and window duration (`tender_window_log`, SHAP 0.425). Tenders where the model expects competitive bidding but only one was observed are flagged for the **candidate triage queue (pending qualitative review)** (default residual ≥ 0.60, rationalized in Fix 11 to isolate the top ~75% most surprising single-bid outcomes and prevent saturation where the old 0.40 cutoff flagged 94.5% of single bids; configurable via CLI). Note on circularity: because single-bidding is also an indicator in the composite score (weight 0.25), this residual model is not an independent validation check, but a structural expectation filter isolating surprising single-bid outcomes.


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

Indicators are aggregated into a **heuristic composite score** inspired by Fazekas et al. (2016) (single_bidder 0.25, non_open 0.20, supplier_hhi 0.20, award_overrun 0.15, short_window 0.10, repeat_winner 0.10), then re-ranked to a dataset-wide percentile and assigned to pre-configured operational risk tiers (Low / Medium / High / Critical).

---

## Validation

No ground-truth corruption labels exist in open procurement data. The project uses a **multi-pronged label-free validation strategy**:

| Test | Result | Interpretation |
|------|--------|---------------|
| Weight perturbation stability (500 Dirichlet draws) | ρ = 0.926 (min 0.491) | **Robust** — rank order is insensitive to indicator weight specification |
| Rank correlation: composite vs ML anomaly | ρ = −0.080 | Low concordance — scoring mechanisms isolate structurally distinct contract subsets |
| Cross-layer correlation: anomaly vs award overrun (D1) | ρ = 0.031, p = 0.002 | Statistically uninformative — D1 has only 8 positives (0.08%) in sample; not a held-out proxy |
| Within-peer-group composite vs anomaly concordance (91 groups) | ρ = 0.040 | Layer divergence holds conditionally within homogeneous cohorts; complementary triage |

Full results: [`docs/validation.md`](docs/validation.md)

---

## Interactive Dashboard Tour

The project features a 5-page Streamlit analytics dashboard (`app/`) tailored for anti-corruption analysts, public auditors, and procurement researchers:

```bash
streamlit run app/Home.py
```

### 1. Executive Intelligence Overview (`Home`)
The executive landing view provides portfolio-level triage, summarising risk tier distributions, queue sizes, and the empirical divergence between rule-based flags and unsupervised anomalies.

![Executive Intelligence Overview](image/page%201.png)

- **Portfolio Monitoring KPIs:** Real-time visibility into the 10,000-tender pilot cohort (€23.4M total spend), tracking the active high-risk and multivariate anomaly queues.
- **Risk Tier Allocation:** Donut chart breakdown based on operational audit capacity budgets (**50.3% Low**, **24.7% Medium**, **15.0% High**, **10.0% Critical**).
- **Bivariate Risk Concordance Scatter:** Maps rule-based Fazekas composite risk percentiles against unsupervised geometric anomaly scores (Isolation Forest + LOF ensemble). The scatter visually isolates directional rule triggers from multidimensional structural outliers.

---

### 2. Contract Explorer & Explainability (`Contract Explorer`)
The investigation view enables granular inspection of individual contracts, pairing peer-normalized risk scores with local surrogate TreeSHAP feature attributions.

![Contract Explorer & Audit](image/page%202.png)

- **Contract Triage Dossier:** Comprehensive overview of selected tenders (e.g., `UA-2021-06-01-005998-b`), displaying composite percentiles, assigned risk tier, and exact peer-group comparator pool ($N=1,420$).
- **Local Surrogate TreeSHAP Waterfall:** Quantifies the exact feature contributions that pushed the contract above or below the unsupervised anomaly boundary.
- **Peer-Normalized Indicator Scorecards:** Decomposes risk across competition, process duration, and buyer concentration, accompanied by contextual innocent explanations for public auditors.

---

### 3. Buyer Risk & Market Dynamics (`Buyer Risk`)
Evaluates procuring entities across the market, separating systemic organizational patterns from isolated contract-level anomalies.

![Buyer Risk & Market Dynamics](image/page%203.png)

- **Entity League Table:** Ranked benchmarking of 4,060 resolved procuring entities by single-bidder rates, non-competitive procedure reliance, and composite risk index.
- **Spend vs. Repeat-Winner Dynamics:** Interactive multi-variable bubble chart plotting total procurement volume against repeat-winner concentration, equipped with an interactive slider ($N \ge 5$) to filter low-volume sparsity.
- **Historical Portfolio Drill-Down:** Searchable contract catalog listing all historical awards associated with the selected buyer.

---

### 4. Indicators & Integrity (`Indicators & Integrity`)
Provides transparent econometric and empirical diagnostics across the indicator suite.

![Indicators & Integrity](image/page%204.png)

- **Indicator Prevalence Table:** Direct accounting of red-flag frequencies across the monitored cohort (92.7% single bidder, 89.9% non-open procedure, 7.1% short submission window, 0.1% award overrun, 30.2% repeat winner).
- **Inter-Indicator Correlation Heatmap:** Spearman rank correlation matrix across peer-normalized indicator scores, revealing structural collinearity (e.g., Repeat Winner vs. Supplier HHI $\rho = 0.273$) and layer independence.
- **Statutory Threshold Bunching:** Chetty/Kleven polynomial counterfactual density estimators testing for strategic contract splitting and regulatory avoidance at the 50,000 UAH and 200,000 UAH thresholds alongside placebo controls.

---

### 5. Methodology, Validation & Responsible Use (`Methodology & Validation`)
Formal documentation of statistical architecture, empirical validation stress tests, and ethical guardrails against automated accusations.

![Methodology, Validation & Responsible Use](image/page%205.png)

- **Responsible Use Protocol:** Prominent banner emphasizing that statistical risk scores are probabilistic triage indicators for human review, not accusations of fraud, corruption, or illegality.
- **Empirical Validation Suite:** Quantitative validation metrics including 500-draw Dirichlet weight perturbation stability ($\rho = 0.897$), composite vs. anomaly rank correlation ($\rho = -0.061$), and within-peer-group concordance.
- **Governance & Model Card:** Methodological documentation covering peer group fallback hierarchies, privacy masking for sole proprietorships (FOP / IPN), and a catalog of innocent explanations.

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
├── tests/                # 218 pytest tests across all layers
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
# 218 tests should pass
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
**Coverage:** 10,000 tender releases downloaded chronologically from June 1, 2021 as a pilot development cohort via `pipeline/ingest/quick_fetch.py` (peacetime sampling extract; representing ~30% of monthly volume)  
**File:** `data/raw/prozorro_sample_2021.jsonl` (137.4 MB, gitignored)  
**Licence:** Open data — Creative Commons Attribution 4.0 (CC-BY 4.0)

---

## Methodological Limitations & Responsible Use

> ⚠️ **A red flag is an investigative prioritization signal, not legal proof of wrongdoing.** This engine highlights statistical patterns that deviate from peer-group norms. Every flagged pattern possesses documented innocent explanations (urgent public health emergencies, thin regional supplier markets, specialized proprietary technologies, standardized utility tariffs).

This system operates under six explicit methodological boundaries:

1. **Absence of Ground-Truth Labels:**
   No judicial convictions, anti-monopoly rulings, or forensic audit determinations exist in open procurement data. Risk scores represent heuristic and unsupervised statistical anomalies designed to triage human investigative bandwidth, not automated accusations.
2. **Pilot Cohort Scope & Temporal Drift:**
   The current dataset comprises 10,000 tender releases downloaded chronologically from June 1, 2021 as a pilot development extract (~30% of ProZorro's monthly peacetime volume). Multi-year longitudinal scaling is required to evaluate macroeconomic cycles, seasonal purchasing shifts, and legal regime changes.
3. **High Structural Baseline:**
   The high single-bidder rate (92.7%) and direct award rate (89.9%) across the full raw extract reflect administrative reporting categories (e.g., simplified reporting of utility contracts). Peer-group normalization controls for this within procurement categories, and supervised competition modeling is strictly restricted to competitive procedures (1,011 tenders) where multi-bid competition was legally solicited.
4. **Entity Resolution Coverage vs. Precision:**
   State registry linkage achieved 99.6% deterministic coverage via official EDRPOU/IPN codes. An empirical audit of candidate pairs certified **94.0% precision** on fuzzy clustering merges (`match_method == 'fuzzy_name'`), with 1-to-many collisions (4.7%) reflecting minor corporate abbreviation variants and many-to-1 collisions (0.3%) reflecting homonymous municipal bodies correctly separated by registry ID.
5. **Concentration Metric Sparsity:**
   Buyer concentration indicators (Supplier HHI and Repeat Winner) require adequate purchasing history ($N \ge 5$ tenders). Across this pilot cohort, concentration metrics are valid for the **519 buyers (12.8%)** that meet this guardrail (covering 4,079 contracts, 40.8%). For the remaining 3,541 low-volume buyers, concentration is unobserved (`NaN`/`False`), and composite weights are dynamically renormalized across active indicators.
6. **Cross-Layer Concordance as Complementary Triage:**
   The rule-based composite score and unsupervised anomaly detection ensemble exhibit near-zero global rank concordance ($\rho = -0.06$) and within-peer-group correlation ($\rho \approx 0.04$). This divergence is methodologically desirable: the two layers prioritize fundamentally different contracts (directional rule violations vs. multivariate geometric outliers), functioning as independent, complementary triage queues rather than mutual validation.

### Guidelines for Responsible Deployment
- **Display Context Alongside Flags:** Every score in the user interface displays its peer group cohort and sample size.
- **Privacy Masking:** Sole proprietorships (FOP / IPN 10-digit tax IDs) are protected with GDPR-compliant privacy masking.
- **Human-in-the-Loop:** Tenders flagged by the composite score, anomaly ensemble, or competition residual model require qualitative review of tender notices and technical dossiers by qualified procurement auditors before any formal inquiry.
- **Model Card Reference:** Review [`docs/model_card.md`](docs/model_card.md) for full operational parameters.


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

