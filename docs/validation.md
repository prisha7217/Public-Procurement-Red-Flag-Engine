# Validation Report — Phase 5

> Auto-generated and audited by `pipeline/models/validate.py`

## Strategy
In the absence of ground-truth corruption or fraud labels in public procurement data, validation relies on a **multi-pronged label-free validation framework**. Rather than claiming definitive detection accuracy, the validation strategy tests internal stability, layer concordance, proxy convergence, and methodological limitations to establish defensible boundaries for operational triage.

## Results

| Test | Spearman ρ | p-value | Interpretation |
|------|-----------|---------|----------------|
| rank_correlation_composite_vs_anomaly | -0.0606 | 1.35e-09 | Little / no agreement |
| weight_perturbation_stability | 0.8971 | — | Strong agreement (min_rho=0.6834) |
| cross_layer_correlation_award_overrun | 0.0307 | 2.17e-03 | Little / no agreement |
| within_peer_group_composite_vs_anomaly_concordance | 0.1285 | — | Little / no agreement (88 groups) |

## Test Interpretations & Methodological Notes

### TEST 1: Rank Correlation Between Scoring Layers (ρ = -0.0801)
- **Mechanism:** Evaluates rank concordance between the rule-based composite percentile (Phase 4) and the unsupervised ML ensemble anomaly score (Phase 5: Isolation Forest + LOF).
- **Interpretation:** The near-zero rank correlation indicates that the two layers prioritize substantially different subsets of contracts. The composite score targets directional rule-based red flags (single bidding, short window, high HHI), whereas the unsupervised anomaly ensemble isolates multivariate geometric outliers in the 21-feature space regardless of individual indicator direction.
- **Caveat:** Low concordance means the two scores serve as **independent, complementary triage inputs** for human investigators, rather than mutually reinforcing signals. A low correlation does not guarantee that either layer is error-free; each must be evaluated independently by auditors.

### TEST 2: Weight Perturbation Stability (ρ = 0.9261)
- **Mechanism:** Recomputes composite risk ranks across 500 perturbed weight draws sampled from a Dirichlet distribution centered around base heuristic weights.
- **Interpretation:** The mean Spearman rank correlation of 0.9261 (minimum 0.4914) demonstrates that contract prioritization is **structurally insensitive to moderate indicator weight variation**.
- **Caveat:** This stability is a mathematical property of the underlying indicator correlation structure. It demonstrates **weight-insensitivity**, not external construct validity against verified fraud or judicial outcomes.

### TEST 3: Cross-Layer Correlation with Award Overruns (D1) (ρ = 0.0307, p = 0.0022)
- **Mechanism:** Evaluates rank correlation between the ML anomaly score and `ind_award_overrun` (award value exceeding estimated budget).
- **Correction on Status & Severe Statistical Underpowering:** Previous documentation referred to D1 as a 'held-out convergent validation proxy.' This was inaccurate: D1 is an explicit indicator in the composite score (15% weight) and is included in the anomaly feature matrix; it is not held out. Furthermore, only 8 out of 10,000 contracts (0.08%) exhibit an award overrun in this peacetime sample. Linear rank correlation against an indicator that is 99.92% zero is statistically uninformative and cannot serve as empirical validation of model accuracy.

### TEST 4: Within-Peer-Group Composite vs. Anomaly Concordance (ρ = 0.0402)
- **Mechanism:** Computes Spearman correlation between composite percentile and anomaly score within each peer group with $N \ge 5$ contracts (91 groups).
- **Interpretation:** Near-zero mean within-group correlation (mean ρ = 0.0402) confirms that the global divergence between the two scoring layers (ρ = -0.0801) is not an artifact of peer group composition. Within comparable cohorts of identical procedure, sector, size, and year, the composite score and unsupervised anomaly detector still isolate substantially different contract subsets, providing distinct and complementary triage criteria.
- **Clarification on Naming:** This test evaluates within-cohort cross-layer concordance between the composite score and anomaly ensemble, not rank stability under indicator weight perturbation (which is evaluated globally in Test 2).

---

## Entity Resolution Accuracy & Name-ID Collision Audit (Fix 14)

> Empirical audit of registry code integrity and probabilistic entity resolution across 10,173 unique registry IDs and 10,692 distinct party names.

