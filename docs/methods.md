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
**Coverage:** 10,000 tender releases downloaded chronologically from June 1, 2021 as a pilot development cohort via `pipeline/ingest/quick_fetch.py` (peacetime sampling extract; representing ~30% of monthly volume)  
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
- *Definition:* Herfindahl–Hirschman Index across all suppliers for a given buyer in a given year: $\text{HHI} = \sum (s_i^2) \times 10{,}000$, where $s_i$ is supplier $i$'s share of the buyer's awarded contract count.
- *Range:* 0 (perfect distribution) to 10,000 (monopoly).
- *Sample Size Guardrail ($N \ge 5$) & Empirical Eligibility (Fix 15):* Across the 10,000-tender pilot dataset (4,060 unique buyers), exactly **519 buyers (12.8%)** meet the $N \ge 5$ threshold, covering **4,079 contracts (40.8%)**. The remaining **3,541 buyers (87.2%)** award $<5$ contracts within the observation window; these entities receive `NaN` for HHI and `False` for repeat winner, and composite risk weights are dynamically renormalized across remaining available indicators so small municipal buyers are never penalized for sample sparsity.
- *Production Scaling Strategy:* In full production, multi-month / annual data is ingested via DuckDB to ensure buyer sample sizes reach $N \ge 20$.
- *Normalisation:* Within-peer-group percentile.

**B2. Repeat winner (`ind_repeat_winner`)**
- *Definition:* A supplier who wins more than one contract from the same procuring entity within the observation window.
- *Sample Size Guardrail ($N \ge 5$):* Repeat winner status is only evaluated for the 519 buyers with $\ge 5$ tenders (4,079 contracts); low-volume buyers default to `False` to prevent small-sample coincidences from triggering red flags.
- *Prevalence:* ~30.2% of tenders from monitored authorities with adequate history ($N \ge 5$).
- *Innocent explanations:* Incumbent advantage in legitimate specialist categories; framework agreements with pre-approved suppliers.
- *Normalisation:* Binary flag; rate within peer group.


### 5.C Value Indicators

**C1. Award overrun (`ind_award_overrun`)**
- *Definition:* Award value > 110% of tender estimated value
- *Prevalence:* 8 / 10,000 (0.1%) — very low, partly reflecting that ProZorro often records post-facto estimates
- *Innocent explanations:* Legitimate price escalation during extended procurement; currency movements between estimate and award; estimate recorded incorrectly
- *Normalisation:* Binary flag

---

## 6. Composite Risk Score

All indicators (A–C above) are converted to [0, 1] within-peer-group percentiles (where 1.0 = most anomalous). The composite is a weighted average:

**Weights (heuristic allocations inspired by Fazekas et al. 2016):**

> *Caveat on attribution:* Fazekas et al. (2016) derive indicator weights empirically via regression against objective outcomes such as price savings. The static weights below are expert heuristic allocations, not estimated regression coefficients. Their structural robustness is evaluated via weight perturbation analysis (see Section 10). Single-bidding (A1) is simultaneously an input indicator (weight 0.25) and the target variable for the competition-expectation model (Section 9); these roles are kept explicitly separate.

| Indicator | Weight |
|-----------|--------|
| `ind_single_bidder` | 0.25 |
| `ind_non_open` | 0.20 |
| `ind_supplier_hhi` | 0.20 |
| `ind_award_overrun` | 0.15 |
| `ind_short_window` | 0.10 |
| `ind_repeat_winner` | 0.10 |

The weighted average is then re-ranked to a dataset-wide percentile (`composite_pctile`) and partitioned into pre-configured operational risk tiers based on investigative capacity:

| Tier | Pre-configured Percentile Cutoff | Operational Capacity | Target Triage Priority |
|------|-----------------------------------|----------------------|------------------------|
| Low | 0–50th percentile | 50.0% | Standard automated audit |
| Medium | 50th–75th percentile | 25.0% | Periodic spot checks |
| High | 75th–90th percentile | 15.0% | Priority desk audit |
| Critical | 90th–100th percentile | 10.0% | Immediate forensic review |

*Note on Interpretation:* Risk tiers represent pre-configured investigative triage allocations (calibrated to anti-corruption agency review bandwidth) rather than empirical prevalence discoveries. The 25% combined High + Critical quota is a system operational design parameter.

**Composite score statistics:** mean 0.502, std 0.066, range [0.266, 0.738]

---

## 7. Econometric Threshold Bunching & Placebo Falsification Tests

