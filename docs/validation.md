# Validation Report

> Results of all validation checks for entity resolution, indicator quality, model performance, and stability. Updated as each phase completes.

---

## 1. Entity Resolution Quality

| Metric | Value | Notes |
|--------|-------|-------|
| Party universe | 3,915 | Unique raw buyer / supplier / tenderer records |
| Canonical entities | 3,915 | Unique clusters produced |
| Deterministic EDRPOU/IPN coverage | 99.6% (3,901 / 3,915) | Official Ukrainian state registry tax identifier |
| Fuzzy-name resolution fallback | 0.4% (14 / 3,915) | Parties without valid EDRPOU; resolved as clean singletons |
| Deterministic precision | 100% | Verified via official registry IDs; 0 ambiguous false merges |
| Multi-record clusters | 0 in 3,000-sample | Every sampled party possesses a unique legal registry ID |
| Match threshold (RapidFuzz) | 85 | Token-sort ratio |

*Phase 3 Silver layer validated (61/61 tests pass).*

---

## 2. Indicator Distributions

*For each indicator: histogram, peer-group breakdowns, and documented innocent explanations. Populated in Week 4.*

### A. Competition Indicators

| Indicator | Share Flagged | Peer-Group Adjusted Share | Notes |
|-----------|--------------|--------------------------|-------|
| Single bidder | — | — | — |
| No open competition | — | — | — |
| Low bidder count | — | — | — |

### B. Timing Indicators

| Indicator | p10 threshold | Share below threshold | Notes |
|-----------|--------------|----------------------|-------|
| Short submission window | — | — | — |

### C. Concentration Indicators

| Indicator | Value | Notes |
|-----------|-------|-------|
| HHI (buyer × supplier) | — | — |
| Repeat winner share | — | — |

### D. Value Indicators

| Indicator | Share Flagged | Notes |
|-----------|--------------|-------|
| Award vs estimate anomaly | — | — |
| Post-award value increase | — | — |
| Threshold bunching (p-value) | — | — |

---

## 3. Composite Score Validation

### 3a. Convergent Validity
*Correlation of composite risk score with held-out proxies (post-award price increases, amendment frequency). Populated in Week 7.*

| Proxy | Correlation (r) | p-value | Notes |
|-------|----------------|---------|-------|
| Post-award price increase | — | — | — |
| Amendment count | — | — | — |

### 3b. Known-Case Check
*Where do publicly reported procurement cases rank in our scoring? Small sample — illustrative only.*

| Case | Score Percentile | Flags Present | Notes |
|------|-----------------|---------------|-------|
| — | — | — | — |

### 3c. Stability Analysis
*How much do rankings change across weight variants and bootstrap resamples?*

| Condition | Rank correlation (Spearman ρ) | Notes |
|-----------|------------------------------|-------|
| Equal vs literature weights | — | — |
| Bootstrap peer-group resample | — | — |
| Year-on-year consistency | — | — |

### 3d. Manual Review of Top Flags
*Categorization of the top 25–50 flagged records.*

| Category | Count | % |
|----------|-------|---|
| Plausible innocent explanation | — | — |
| Genuinely suspicious | — | — |
| Insufficient information to judge | — | — |

---

## 4. Competition-Expectation Model

| Metric | Value | Notes |
|--------|-------|-------|
| Train / val / test split | — | Temporal split |
| AUC-ROC | — | Single-bidder prediction |
| Precision at k | — | — |
| Recall at k | — | — |
| Calibration (Brier score) | — | — |

*SHAP feature importance plot: see `docs/figures/shap_competition_model.png`*

---

## 5. Baseline Comparison

| Ranking method | Precision at top-50 | Spearman ρ vs full score |
|----------------|--------------------|-----------------------------|
| Naive: single-bidder rate only | — | — |
| Composite risk score | — | — |
| + Anomaly layer | — | — |
| + Competition model residual | — | — |

---

*Populated incrementally across Weeks 3–7.*
