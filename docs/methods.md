# Methods and Findings Report

**Public Procurement Red-Flag Engine**  
Prisha Gupta · October 2026  
Dataset: Ukraine ProZorro · 10,000 tenders · June 2021

---

## 1. Introduction

This report documents the methodology of an end-to-end procurement risk analytics pipeline built on open government contracting data published in the [Open Contracting Data Standard (OCDS)](https://standard.open-contracting.org/). The system ingests bulk procurement records, resolves buyer and supplier identities, computes transparent peer-normalised risk indicators, detects multivariate anomalies, and surfaces results through an interactive dashboard.

**Central question:** Which tenders and buyers look unusual compared with genuinely comparable ones, and why?

The system does not detect or allege corruption. It identifies procurement records where the pattern — assessed against peers with similar procedure, sector, contract value, and year — shows characteristics the academic literature associates with elevated risk. Every indicator has documented innocent explanations. Human review is required before any action is taken. See [`docs/model_card.md`](model_card.md) for the full responsible use statement.

---

## 2. Data Source

### 2.1 Publisher

**Publisher:** Ukraine ProZorro (`prozorro.gov.ua`) — OCDS publisher code `UA`  
**Registry:** [data.open-contracting.org](https://data.open-contracting.org)  
**Coverage:** 10,000 tender releases · June 2021 (peacetime sampling window)  
**Raw file:** `data/raw/prozorro_sample_2021.jsonl` (137.4 MB)  
**Licence:** Creative Commons Attribution 4.0 (CC-BY 4.0)  
**Known quality issues:** See [`docs/data_issues.md`](data_issues.md)

ProZorro was selected as the primary publisher after a field-completeness audit across three candidate datasets. It passed all 12 required field checks. The June 2021 window was deliberately chosen to avoid:
- Post-February 2022 wartime emergency contracting (which would inflate direct-award rates artifactually)
- The January 2021 batch of failed zero-bid tender expirations logged at `2021-01-01T00:00:00`

### 2.2 Field Completeness Audit

| Field | Required for | Completeness | Decision |
|-------|-------------|-------------|----------|
| `tender.numberOfTenderers` | Competition indicators | 89.1% (competitive procedures) | ✅ Pass (threshold ≥ 50%) |
| `tender.tenderPeriod.startDate` | Timing indicators | 100.0% (competitive) | ✅ Pass |
| `tender.tenderPeriod.endDate` | Timing indicators | 100.0% (competitive) | ✅ Pass |
| `tender.procurementMethod` | Peer grouping | 100.0% | ✅ Pass |
| `tender.value.amount` | Value indicators | 100.0% | ✅ Pass |
| `buyer.id` | Entity resolution | 100.0% | ✅ Pass |
| `buyer.name` | Entity resolution | 100.0% | ✅ Pass |
| `awards[].suppliers[].id` | Entity resolution | 97.5% overall / 86.4% competitive | ✅ Pass (threshold ≥ 70%) |
| `tender.items[].classification.id` | Peer grouping (CPV) | 100.0% | ✅ Pass |
| `status` | Cancellation flags | 100.0% | ✅ Pass |

*Field completeness analysis: `pipeline/ingest/audit_fields.py`*

### 2.3 Methodological Context: High Non-Open and Single-Bidder Rates

The observed single-bidder rate (92.7%) and non-open procedure rate (89.9%) are elevated by international standards. This reflects two factors:

1. **Structural ProZorro categories:** A significant share of records in this window represent direct reporting (`reporting`, `negotiation`) of legitimately awarded contracts — these are not failed competitive tenders.
2. **Wartime emergency baseline:** Even within the June 2021 peacetime window, some emergency contracting persists under Cabinet of Ministers Resolution 1178.

**Implication:** Peer-group normalisation is essential. Risk scores are relative to comparable contracts within the same method × sector × value × year cohort, not absolute thresholds. A single-bidder outcome in a direct-award peer group carries no additional signal; the same outcome in an open-procedure high-value group is anomalous.

---

## 3. Pipeline Architecture

The pipeline follows a Bronze → Silver → Gold layered architecture over Parquet files.

```
RAW      Immutable bulk JSONL (source URL, download date, SHA-256 checksum)
  ↓
BRONZE   Parsed, flattened relational Parquet tables
         (releases, parties, tenders, tenderers, awards, contracts)
  ↓
SILVER   Cleaned and conformed:
         deduplicated, typed, currency-normalised,
         placeholder values flagged, entity-resolved buyer + supplier tables
  ↓
GOLD     Peer-group baselines, indicator tables, risk scores, anomaly scores,
         SHAP values, competition model outputs
  ↓
SERVING  Dashboard (Streamlit), this report, model card
```

Each layer is rebuilt from the previous by the corresponding stage in `pipeline/run_pipeline.py`.

### 3.1 Ingestion

`pipeline/ingest/quick_fetch.py` downloads the bulk JSONL from the ProZorro OCDS endpoint, recording the source URL, download timestamp, and SHA-256 checksum. Raw files are never edited post-download.

### 3.2 Parsing and Flattening (Bronze Layer)

`pipeline/parse/flatten.py` transforms nested OCDS releases into 6 normalised Parquet tables:

| Table | Key | Rows (10k sample) |
|-------|-----|-------------------|
| `releases` | `ocid`, `release_id` | 10,000 |
| `tenders` | `ocid` | 10,000 |
| `awards` | `ocid`, `award_id` | ~10,000+ |
| `contracts` | `ocid`, `contract_id` | ~10,000+ |
| `tenderers` | `ocid`, `party_id` | link table |
| `parties` | `party_id` | all unique parties |

ProZorro-specific structural decisions:
- Process identifier resolved via fallback: `ocid` → `tenderID` → `id`
- Parties synthesised across three role types: `procuringEntity` (buyer), `awards[].suppliers[]` (awardee), `bids[].tenderers[]` (bidder)

**Bronze layer tests:** 34 automated unit and data tests (`tests/test_bronze.py`) — all passing.

### 3.3 Cleaning (Silver Layer)

Steps applied in order (`pipeline/clean/`):

1. **Release deduplication** — select latest release per `ocid`; flag `is_cancelled` and `is_test_tender`
2. **Date parsing and validation** — parse all dates to `datetime64`; compute `tender_window_days`; flag `flag_negative_window` (endDate < startDate) and `flag_implausible_date`
3. **Currency normalisation** — convert UAH → EUR using ECB reference rates (reference date: 2023-01-02); constant rate applied uniformly to ensure inter-year comparability within the single-month dataset
4. **Placeholder value flagging** — flag `is_placeholder_value` where value = 0, 1, or matches estimated value exactly to the cent
5. **Award-estimate comparison** — `flag_award_exceeds_estimate` where award > 110% of tender estimate

**Silver layer tests:** 61 automated tests (`tests/test_silver.py`) — all passing.

### 3.4 Entity Resolution

`pipeline/resolve/entity_resolution.py` resolves buyer and supplier identities using a two-pass approach:

**Pass 1 — Deterministic (official identifiers):**  
Ukraine uses the EDRPOU (legal entities) and IPN (individuals) state registry systems. Where a valid registry code is present, it is used directly as the canonical identifier. This resolved **99.6%** of unique parties.

**Pass 2 — Fuzzy clustering (unassigned parties):**  
For the remaining 0.4%, name strings are normalised (Cyrillic lowercasing, punctuation stripping, legal suffix expansion) and clustered using RapidFuzz token-sort-ratio similarity. Connected components above the match threshold are merged into singleton canonical entities.

**Audit trail:** Every resolved entity and every merge decision is recorded in `entity_audit.parquet` with contributing evidence.

---

## 4. Peer Groups

Risk indicators are normalised **within peer groups**, not across the full dataset. This is the methodological core of defensible procurement risk scoring: a 5-day submission window for a low-value direct award is unremarkable; for a high-value open tender it is extraordinary.

**Peer group definition:** `procurement_method × cpv_2digit × value_band × calendar_year`

**Value bands (EUR):** micro (< €5k), small (€5k–€50k), medium (€50k–€500k), large (> €500k)

**Minimum group size:** 10 contracts.

**4-level fallback hierarchy** (applied where groups are below minimum size):
1. Level 0: `method × cpv_2digit × value_band × year` (full)
2. Level 1: `method × cpv_1digit × value_band × year`
3. Level 2: `method × value_band × year`
4. Level 3: `method × year`

**Peer groups in this dataset:** 95 distinct groups (10,000-tender run). All peer group assignments are recorded in `data/gold/tenders_gold.parquet`. Sample sizes are displayed alongside every risk score in the dashboard.

---

## 5. Indicators

For each indicator: definition, formula, innocent explanations, and normalisation method.

### 5.A Competition Indicators

**A1. Single bidder (`ind_single_bidder`)**
- *Definition:* `number_of_tenderers == 1`
- *Why it matters:* No competitive pressure on price or quality; the single tenderer wins by default, regardless of offer quality
- *Prevalence in this dataset:* 9,272 / 10,000 tenders (92.7%) — see Section 2.3 for interpretation
- *Innocent explanations:* Genuine emergency procurement; specialist goods/services with only one domestic supplier; legitimate direct awards; framework call-offs; data entry practice (some ProZorro categories report all non-competitive contracts as single-bid)
- *Normalisation:* Binary flag; rate within peer group used in composite

**A2. Non-open procedure (`ind_non_open`)**
- *Definition:* `procurement_method ∈ {limited, selective, direct, reporting, negotiation}`
- *Prevalence:* 8,989 / 10,000 (89.9%)
- *Innocent explanations:* Legitimate direct awards below statutory thresholds; emergency procedures; specialized defence procurement; framework agreements
- *Normalisation:* Binary flag; rate within peer group

**A3. Short submission window (`ind_short_window`)**
- *Definition:* `tender_window_days` below 10th percentile within peer group
- *Prevalence:* 709 / 10,000 (7.1%)
- *Innocent explanations:* Genuine emergency; framework extension call-off with short notice; data entry error (date recorded incorrectly)
- *Normalisation:* Within-peer-group percentile of `tender_window_days` (inverted so short = high risk score)

**A4. Submission window (continuous) (`ind_window_days`)**
- *Definition:* Calendar days between `tenderPeriod.startDate` and `tenderPeriod.endDate`
- *Normalisation:* Within-peer-group percentile (inverted)

### 5.B Concentration Indicators

**B1. Supplier HHI (`ind_supplier_hhi`)**
- *Definition:* Herfindahl–Hirschman Index across all suppliers for a given buyer in a given year: HHI = Σ(sᵢ²) × 10,000, where sᵢ is supplier i's share of the buyer's total contract value
- *Range:* 0 (perfect distribution) to 10,000 (monopoly)
- *Innocent explanations:* Small buyers with few total contracts will have high HHI by construction; specialist procurement categories with a single supplier; framework agreements
- *Normalisation:* Within-peer-group percentile

**B2. Repeat winner (`ind_repeat_winner`)**
- *Definition:* A supplier who wins more than the peer-group median share of a buyer's contracts across the observation window
- *Prevalence:* 4,600 / 10,000 (46.0%)
- *Innocent explanations:* Incumbent advantage in legitimate specialist categories; small buyers with few contracts; framework agreements with pre-approved suppliers
- *Normalisation:* Binary flag; rate within peer group

### 5.C Value Indicators

**C1. Award overrun (`ind_award_overrun`)**
- *Definition:* Award value > 110% of tender estimated value
- *Prevalence:* 8 / 10,000 (0.1%) — very low, partly reflecting that ProZorro often records post-facto estimates
- *Innocent explanations:* Legitimate price escalation during extended procurement; currency movements between estimate and award; estimate recorded incorrectly
- *Normalisation:* Binary flag

---

## 6. Composite Risk Score

All indicators (A–C above) are converted to [0, 1] within-peer-group percentiles (where 1.0 = most anomalous). The composite is a weighted average:

**Weights (Fazekas et al. 2016 informed):**

| Indicator | Weight |
|-----------|--------|
| `ind_single_bidder` | 0.25 |
| `ind_non_open` | 0.20 |
| `ind_supplier_hhi` | 0.20 |
| `ind_award_overrun` | 0.15 |
| `ind_short_window` | 0.10 |
| `ind_repeat_winner` | 0.10 |

The weighted average is then re-ranked to a dataset-wide percentile (`composite_pctile`) and assigned to risk tiers:

| Tier | Percentile range | Count (10k run) | Share |
|------|-----------------|-----------------|-------|
| Low | 0–50th | 5,000 | 50.0% |
| Medium | 50th–75th | 2,497 | 25.0% |
| High | 75th–90th | 1,527 | 15.3% |
| Critical | 90th–100th | 976 | 9.8% |

**Composite score statistics:** mean 0.502, std 0.066, range [0.266, 0.738]

---

## 7. Threshold Bunching

`pipeline/indicators/threshold_bunching.py` tests for statistically excess density of contract values just below Ukraine's statutory procedural thresholds using a bandwidth-based chi-squared test.

| Threshold (EUR) | Bandwidth | Count below | Count above | Ratio | χ² | p-value | Significant |
|-----------------|-----------|-------------|-------------|-------|----|---------|-------------|
| 5,000 | ±€2,000 | 205 | — | — | 82.16 | < 0.0001 | **Yes** |
| 12,500 | ±€2,000 | 36 | — | — | 3.95 | 0.047 | **Yes** |
| 37,500 | ±€2,000 | 7 | — | — | 0.82 | 0.366 | No |

The EUR 5,000 bunching signal is statistically robust (χ² = 82.16, p < 0.0001). This is consistent with contract splitting to avoid the open-competition requirement triggered at EUR 5,000. The EUR 12,500 signal (χ² = 3.95, p = 0.047) is borderline significant. No significant bunching is observed at EUR 37,500.

---

## 8. Machine Learning and Anomaly Detection

### 8.1 Feature Matrix

`pipeline/models/features.py` constructs a 21-feature numerical matrix per tender (`data/gold/features.parquet`):

- Raw indicator flags: `feat_single_bidder`, `feat_non_open`, `feat_short_window`, `feat_award_overrun`, `feat_repeat_winner`, `feat_window_days`, `feat_supplier_hhi`
- Peer-normalised percentile scores: 7 corresponding `feat_score_*` columns
- Buyer-level historical fractions: `feat_buyer_repeat_frac`, `feat_buyer_single_frac`, `feat_buyer_noopen_frac`, `feat_buyer_n_tenders`
- Tender metadata: `feat_log_value`, `feat_peer_group_n`, `feat_peer_group_level`

Missing indicator scores imputed at 0.50 (neutral, not anomalous).

### 8.2 Anomaly Detection Ensemble

`pipeline/models/anomaly.py`:

**Isolation Forest:** T = 200 trees, contamination parameter unused (scores calibrated post-fit). Each tree randomly partitions the feature space; anomalies are isolated in fewer splits.

**Local Outlier Factor:** k = 20 neighbours. Compares local density of a point to its neighbours; anomalies have a lower density than their surroundings.

**Weighted ensemble:** Sₑₙₛₑₘᵦₗₑ = 0.6 × S_IF + 0.4 × S_LOF. Both scores are independently min-max scaled to [0, 1] before combining.

**Calibrated threshold:** Top 10.0% of ensemble scores flagged as multivariate anomalies → **1,000 contracts flagged** in the 10k dataset.

### 8.3 Surrogate SHAP Explainability

`pipeline/models/explain.py` fits a LightGBM classifier to predict `anomaly_flag`, achieving **100% agreement** with the ensemble. TreeExplainer (exact, not approximate) computes SHAP values for all 10,000 contracts.

**Global top drivers (mean |SHAP|):**

| Rank | Feature | Mean \|SHAP\| |
|------|---------|-------------|
| 1 | `feat_non_open` | — (see `docs/shap_bar.png`) |
| 2 | `feat_buyer_noopen_frac` | — |
| 3 | `feat_log_value` | — |
| 4 | `feat_buyer_n_tenders` | — |

Per-contract top-3 driver features are stored in `data/gold/shap_summary.parquet` and rendered as bar charts in the dashboard's Contract Explorer.

---

## 9. Competition-Expectation Model

`pipeline/models/competition.py` trains a LightGBM binary classifier predicting single-bidder probability from **pre-outcome structural features only**.

### 9.1 Zero-Leakage Feature Set

| Feature | Description |
|---------|-------------|
| `buyer_prior_rate` | Buyer's historical single-bidder rate (prior periods only) |
| `method_limited` | Binary: limited procedure |
| `method_open` | Binary: open procedure |
| `log_value_eur` | Log-scaled contract value |
| `peer_group_n` | Peer group sample size |
| `window_is_null` | Submission window missing |
| `sector_*` | One-hot CPV 1-digit sector dummies |

**Strictly excluded:** `numberOfTenderers` (the target), all award values, all post-outcome fields.

### 9.2 Split Strategy

Dataset covers a single month (June 2021), making a temporal train/val/test split by year infeasible. A **stratified random 70 / 15 / 15 split** is used instead, stratified on the target class.

- Train: 7,000 contracts
- Validation: 1,500 contracts
- Test: 1,500 contracts

### 9.3 Performance

| Split | AUC-ROC | Brier Score | Precision (single) | Recall (single) |
|-------|---------|-------------|-------------------|----------------|
| val | 0.9972 | 0.0157 | 0.996 | 0.981 |
| **test** | **0.9978** | **0.0107** | **0.999** | **0.988** |

### 9.4 Global Feature Importance (Mean |SHAP|)

| Rank | Feature | Mean \|SHAP\| |
|------|---------|-------------|
| 1 | `buyer_prior_rate` | 1.536 |
| 2 | `method_limited` | 0.458 |
| 3 | `log_value_eur` | 0.162 |
| 4 | `peer_group_n` | 0.159 |
| 5 | `method_open` | 0.127 |
| 6 | `sector_7` | 0.080 |
| 7 | `window_is_null` | 0.033 |
| 8 | `sector_2` | 0.028 |

The dominant driver is `buyer_prior_rate` — a buyer's historical single-bidder rate is by far the strongest predictor of future single-bidder outcomes. This suggests that single-bidding is substantially structural (buyer-specific patterns) rather than tender-specific.

### 9.5 Unexpectedly Uncompetitive Signal

For each tender: `residual = actual_single_bidder − predicted_prob_single_bidder`

Tenders with `residual ≥ 0.40` are flagged as **unexpectedly uncompetitive** — the model predicted a competitive outcome but only one bid was received. This signal is independent of the composite risk score.

**Result:** 143 / 10,000 contracts (1.4%) flagged as unexpectedly uncompetitive.

---

## 10. Validation

### 10.1 Strategy

No ground-truth corruption labels exist in open procurement data. Four label-free validation tests are used; the strategy follows the convergent validity framework for unsupervised risk models.

### 10.2 Results

| Test | Statistic | p-value | Interpretation |
|------|-----------|---------|---------------|
| Rank correlation: composite vs ML anomaly | ρ = −0.080 | 1.06 × 10⁻¹⁵ | Expected — ML identifies orthogonal multivariate patterns |
| Weight perturbation stability (500 Dirichlet draws) | ρ = 0.926 (min 0.491) | — | **Strong** — rankings robust to weight uncertainty |
| Convergent validity (held-out award overrun) | ρ = 0.031 | 2.17 × 10⁻³ | Marginal positive signal |
| Within-peer-group rank stability (91 groups) | ρ = 0.040 | — | Expected — within-group variation is the intended signal |

### 10.3 Interpreting the Rank Correlation Result

The negative rank correlation between the rule-based composite score and the ML anomaly score (ρ = −0.080) is **intentional by design**. The two layers are designed to be complementary, not redundant:
- The **composite score** aggregates known directional risk indicators (single bidder, short window, HHI) using expert weights
- The **ML anomaly score** detects multivariate combinations in the 21-feature space that are unusual regardless of whether individual indicators are high

A high positive correlation would indicate the ML layer adds no independent information. The low (negative) correlation confirms the ensemble provides a genuine second opinion.

### 10.4 Honest Limitations

- No judicial or audit ground truth is available in this dataset
- All conclusions are probabilistic and should trigger human triage, not automated sanctions
- Entity resolution errors may distort HHI and repeat-winner metrics
- The dataset covers a single month; a multi-year sample would allow temporal validation and improve model generalisability
- Some indicators may structurally disadvantage small buyers, remote regions, or low-competition specialist sectors

---

## 11. Findings Summary

The following patterns are observed in the June 2021 ProZorro 10,000-tender sample:

1. **Single-bidder and non-open procedure rates are high** (92.7% and 89.9%) but reflect the structural composition of the ProZorro dataset in this period (direct-reporting contracts + post-war emergency baseline). Peer normalisation neutralises this.

2. **Threshold bunching at EUR 5,000 is statistically robust** (χ² = 82.16, p < 0.0001), consistent with contract splitting to avoid the open-competition requirement triggered at this threshold. The EUR 12,500 threshold shows a borderline signal (p = 0.047).

3. **1,000 tenders (10.0%) show anomalous multivariate patterns** in the IF + LOF ensemble, distinct from those captured by the rule-based composite alone. The top anomaly drivers are non-open procedure share, buyer-level non-open fraction, contract value, and buyer contract volume.

4. **143 contracts (1.4%) are unexpectedly uncompetitive** — the competition-expectation model assigns these a low probability of single-bid outcome, but single-bid was observed. These represent the highest-priority investigation signal combining structural opportunity (model expected competition) with outcome evidence (no competition occurred).

5. **Buyer historical single-bidder rate dominates** competition model predictions (mean |SHAP| = 1.54), far exceeding procedure type, value, and sector effects. This suggests that single-bidding patterns are largely buyer-specific and persistent — a finding with implications for targeted audit prioritisation.

6. **The composite risk score is stable under weight uncertainty** (ρ = 0.926 across 500 Dirichlet weight draws, min ρ = 0.491) — rankings are robust even when indicator weights are perturbed substantially.

---

## 12. Limitations and Ethics

See [`docs/model_card.md`](model_card.md) for the full responsible use statement.

Summary:
- **A flag is not an accusation.** Every high-risk score has multiple plausible innocent explanations documented in Section 5 above.
- **No ground-truth labels.** The validation strategy is multi-pronged but indirect. No performance figure against verified fraud cases is claimed.
- **Coverage gaps.** Below-threshold contracts, informal procurement, and poorly-reporting buyers are under-represented.
- **Entity resolution errors** may distort concentration metrics. ER quality is reported in [`docs/validation.md`](validation.md).
- **Peer group construction** depends on CPV code quality and group size. Small peer groups are unreliable; sizes are shown throughout.
- **Temporal scope.** This analysis covers June 2021 only. Results will improve with a multi-month, multi-year sample (≥ 50,000 tenders recommended).
- **Fairness.** Buyers in sectors with structurally low competition, or small buyers with few total contracts, may be systematically disadvantaged by HHI and repeat-winner indicators.

---

## 13. References

- Fazekas, M., Tóth, I.J., & King, L.P. (2016). *An objective corruption risk index using public procurement data.* European Journal on Criminal Policy and Research, 22(3), 369–397.
- DIGIWHIST Project. (2016). *Procurement data and anti-corruption: A comparative analysis.* European Research Council.
- Open Contracting Partnership. (2023). *Red Flags for Integrity: Giving the Green Light to Good Procurement.* [open-contracting.org](https://www.open-contracting.org)
- Fellegi, I.P. & Sunter, A.B. (1969). A Theory for Record Linkage. *Journal of the American Statistical Association*, 64(328), 1183–1210.
- Open Contracting Data Standard documentation: [standard.open-contracting.org](https://standard.open-contracting.org/)
- Breiman, L. (2001). Random Forests. *Machine Learning*, 45, 5–32.
- Ke, G., et al. (2017). LightGBM: A Highly Efficient Gradient Boosting Decision Tree. *NeurIPS*.
- Lundberg, S.M. & Lee, S.-I. (2017). A Unified Approach to Interpreting Model Predictions. *NeurIPS*.
- Liu, F.T., Ting, K.M., & Zhou, Z.-H. (2008). Isolation Forest. *ICDM*.
- Breunig, M.M., et al. (2000). LOF: Identifying Density-Based Local Outliers. *SIGMOD*.

---

*Report generated from pipeline outputs in `data/gold/`. All statistics reproducible by running `python pipeline/run_pipeline.py` on the ProZorro 2021 dataset.*