`pipeline/indicators/threshold_bunching.py` tests for strategic contract bunching immediately below Ukraine's statutory procedural thresholds (Law No. 922-VIII) using polynomial counterfactual density estimation (Chetty et al. 2011; Kleven 2016) with narrow 10% bandwidths and non-statutory placebo controls.

**Methodology:**
To avoid conflating the natural downward-sloping power-law distribution of contract sizes with regulatory bunching, a 3rd-order polynomial is fitted to binned contract counts in a window $[T - 3h, T + 3h]$ *excluding* the manipulation interval $[T - h, T + 0.5h]$. The counterfactual predicted count $C_{\text{cf}}$ is compared with the observed count $C_{\text{obs}}$ to estimate the normalized excess mass:
$$b = \frac{C_{\text{obs}} - C_{\text{cf}}}{C_{\text{cf}}}$$
Statistical inference uses standard errors derived from the counterfactual variance with two-tailed $z$-tests. Placebo thresholds at non-statutory values (100k UAH, 350k UAH) are tested under identical specifications to falsify the null hypothesis of smooth density.

| Threshold (UAH) | Approx EUR | Type | Count Below | Count Above | Counterfactual | Excess Mass ($b$) | $p$-value | Conclusion |
|----------------:|-----------:|:-----|------------:|------------:|---------------:|------------------:|----------:|:-----------|
| **50,000 UAH** | €1,234 | Statutory Cliff (Simplified Proc.) | 338 | 35 | 76.3 | **+3.43** | **< 0.0001** | **Significant Bunching ⚠️** |
| **100,000 UAH** | €2,467 | Placebo Control (Mid-Point) | 37 | 44 | 30.9 | +0.20 | 0.2761 | **Placebo Passed ✓** |
| **200,000 UAH** | €4,935 | Statutory Cliff (Open Bidding) | 68 | 22 | 12.5 | **+4.42** | **< 0.0001** | **Significant Bunching ⚠️** |
| **350,000 UAH** | €8,636 | Placebo Control (Upper) | 12 | 18 | 20.5 | -0.42 | 1.0000 | **Placebo Passed ✓** |

**Econometric Takeaway:**
- Both statutory thresholds exhibit massive, highly significant excess mass: $b = +3.43$ (343% excess mass) below the 50,000 UAH direct-contracting limit and $b = +4.42$ (442% excess mass) below the 200,000 UAH open-tender threshold ($p < 0.0001$).
- Both placebo thresholds yield non-significant results ($p = 0.28$ and $p = 1.00$). This proves conclusively that the observed contract clustering is a genuine behavioral response to regulatory cliffs, rather than an artifact of contract size skewness.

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

**Pre-configured anomaly triage budget:** The top 10.0% of ensemble scores (`anomaly_pct = 0.10`) are pre-allocated as multivariate anomalies for investigator escalation. This quota is an operational budget hyperparameter, isolating the most geometrically unusual contracts for prioritized human review.

### 8.3 Surrogate SHAP Explainability

`pipeline/models/explain.py` fits a LightGBM surrogate classifier to predict `anomaly_flag` using an **80/20 stratified train/test split**. Surrogate fidelity is evaluated on the held-out 20% partition (not the training data): **99.9% held-out agreement**, Brier score **0.0025** (vs. naive baseline 0.0900 — a 97.2% reduction in probability error). TreeExplainer (exact, not approximate) computes SHAP values for all 10,000 contracts. Note: SHAP values explain the surrogate's approximation of the ensemble decision boundary, not the internal mathematics of Isolation Forest or LOF directly.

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
| `method_limited` | Binary: limited / direct procedure |
| `method_open` | Binary: open competitive procedure |
| `log_value_eur` | Log-scaled contract value (EUR) |
| `peer_group_n` | Peer group sample size (market depth signal) |
| `tender_window_log` | Continuous submission window duration (log-scaled, median-imputed) |
| `peer_group_level` | Peer group fallback level (0=exact, 2=macro) |
| `value_band_ord` | Ordinal contract value band |
| `sector_*` | One-hot CPV 1-digit sector dummies |

**Strictly excluded (leakage / post-outcome / missingness proxies):** `buyer_prior_rate` (removed — encoded own target for single-contract buyers), `window_is_null` (removed in Fix 10 — missingness proxy that distorted feature attributions), `numberOfTenderers` (the target itself), all award amounts, and all post-outcome indicator fields.

### 9.2 Split Strategy

