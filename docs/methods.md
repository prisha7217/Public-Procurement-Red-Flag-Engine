# Methods and Findings Report

**Public Procurement Red-Flag Engine**  
Prisha Gupta · October 2026

---

## 1. Introduction

This report documents the methodology of an end-to-end procurement risk analytics pipeline built on open government contracting data published in the [Open Contracting Data Standard (OCDS)](https://standard.open-contracting.org/). The system ingests bulk procurement records, resolves buyer and supplier identities, computes transparent risk indicators, and surfaces anomalies through an interactive dashboard.

**Central question:** Which tenders and buyers look unusual compared with genuinely comparable ones, and why?

The system does not detect or allege corruption. It identifies records where the procurement pattern — assessed against peers with similar procedure, sector, contract value, and year — shows characteristics that the academic literature associates with elevated risk. Every flag has documented innocent explanations. Human review is mandatory before any action is taken.

---

## 2. Data Source

### 2.1 Publisher

*[Complete after Week 1 data audit.]*

**Publisher:** [Name]  
**Registry URL:** [URL]  
**Coverage:** [Date range]  
**Total records:** [Count]  
**Licence:** [Licence name and URL]  
**Known quality issues documented by publisher:** [Summary]

### 2.2 Field Completeness Audit

Before selecting this publisher, a field-completeness audit was run on [N] candidate datasets. The following fields were checked for the required indicators:

| Field | Required for | Completeness (%) | Decision |
|-------|-------------|-----------------|----------|
| Number of tenderers | Competition indicators | — | — |
| Tender start/end dates | Timing indicators | — | — |
| Procurement method | Peer grouping | — | — |
| Estimated value | Value indicators | — | — |
| Award value | Value indicators | — | — |
| Buyer identifier | Entity resolution | — | — |
| Supplier identifier | Entity resolution | — | — |
| Sector code (CPV) | Peer grouping | — | — |
| Amendment records | Value indicators | — | — |

*Field-completeness analysis code: `pipeline/ingest/field_audit.py`*

### 2.3 Data Quality Realities

See the [Data Issues Log](data_issues.md) for the running record of every problem encountered, how it was detected, and what was decided.

---

## 3. Pipeline Architecture

The pipeline follows a Bronze → Silver → Gold layered architecture over Parquet files, queried by DuckDB.

```
RAW      immutable bulk files (source URL, download date, SHA-256 checksum)
  ↓
BRONZE   parsed, flattened relational Parquet tables
         (releases, parties, tenders, tenderers, awards, contracts, amendments)
  ↓
SILVER   cleaned and conformed:
         deduplicated, typed, currency-normalized,
         placeholder values flagged, entity-resolved buyer + supplier tables
  ↓
GOLD     peer-group baselines, indicator tables, risk scores, model outputs
  ↓
SERVING  dashboard (Streamlit), CSV/Parquet exports, this report
```

Each layer is rebuilt from the previous by running the corresponding Makefile target.

### 3.1 Ingestion

Downloads are scripted and idempotent (`pipeline/ingest/download.py`). Every file is recorded with its source URL, download timestamp, and SHA-256 checksum. Raw files are never edited.

### 3.2 Parsing and Flattening

OCDS JSON (nested, hierarchical) is flattened into relational tables using `ocdskit` / `flatten-tool` plus custom code for fields not handled by these tools. The resulting Bronze tables are:

| Table | Key | Description |
|-------|-----|-------------|
| `releases` | `ocid`, `release_id` | One row per OCDS release |
| `parties` | `ocid`, `party_id` | Buyers, suppliers, tenderers |
| `tenders` | `ocid` | Tender-level metadata |
| `tenderers` | `ocid`, `party_id` | Link table |
| `awards` | `ocid`, `award_id` | Award-level data |
| `contracts` | `ocid`, `contract_id` | Contract-level data |
| `amendments` | `ocid`, `amendment_id` | Contract amendments |

### 3.3 Cleaning

*Documentation of each cleaning step is appended to `docs/data_issues.md` as it is completed.*

Steps applied (in order):
1. Release deduplication (select the latest release per `ocid`)
2. Date parsing and validation (reject implausible dates)
3. Currency normalization (convert to a common currency using [source])
4. Placeholder value flagging (contract value of 0, 1, or identical to estimated value)
5. Test and cancelled tender removal (documented in issues log)
6. Type enforcement (Parquet schema validation via pandera)

### 3.4 Entity Resolution

Official identifiers (tax/registration numbers) are used where present. For the remainder:

1. **Name normalization:** lowercase, strip punctuation, expand common legal suffixes
2. **Blocking:** shared token pairs, region prefix, ID prefix — generates candidate pairs
3. **Scoring:** RapidFuzz string similarity; probabilistic matching with Splink for ambiguous cases
4. **Clustering:** connected components of pairs above the match threshold
5. **Audit table:** every merge is recorded with the contributing evidence

**Quality measurement:** A sample of [N] candidate pairs was hand-labeled. Results:

| Metric | Value |
|--------|-------|
| Precision | — |
| Recall | — |
| F1 | — |

*Entity resolution code: `pipeline/resolve/entity_resolution.py`*

---

## 4. Peer Groups

Risk indicators are normalized within peer groups, not across the full dataset. This is essential: a 5-day submission window for a low-value direct award is normal; for a high-value open tender it is extraordinary.

**Peer group definition:** procurement method × sector (1-digit CPV) × value band × calendar year

**Minimum group size:** [N] contracts. Groups below this threshold are merged upward in the following hierarchy:
1. Merge to 2-digit → 1-digit sector
2. Merge adjacent value bands
3. Merge to method × year

All peer group assignments are recorded in the indicator tables.

---

## 5. Indicators

For each indicator: definition, formula, why it matters, innocent explanations, and how it is peer-normalized.

### 5.A Competition

**A1. Single bidder**
- *Definition:* `number_of_tenderers == 1`
- *Why it matters:* No competitive pressure on price; lowest-quality tender wins by default
- *Innocent explanations:* Emergency procurement; specialized goods with one domestic supplier; below-threshold direct awards (legitimate); framework call-offs
- *Normalization:* Rate within peer group

**A2. Non-open procedure share**
- *Definition:* Proportion of a buyer's contracts using restricted, negotiated, or direct award procedures
- *Normalization:* Z-score within buyer type × year

**A3. Low bidder count**
- *Definition:* `number_of_tenderers` below the 10th percentile of its peer group
- *Normalization:* Peer-group percentile

### 5.B Timing

**B1. Short submission window**
- *Definition:* Calendar days between `tenderPeriod.startDate` and `tenderPeriod.endDate`
- *Flag:* Below the 10th percentile within peer group (method × sector × value band × year)
- *Innocent explanations:* Genuine emergency; framework extension; data entry error

### 5.C Concentration

**C1. Supplier share of buyer spend**
- *Definition:* `(supplier_contract_value_with_buyer / buyer_total_contract_value)` per year
- *C1a:* HHI = Σ(share²) across all suppliers for each buyer

**C2. Repeat winner**
- *Definition:* A supplier winning >X% of a buyer's contract count across the observation window

### 5.D Value

**D1. Award-to-estimate ratio**
- *Definition:* `award_value / estimated_value`
- *Flags:* Ratio extremely close to 1.000 (possible signaling); ratio substantially above 1.0 (cost overrun at award)

**D2. Post-award value increase**
- *Definition:* `(contract_value - award_value) / award_value` via amendments
- *Normalization:* Rate and magnitude within peer group

**D3. Threshold bunching**
- *Definition:* Statistical test for excess density of contract values just below procedural thresholds (chi-squared or McCrary density test)

**D4. Possible contract splitting**
- *Definition:* Multiple awards to the same supplier by the same buyer within 30 days that sum above a procedural threshold

### 5.E Transparency (reported separately)

**E1. Data completeness per buyer**
- *Definition:* Share of required fields present for a buyer's contracts
- *Note:* Kept outside the risk score — missing data reflects reporting quality, not procurement quality

---

## 6. Composite Risk Score

All indicators (A–D) are converted to [0,1] within-peer-group percentiles. The composite score is a weighted average:

**Baseline weights:** Equal weighting across indicator categories

**Literature-informed weights:** Informed by Fazekas et al. [citation TBC]

**Score:** 0–100 percentile within peer group (100 = most anomalous)

See `docs/validation.md §3c` for the sensitivity analysis across weight variants.

---

## 7. Models

### 7.1 Anomaly Detection (Layer 2)

*Isolation Forest on peer-normalized indicator vectors.* Provides a second-opinion flag independent of the composite score. Each flag is explained by its top-contributing features (SHAP values).

As a robustness check, a robust Mahalanobis distance (using minimum covariance determinant) is computed on the same vectors and compared.

### 7.2 Competition-Expectation Model (Layer 3)

A LightGBM classifier predicts the probability of a single-bidder outcome from pre-outcome information only:
- Procedure type
- Sector (CPV)
- Value band
- Submission window length
- Buyer's historical single-bidder rate
- Calendar season

**Temporal split:** Train on [Year 1–N-1], validate on [Year N-1], test on [Year N].

Tenders where the model assigns low probability of a single bidder but one was observed are the "unexpectedly uncompetitive" signal.

See `docs/validation.md §4` for performance metrics.

---

## 8. Validation

See the [Validation Report](validation.md) for all metrics.

---

## 9. Findings

*[Populated in Weeks 4–7 as results become available.]*

---

## 10. Limitations and Ethics

See the [Model Card](model_card.md) for a full statement of responsible use.

Key limitations:
- No ground-truth fraud labels; validation is indirect
- Coverage gaps in the underlying data
- Entity resolution errors may distort concentration metrics
- Some indicators may disadvantage structurally low-competition sectors or regions

---

## 11. References

*[Verify exact titles and add full citations in Week 1.]*

- Fazekas, M. et al. — procurement risk indicators and corruption
- DIGIWHIST project documentation
- Open Contracting Partnership red-flags guidance
- Fellegi, I.P. & Sunter, A.B. (1969). A Theory for Record Linkage.
- Open Contracting Data Standard documentation: standard.open-contracting.org