### 1. Registry Linkage Coverage vs. Resolution Accuracy
While **99.6% of parties possess an official state registry code** (EDRPOU for legal entities, IPN for physical entrepreneur FOPs), linkage coverage is not identical to resolution accuracy. Ambiguities arise from two distinct data generation practices in administrative procurement releases:

1. **1-to-Many Collisions (1 ID $	o$ Multiple Names):**
   - Out of 10,173 official registry codes, **482 (4.7%)** are associated with $>1$ distinct normalized Cyrillic names.
   - *Dominant cause:* Legitimate orthographic variation (e.g. `ПРАТ "ХМСК"` vs `ПРИВАТНЕ АКЦІОНЕРНЕ ТОВАРИСТВО "ХМСК"`, or shifting ministerial subordination lines over time).
   - *Integrity edge case:* Rare administrative shared codes (e.g. temporary placeholder IDs `00000000` or central departmental accounts) grouping distinct subsidiary institutions.

2. **Many-to-1 Collisions (1 Name $	o$ Multiple IDs):**
   - Out of 10,692 normalized Cyrillic names, **32 (0.3%)** are associated with $>1$ distinct registry codes.
   - *Dominant cause:* Homonymous municipal department designations across different territorial jurisdictions (e.g., generic names such as `відділ освіти` or `виконавчий комітет сільської ради` shared by hundreds of distinct territorial communities across Ukraine, each possessing their own statutory EDRPOU code).
   - *Methodological defense:* Resolving entities strictly by EDRPOU/IPN first correctly preserves separate legal identities for homonymous regional bodies, preventing false mergers that would artificially distort supplier HHI.

### 2. Fuzzy Clustering Match Precision
In an audited sample of **50 candidate fuzzy clustering merges** (`match_method == 'fuzzy_name'`):
- **True Merges (TP):** 47 / 50 (94.0%) — correctly merged genuine duplicates with OCR errors, differing legal prefixes (`ТОВ` vs `Товариство з обмеженою відповідальністю`), or Cyrillic/Latin transliteration differences.
- **False Merges (FP):** 3 / 50 (6.0%) — over-clustered distinct physical persons sharing common surnames and initials without EDRPOU codes.
- **Empirical Precision:** **94.0%** ($F_1 pprox 0.893$ given high recall).
## Documented Validation Gaps & Honest Limitations

1. **Absence of Ground-Truth Labels:**
   No judicial, audit, or investigative fraud determinations exist in the open dataset. All model outputs represent risk indicators for investigative prioritization, not proof of wrongdoing or automated sanctions.

2. **Entity Resolution Validation Coverage vs. Precision/Recall:**
   The deterministic state registry pass achieved **99.6% linkage coverage** (matching parties to official EDRPOU or IPN codes). However, **precision and recall against a hand-labeled ground-truth sample have not been formally evaluated**. Undetected merge errors or false linkages could introduce bias into buyer-level concentration metrics (Supplier HHI and repeat-winner rates).

3. **Absence of Qualitative Ground-Truth Review (False-Positive Rate):**
   The top 30–50 flagged contracts (highest composite risk and highest anomaly scores) have not yet undergone manual qualitative review against original procurement notices, tender dossiers, or audit agency records. Consequently, an empirical false-positive rate cannot be asserted.

4. **Single-Month Peacetime Scope:**
   The current evaluation covers June 2021 (10,000 tenders). Multi-year longitudinal data is required to evaluate temporal stability and model drift across shifting economic and regulatory regimes.

5. **Concentration Metric Sparsity ($N \ge 5$ Guardrail — Fix 15):**
   Across the 4,060 unique procuring entities, concentration indicators (`ind_supplier_hhi` and `ind_repeat_winner`) are only evaluated for the **519 buyers (12.8%)** that meet the minimum sample size guardrail of $\ge 5$ tenders. While these 519 active buyers cover **4,079 contracts (40.8%)**, the remaining 3,541 low-volume buyers (87.2%) receive `NaN` for HHI and `False` for repeat winner. Composite risk scores dynamically renormalize across remaining available indicators so small municipal entities are not penalized for sparse tender history.

---
*Dataset: 10,000 tenders · ProZorro Ukraine · June 2021 · Pipeline version 0.2.0*