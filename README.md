# 🚩 Public Procurement Red-Flag Engine

> An end-to-end data science pipeline that ingests open government contracting data (OCDS), cleans and resolves entities, computes transparent risk indicators, and surfaces anomalies through an interactive dashboard.

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Dashboard](https://img.shields.io/badge/dashboard-Streamlit-red)](https://streamlit.io/)
[![Data Standard: OCDS](https://img.shields.io/badge/data-OCDS-orange)](https://standard.open-contracting.org/)

---

## What This Is

This system answers the question: **"Which tenders and buyers look unusual compared with genuinely comparable ones — and why?"**

It does **not** claim to detect corruption. It surfaces procurement records that show patterns research associates with elevated risk (limited competition, rushed timelines, concentrated supplier wins, value anomalies) so a human investigator, journalist, or auditor can look closer.

---

## Key Features

| Feature | Description |
|---|---|
| **OCDS Ingestion** | Scripted, idempotent download of bulk Open Contracting Standard data |
| **Bronze → Gold Pipeline** | Layered Parquet/DuckDB warehouse with automated data quality tests |
| **Entity Resolution** | Probabilistic matching (Splink + RapidFuzz) for buyers and suppliers with reported precision/recall |
| **Peer-Normalized Indicators** | 10+ red-flag indicators benchmarked within method × sector × value × year groups |
| **Composite Risk Score** | 0–100 percentile score within peer group; weight sensitivity analysis included |
| **Anomaly Detection** | Isolation Forest + robust Mahalanobis distance, SHAP-explained |
| **Competition Model** | LightGBM predicts expected bidder count; residuals flag "unexpectedly uncompetitive" tenders |
| **Interactive Dashboard** | Streamlit app with buyer league table, contract drill-down, relationship graph, and methodology page |

---

## Repository Structure

```
Public-Procurement-Red-Flag-Engine/
│
├── data/
│   ├── raw/              # Immutable source files (gitignored, checksums logged)
│   ├── interim/          # Bronze tables — parsed, flattened Parquet
│   └── processed/        # Silver/Gold tables — cleaned, resolved, scored
│
├── pipeline/
│   ├── ingest/           # Download scripts, checksum recording
│   ├── parse/            # OCDS JSON → relational tables
│   ├── clean/            # Deduplication, typing, currency normalization
│   ├── resolve/          # Entity resolution (buyers + suppliers)
│   ├── indicators/       # Red-flag indicator computation
│   └── models/           # Anomaly detection, competition model
│
├── tests/                # pytest + pandera data quality checks
│
├── app/                  # Streamlit dashboard
│   ├── pages/
│   └── components/
│
├── docs/
│   ├── methods.md        # 4–8 page methodology write-up
│   ├── data_issues.md    # Running log of data quality decisions
│   ├── validation.md     # ER metrics, model performance, stability results
│   └── model_card.md     # Responsible use guidance
│
├── wiki/                 # LLM-maintained knowledge base (see wiki/index.md)
│
├── Makefile              # Orchestration — one command rebuilds everything
├── requirements.txt      # Python dependencies
├── pyproject.toml        # Project metadata
├── .env.example          # Environment variable template
├── .gitignore
└── README.md
```

---

## Quick Start

### 1. Clone and set up the environment

```bash
git clone https://github.com/prisha7217/Public-Procurement-Red-Flag-Engine.git
cd Public-Procurement-Red-Flag-Engine

python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure your data source

```bash
cp .env.example .env
# Edit .env to set your chosen OCDS publisher URL and API key (if needed)
```

### 3. Run the full pipeline

```bash
make all
```

Or step by step:

```bash
make ingest      # Download raw data
make parse       # Bronze tables
make clean       # Silver tables (includes entity resolution)
make indicators  # Gold indicator tables
make models      # Anomaly + competition model
make validate    # Data tests
```

### 4. Launch the dashboard

```bash
make dashboard
# Opens at http://localhost:8501
```

---

## Data Source

This pipeline uses data from the **Open Contracting Partnership Data Registry** ([data.open-contracting.org](https://data.open-contracting.org)), published in the [Open Contracting Data Standard (OCDS)](https://standard.open-contracting.org/).

The chosen publisher and its coverage dates are documented in [`docs/data_issues.md`](docs/data_issues.md).

> **Licence:** See the publisher's licence note in the Data Registry. This project's code is MIT-licensed; the underlying data remains under its original licence.

---

## Responsible Use

> ⚠️ **A red flag is not an accusation.** This tool highlights statistical anomalies relative to peer contracts. Many flags have entirely innocent explanations: genuine emergencies, specialized procurement with few suppliers, small buyers in remote areas, framework agreements.

- Rankings show sample sizes. Small buyers with few contracts are not ranked.
- Supplier names are shown in aggregate; individuals are not highlighted.
- The methodology and all limitations are published openly in [`docs/methods.md`](docs/methods.md).
- Read [`docs/model_card.md`](docs/model_card.md) before using results in any public-facing context.

---

## Validation

Because there are no reliable fraud labels in open procurement data, this project uses a multi-pronged validation strategy:

1. **Entity resolution:** precision, recall, and F1 on a hand-labeled sample of 300–500 candidate pairs
2. **Convergent validity:** correlation of risk scores with held-out proxies (e.g. post-award price increases)
3. **Known-case check:** ranking of publicly reported procurement cases (illustrative, not performance figures)
4. **Stability:** ranking change across weight variants, years, and bootstrap peer-group resamples
5. **Manual review:** categorization of top 25–50 flagged records for plausible innocent explanations
6. **Baseline comparison:** added value of composite score over single-bidder rate alone

Full results are in [`docs/validation.md`](docs/validation.md).

---

## Tech Stack

| Layer | Tools |
|---|---|
| Language | Python 3.11+ |
| Data warehouse | DuckDB + Parquet |
| Data manipulation | pandas / Polars |
| Entity resolution | Splink, RapidFuzz |
| ML models | scikit-learn (Isolation Forest), LightGBM, SHAP |
| Data validation | pandera, pytest |
| Graph analysis | NetworkX (optional) |
| Dashboard | Streamlit |
| Orchestration | Makefile + GitHub Actions |
| OCDS parsing | ocdskit / flatten-tool |

---

## Contributing

This is a portfolio/research project. Issues and feedback are welcome. Please read [`docs/methods.md`](docs/methods.md) before opening a pull request about indicator definitions.

---

## Citation

If you use this pipeline or the cleaned dataset, please cite:

```
Gupta, P. (2026). Public Procurement Red-Flag Engine.
GitHub: https://github.com/prisha7217/Public-Procurement-Red-Flag-Engine
```

---

## License

Code: [MIT License](LICENSE)
Data: See individual publisher licence in the OCP Data Registry.