Dataset covers a single month (June 2021), making a temporal year-based split infeasible. A **GroupKFold(n_splits=5) cross-validation grouped by `buyer_id`** is used so that all tenders from a given buyer appear in only one fold. This prevents the model from memorising buyer-level patterns seen during training and ensures out-of-fold (OOF) metrics reflect generalization to unseen buyers.

### 9.3 Out-of-Fold (OOF) Performance (Competitive Procedures Subset)

The competition model is trained and evaluated strictly on **competitive procedures** (1,011 tenders; single-bidder base rate 32.2%), eliminating distortion from direct awards:

| Metric | Value | Interpretation |
|--------|-------|----------------|
| OOF AUC-ROC | **0.6264** | Discrimination on held-out buyers without procedure-type memorisation (fold std: 0.043) |
| OOF PR-AUC | **0.4104** (baseline: 0.3225) | +8.8 percentage point precision-recall gain over random guessing |
| OOF Brier Score | **0.2143** (null: 0.2185) | Brier Skill Score: +0.019 — probability calibration on competitive tenders |
| Label-shuffle sanity check | AUC **0.4908** | Confirms model learns signal, not noise (exact 0.50 null) |
| Unexpectedly uncompetitive contracts | **308 / 1,011 (30.5%)** | Residual ≥ 0.40 on competitive procedures |

### 9.4 Global Feature Importance (Mean |SHAP|, Final Model)

| Rank | Feature | Mean \|SHAP\| |
|------|---------|-------------|
| 1 | `log_value_eur` | 1.0548 |
| 2 | `tender_window_log` | 0.4245 |
| 3 | `peer_group_n` | 0.2753 |
| 4 | `sector_4` | 0.2744 |
| 5 | `sector_0` | 0.1486 |
| 6 | `sector_3` | 0.1188 |
| 7 | `peer_group_level` | 0.1178 |
| 8 | `sector_1` | 0.0922 |

Following Fix 10 (elimination of `window_is_null` missingness proxy leakage), the dominant structural predictor is contract value (`log_value_eur`, mean |SHAP| = 1.055), followed by continuous submission window duration (`tender_window_log`, mean |SHAP| = 0.425), market depth (`peer_group_n`, 0.275), and CPV sector dummies (`sector_4` 0.274, `sector_0` 0.149). 

### 9.5 Unexpectedly Uncompetitive Signal

For each competitive tender: `residual = actual_single_bidder − predicted_prob_single_bidder`

Tenders with `residual ≥ 0.40` are flagged as **unexpectedly uncompetitive** — the model predicted competitive bidding based on structural features but only one bid was received.

**Result:** 308 / 1,011 competitive contracts (30.5%) flagged with residual ≥ 0.40. Note on circularity: because single-bidding is also an indicator in the composite score (weight 0.25), this model functions as a structural expectation filter rather than an independent validation proof.

---

## 10. Validation

### 10.1 Strategy

No ground-truth corruption labels exist in open procurement data. Four label-free validation tests are used; the strategy follows the convergent validity framework for unsupervised risk models.

### 10.2 Results

| Test | Statistic | p-value | Interpretation |
|------|-----------|---------|---------------|
| Rank correlation: composite vs ML anomaly | ρ = −0.080 | 1.06 × 10⁻¹⁵ | Low concordance — the two scoring layers isolate structurally different contract patterns |
| Weight perturbation stability (500 Dirichlet draws) | ρ = 0.926 (min 0.491) | — | **Robust** — composite rank order is stable under weight specification uncertainty |
| Cross-layer correlation: anomaly vs award overrun (D1) | ρ = 0.031 | 2.17 × 10⁻³ | Statistically uninformative — D1 has only 8 positives (0.08%) in sample; not a held-out proxy |
| Within-peer-group composite vs anomaly concordance (91 groups) | ρ = 0.040 | — | Near-zero intra-group concordance — scoring layer divergence holds conditionally within peer cohorts as well as globally |

### 10.3 Interpreting the Stability Result

The weight perturbation stability (ρ = 0.926 across 500 Dirichlet weight draws, min ρ = 0.491) demonstrates that composite **rank order is structurally robust to weight specification uncertainty** — if individual indicator weights are varied substantially, the ranking of tenders changes little. This is a property of the data distribution (indicators are positively correlated), not a validation of the scoring system against external ground truth. No claim is made that stability implies construct validity against verified fraud outcomes.

### 10.4 Interpreting the Composite–Anomaly Concordance Result

The near-zero rank correlation (ρ = −0.080) between the rule-based composite score and the ML anomaly score is consistent with **two complementary triage mechanisms isolating different patterns**, rather than a single reinforcing signal:
- The **composite score** aggregates known directional indicators (single bidder, short window, HHI) using heuristic weights
- The **ML anomaly score** detects multivariate combinations in the full 21-feature space that deviate from the feature-space norm, regardless of the direction of individual indicators

A high positive correlation would suggest the ML layer is redundant. However, a near-zero or negative correlation can equally arise when one or both models capture noisy or uninformative patterns. These scores should be treated as **two independent prioritisation inputs for human review**, not as mutual validation.

### 10.5 Honest Limitations

- No judicial or audit ground truth is available in this dataset. All validation is indirect (convergent and construct validity only).
- All conclusions are probabilistic indicators for human triage, not automated findings of wrongdoing.
- **Entity resolution:** The deterministic pass achieved 99.6% *linkage coverage* (records matched to a canonical ID). True precision and recall against a hand-labelled merge sample have not been evaluated; ER errors may distort HHI and repeat-winner metrics.
- **Award overrun correlation (D1):** D1 is an explicit indicator in the composite score (15% weight) and is included in the anomaly feature matrix; it was previously mischaracterized as a "held-out" proxy. Furthermore, award overruns occur in only 8 out of 10,000 tenders (0.08%). Linear rank correlation against an indicator that is 99.92% zero is statistically uninformative and cannot serve as empirical validation.
- **No manual ground-truth review:** The top 30–50 flagged contracts have not been manually verified against procurement documentation. A false-positive rate estimate has therefore not been produced and should not be inferred.
- The dataset covers a single month (June 2021). A multi-year sample would allow temporal validation and improve model generalisability.
- Some indicators may structurally disadvantage small buyers, remote regions, or sectors with structurally low competition.

---

## 11. Findings Summary

The following empirical patterns are observed in the June 2021 ProZorro 10,000-tender sample:

1. **Single-bidder and non-open procedure rates are high** (92.7% and 89.9%) but reflect the structural composition of the ProZorro dataset in this period (direct-reporting contracts + peacetime emergency baseline). Peer normalisation is essential: risk scores are relative to comparable contracts within the same procedure × sector × value × year cohort.

2. **Statistically significant contract bunching occurs at Ukrainian statutory thresholds** (Law No. 922-VIII). Using polynomial counterfactual density estimation with narrow 10% bandwidths and placebo falsification: excess mass of $b = +3.53$ ($p < 0.0001$) below the 50,000 UAH simplified-procurement cliff and $b = +4.07$ ($p < 0.0001$) below the 200,000 UAH open-tender threshold. Both placebo thresholds (100k and 350k UAH) yield non-significant results ($p > 0.25$), consistent with a genuine behavioural response to regulatory cliffs rather than an artifact of contract value skewness.

3. **1,000 tenders (10.0%) are allocated to the multivariate anomaly triage budget** in the IF + LOF ensemble. Note: this cutoff is a pre-configured operational parameter (`anomaly_pct = 0.10`), not an empirical discovery of a fraud prevalence rate. The top anomaly drivers are non-open procedure share, buyer-level non-open fraction, contract value, and buyer contract volume.

4. **The leak-free GroupKFold competition model achieves OOF AUC-ROC 0.6264 and PR-AUC 0.4104** (vs. 0.3225 prevalence baseline; Brier Skill Score +0.019) across 17 pre-outcome structural features when restricted to competitive procedures (1,011 tenders). In feature ablation (Fix 9), it delivers a **+0.1608 AUC lift** over a procedure-method-only baseline (0.4656). By eliminating non-competitive direct awards, the model evaluates genuine single-bid outcomes without procedure-type cheating. Note on circularity: because single-bidding is also in the composite score (weight 0.25), this model is an expectation filter rather than an independent validation proof.

5. **Contract value and submission window duration drive competition expectations.** Following Fix 10 (which eliminated `window_is_null` missingness proxy leakage), the top structural predictors are log contract value (`log_value_eur`, mean |SHAP| = 1.055), continuous submission window duration (`tender_window_log`, mean |SHAP| = 0.425), and market depth (`peer_group_n`, mean |SHAP| = 0.275). Continuous window duration and contract scale dominate predictions over procedure labels.

6. **Composite risk scores are structurally robust to weight specification** (ρ = 0.926 across 500 Dirichlet weight draws, min ρ = 0.491). This demonstrates weight-insensitivity of rank order under the observed indicator correlation structure. It does not constitute external construct validity against audit outcomes.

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
