# Comprehensive Audit Remediation Specification & Action Plan

**Project:** Public Procurement Red-Flag Engine  
**Dataset:** Ukraine ProZorro Peacetime Sample (June 2021, 10,000 tenders)  
**Date:** 2026-10-19  
**Status:** Actionable Implementation Blueprint  

---

## Executive Summary

This document provides an itemized, rigorous specification of all required fixes across the codebase, documentation, and evaluation pipeline. It directly addresses:
1. **Critical contradictions** between the codebase ground-truth, audit logs, and `README.md`.
2. **Misleading validation metrics** (specifically the misnamed within-peer-group stability test).
3. **Tier 1 methodological changes** (restricting competition modeling to competitive procedures, adding an ablation baseline, eliminating proxy leakage).
4. **Tier 2 high-leverage empirical enhancements** (qualitative contract review, two-sided p-value fix, entity resolution collision audit, buyer eligibility reporting).
5. **Academic tone calibration and overclaim removal**.

---

# Part 1: Critical Contradictions Between Code & Documentation

### Fix 1: Competition Model Feature List (Stale README vs. Code Reality)
- **What needs to be fixed:** In [`README.md`](../README.md#L107), the feature list for the competition model claims it uses *"buyer historical rate"*.
- **Why it needs to be fixed:** In the code ([`pipeline/models/competition.py`](../pipeline/models/competition.py#L196-L209)), `buyer_prior_rate` was already completely removed to eliminate target leakage. Claiming the model uses buyer historical rate directly contradicts the audit log, the code docstring, and the zero-leakage remediation.
- **How to fix:**
  - Update [`README.md`](../README.md#L107) to list the actual features present in the code:
    `procedure type (method dummies), CPV 1-digit sector, value band, log contract value, log submission window duration, and peer group market depth`.
  - Add an explicit note in [`docs/methods.md`](methods.md) and [`README.md`](../README.md) confirming that buyer historical rates are excluded.

---

### Fix 2: Award Overrun (D1) Held-Out Status Contradiction
- **What needs to be fixed:** Documentation describes `ind_award_overrun` as a *"held-out convergent validation proxy"*, while simultaneously listing it as an indicator in the composite score with a 0.15 weight.
- **Why it needs to be fixed:** If an indicator is given a 15% weight in [`pipeline/indicators/composite_score.py`](../pipeline/indicators/composite_score.py#L61) and is included in the feature matrix in [`pipeline/models/features.py`](../pipeline/models/features.py#L82), it is **not held out**. Correlating it with model scores is circular, not independent convergent validity. Furthermore, only 8 out of 10,000 tenders (0.08%) exhibit an award overrun in this peacetime sample, making the metric statistically uninformative.
- **How to fix:**
  - Cease calling D1 a "held-out validation proxy" across all documentation ([`README.md`](../README.md), [`docs/validation.md`](validation.md), [`docs/methods.md`](methods.md), [`pipeline/models/validate.py`](../pipeline/models/validate.py)).
  - Transparently state: *"Award overrun (D1) is an indicator in the composite score (15% weight). In this single-month sample, only 8 contracts (0.08%) exceeded estimates. Cross-layer correlation with anomaly scores is near-zero (ρ = 0.0307, p = 0.0022), reflecting severe statistical underpowering due to near-zero base rate rather than convergent validation."*

---

### Fix 3: Competition Residual "Independence" Claim & Circularity
- **What needs to be fixed:** [`README.md`](../README.md#L107) states: *"This signal is independent of the composite score."*
- **Why it needs to be fixed:** Single-bidding (`ind_single_bidder`) is the target variable of the competition model AND carries a 25% weight in the composite score. Because both mechanisms share the single-bidder outcome, claiming statistical independence is false.
- **How to fix:**
  - Replace *"This signal is independent of the composite score"* with:
    *"While single-bidding is an input to the composite score (25% weight), the competition model predicts expected competition from pre-outcome structural features alone. Flagging large positive residuals (actual single-bid where competition was structurally expected) isolates an unexpected uncompetitiveness signal rather than an independent validation proof."*

---

### Fix 4: Peer-Group Taxonomy Granularity (1-Digit vs. 2-Digit CPV)
- **What needs to be fixed:** [`README.md`](../README.md#L95) defines peer groups as using `1-digit CPV sector`, but [`README.md`](../README.md#L31) lists `46 CPV 2-digit sector groups`.
- **Why it needs to be fixed:** Internal contradiction. In the code ([`pipeline/indicators/peer_groups.py`](../pipeline/indicators/peer_groups.py#L121)), Level 0 (finest cohort) uses **2-digit CPV** (`cpv_2digit`, 46 sectors). Level 1 fallback uses 1-digit CPV.
- **How to fix:**
  - Standardize definition across [`README.md`](../README.md) and [`docs/methods.md`](methods.md):
    *"Level 0 peer groups are defined by procurement method × 2-digit CPV sector (46 classes) × value band × calendar year (97.0% coverage), falling back to 1-digit CPV at Level 1 for small cohorts."*

---

### Fix 5: Test Count Discrepancies (Stale References to 207 Tests)
- **What needs to be fixed:** [`README.md`](../README.md#L179) and [`README.md`](../README.md#L237) state `207 tests`, whereas the badge and test suite have **213 tests**.
- **Why it needs to be fixed:** Reviewers checking repo structure see inconsistent test totals.
- **How to fix:**
  - Update lines 179 and 237 of [`README.md`](../README.md) to `213 pytest tests across all layers`.

---

### Fix 6: Econometric Attribution ("McCrary-Style" vs. Chetty/Kleven)
- **What needs to be fixed:** [`README.md`](../README.md#L84) describes Stage 10 as *"McCrary-style bunching test"*.
- **Why it needs to be fixed:** McCrary (2008) is a regression discontinuity test for density discontinuity at a boundary using local linear smoothing. What the pipeline implements is a **Chetty et al. (2011) / Kleven (2016) polynomial counterfactual bunching estimator**, which fits a global polynomial excluding the manipulation window and estimates excess mass ($b$).
- **How to fix:**
  - Re-label Stage 10 in [`README.md`](../README.md), [`docs/methods.md`](methods.md), and [`docs/threshold_bunching.md`](threshold_bunching.md) as:
    *"Chetty/Kleven polynomial counterfactual bunching estimator with placebo controls"*.

---

# Part 2: Validation Misinterpretation & Renaming

### Fix 7: Clarify & Rename "Within-Peer-Group Rank Stability"
- **What needs to be fixed:** The test named `peer_group_rank_stability` reported $\rho = 0.0402$ and was explained as *"expected."*
- **Why it needs to be fixed:** In the code ([`pipeline/models/validate.py`](../pipeline/models/validate.py#L206-L224)), this test does **NOT** measure rank stability under weight perturbation within groups. It measures `spearman(grp["composite_pctile"], grp["anomaly_score"])` — i.e., the **correlation between the Composite Score and the ML Anomaly Score within peer groups**.
  - A reviewer reasonably assumed that intra-group weight stability had collapsed to near-zero ($\rho = 0.04$).
  - In reality, because the global rank correlation between composite and anomaly scores is $\rho = -0.08$, their correlation within groups is naturally $\rho \approx 0.04$.
- **How to fix:**
  - Rename the test in [`pipeline/models/validate.py`](../pipeline/models/validate.py), [`docs/validation.md`](validation.md), and [`README.md`](../README.md) to:
    `within_peer_group_composite_vs_anomaly_concordance`.
  - Document explicitly:
    *"This test evaluates whether the rule-based composite score and the ML anomaly score rank tenders similarly within peer groups. The near-zero mean correlation (ρ = 0.0402 across 91 groups) confirms that within-group anomaly rankings do not simply mirror within-group composite rankings. The two models prioritize different contracts both globally and locally."*

---

# Part 3: Tier 1 Mandatory Methodological Fixes (Code Required)

### Fix 8: Restrict Competition Model & Single-Bidder Residuals to Competitive Procedures
- **What needs to be fixed:** Currently, `pipeline/models/competition.py` trains on all 10,000 tenders, of which ~89.9% are non-competitive direct procedures (`reporting`, `negotiation`, `direct`).
- **Why it needs to be fixed:**
  - Under Ukrainian procurement law (Law No. 922-VIII), non-competitive direct reporting contracts *legally have only one participant* (99.5% single-bidder rate).
  - Training a machine learning model to predict single bidding on a dataset dominated by direct awards means the model is primarily learning: *"Is this procedure open or direct?"*
  - The true research question is: **"When a tender is put out for competitive bidding, does it attract only a single bidder (uncompetitive outcome / potential bid suppression)?"**
- **How to fix:**
  1. In [`pipeline/models/competition.py`](../pipeline/models/competition.py), filter the dataset prior to training and residual evaluation to competitive procedures only:
     ```python
     COMPETITIVE_METHODS = ["open", "belowThreshold", "aboveThresholdUA", "aboveThresholdEU", "competitiveDialogue"]
     comp_df = df[df["procurement_method"].isin(COMPETITIVE_METHODS)].copy()
     ```
     *(This subset contains approximately 1,011 tenders).*
  2. Re-train the LightGBM classifier with `GroupKFold(n_splits=5)` by `buyer_id` on this competitive subset.
  3. Evaluate Out-of-Fold (OOF) AUC-ROC, PR-AUC, and Brier Score strictly on competitive tenders.

---

### Fix 9: Add Method-Only Baseline & Feature Ablation Suite
- **What needs to be fixed:** The competition model does not compare its performance against a simple procedure-type baseline.
- **Why it needs to be fixed:** Even within competitive tenders, different procedures exist (e.g., `belowThreshold` vs `aboveThresholdUA`). Reviewers need proof of what non-procedural features (contract value, CPV sector, submission window, market depth) add beyond procedure type alone.
- **How to fix:**
  1. In [`pipeline/models/competition.py`](../pipeline/models/competition.py), train two models side-by-side using the exact same GroupKFold splits:
     - **Baseline Model:** Features = procedure type one-hot dummies only.
     - **Full Structural Model:** Features = procedure type + CPV sector + log value + window duration + peer group depth.
  2. Report ablation metrics in [`docs/competition_eval.md`](competition_eval.md) and [`README.md`](../README.md):
     - Baseline PR-AUC vs. Full Model PR-AUC.
     - Baseline Brier Score vs. Full Model Brier Score.
     - Positive Class Prevalence Baseline (prevalence of single bidding in competitive tenders).

---

### Fix 10: Eliminate Proxy Leakage in the Competitive Feature Matrix
- **What needs to be fixed:** In the full dataset, `window_is_null` was 100% correlated with direct awards (direct awards have no tender submission window).
- **Why it needs to be fixed:** In competitive tenders, `tenderPeriod.startDate` and `endDate` are 100% complete (passed in audit). Retaining `window_is_null` could introduce noise or residual procedural leakage.
- **How to fix:**
  - Verify feature distributions within the competitive subset:
    - `tender_window_log`: continuous duration in calendar days.
    - `log_value_eur`: continuous tender value.
    - `peer_group_n`: competitive cohort size.
  - Drop `window_is_null` if variance is zero within competitive procedures.

---

### Fix 11: Regenerate "Unexpectedly Uncompetitive" List & Drop 125 Figure
- **What needs to be fixed:** The figure of **125 unexpectedly uncompetitive contracts (1.25%)** was estimated from the model trained on all 10,000 tenders.
- **Why it needs to be fixed:** Once the model is properly trained exclusively on competitive procedures, the residuals ($\text{actual} - \text{predicted}$) must be recomputed on that competitive subset.
- **How to fix:**
  - Drop the "125" figure from all documentation until recomputed.
  - Compute residuals on the competitive subset: `residual = actual_single_bidder - predicted_prob`.
  - Re-apply threshold (e.g. `residual >= 0.40`) to generate the new, mathematically defensible candidate triage list.

---

# Part 4: Tier 2 High-Leverage Empirical Enhancements

### Fix 12: Qualitative Review of 40 Contracts (The Missing Ground-Truth Check)
- **What needs to be fixed:** The engine flags contracts mathematically, but no qualitative review has been performed to inspect what these tenders actually represent.
- **Why it needs to be fixed:** Reviewers repeatedly ask: *"What fraction of flags are genuine risks vs. benign administrative edge cases?"* Conducting a structured manual review of a sample bridges data science and domain reality.
- **How to fix:**
  1. Write a sampling script [`pipeline/models/qualitative_review_sample.py`](../pipeline/models/qualitative_review_sample.py) drawing:
     - 10 contracts from the top Composite Risk tier (`risk_tier == 'Critical'`).
     - 10 contracts from the top Multivariate Anomaly tier (`anomaly_flag == True`).
     - 10 contracts from the top Competition Residual list (`residual >= 0.40`).
     - 10 random unflagged control contracts (`risk_tier == 'Low'`).
  2. Inspect contract title, CPV description, value, procuring entity, awardee, and procedure.
  3. Categorize into a structured table in [`docs/validation.md`](validation.md):
     - **Plausible Innocent Explanation** (e.g., specialized medical apparatus with sole licensed domestic importer, standardized utility supply).
     - **Unclear / Data Reporting Practice** (insufficient tender notice detail).
     - **Elevated Integrity Concern** (rushed 2-day window for generic commodity, repeated high-value contract split below 200k UAH).
  4. Report the resulting fractions honestly.

---

### Fix 13: Two-Sided $p$-Value Bug Fix in Econometric Bunching
- **What needs to be fixed:** In [`pipeline/indicators/threshold_bunching.py`](../pipeline/indicators/threshold_bunching.py#L125), the 350,000 UAH placebo threshold reports $z = -2.17$ with $p = 1.0000$.
- **Why it needs to be fixed:** Standard normal CDF evaluation was using a one-sided upper tail `1 - norm.cdf(z)`. Because $z = -2.17$, $1 - \Phi(-2.17) = 0.985 \approx 1.0000$. A proper two-sided hypothesis test checks deviation in either direction: $2 \times (1 - \Phi(|z|))$. For $z = -2.17$, the two-sided $p$-value is **$0.0300$**.
- **How to fix:**
  - Update calculation in `pipeline/indicators/threshold_bunching.py`:
    ```python
    p_value = float(2.0 * (1.0 - stats.norm.cdf(abs(z_stat))))
    ```
  - Re-run and update reporting: state that the 350k UAH placebo exhibits a slight deficit of contracts below the cutoff ($b = -0.42, p = 0.0300$), confirming no positive bunching cliff.

---

### Fix 14: Entity Resolution Accuracy & Name-ID Collision Audit
- **What needs to be fixed:** Documentation currently conflates **linkage coverage** (99.6% having an ID) with **resolution accuracy**.
- **Why it needs to be fixed:** State registry IDs can have dirty data: multiple distinct company names mapped to one registry code (e.g. parent-subsidiary shared codes or placeholder `00000000`), or one company name mapped to multiple codes due to typos.
- **How to fix:**
  1. Run a script auditing `data/processed/parties.parquet` and `entities.parquet`:
     - Count **1-to-Many Collisions:** Count of official registry codes associated with $>1$ distinct normalized Cyrillic name.
     - Count **Many-to-1 Collisions:** Count of normalized company names associated with $>1$ distinct registry code.
  2. Hand-audit a sample of 50 fuzzy RapidFuzz matches from `entity_audit.parquet`:
     - Count True Merges vs False Merges.
     - Report empirical precision: *"In a hand-audited sample of 50 fuzzy clustering merges, precision was X%."*
  3. Document in [`docs/validation.md`](validation.md).

---

### Fix 15: Exact Reporting of Buyer Eligibility for Concentration Metrics
- **What needs to be fixed:** Documentation does not report how many buyers meet the minimum sample size guardrail ($N \ge 5$ tenders).
- **Why it needs to be fixed:** Readers need to know how much of the dataset concentration metrics actually cover.
- **How to fix:**
  - State the exact empirical statistics calculated from `tenders_gold.parquet`:
    - Total unique buyers: **4,060**.
    - Buyers with $\ge 5$ tenders: **519 (12.8%)**.
    - Contracts covered by eligible buyers: **4,079 (40.8%)**.
    - Buyers with $< 5$ tenders: **3,541 (87.2%)** — receive `NaN` for HHI and `False` for repeat winner, with composite weights dynamically renormalized.

---

### Fix 16: Document Sample Selection Mechanism
- **What needs to be fixed:** [`README.md`](../README.md#L29) calls the dataset *"Full sample"*, which implies all tenders in June 2021.
- **Why it needs to be fixed:** 10,000 tenders is an ordered extract from June 1, 2021, not the full monthly volume of Ukraine ProZorro (~30,000+ tenders).
- **How to fix:**
  - Update [`README.md`](../README.md) and [`docs/methods.md`](methods.md):
    *"Dataset: 10,000 tender releases downloaded chronologically from June 1, 2021 as a pilot development cohort via `pipeline/ingest/quick_fetch.py`."*

---

# Part 5: Tone Softening, Overclaim Removal & README Overhaul

### Fix 17: Global Tone Softening (Items 12–18)
- **What needs to be fixed:** Hyperbolic phrases remain across [`README.md`](../README.md) and markdown files.
- **Why it needs to be fixed:** Elevates the project to graduate-level statistical maturity.
- **Replacements:**
  1. *"Significant regulatory avoidance"* $\to$ **"Excess mass consistent with threshold-responsive behavior"**
  2. *"Falsification passed (no false positives)"* $\to$ **"No excess mass observed at placebo thresholds"**
  3. *"Leak-free / Certified leak-free"* $\to$ **"No leakage detected in GroupKFold buyer-split and label-shuffle checks"**
  4. *"100% test certification"* $\to$ **"213 automated tests passing"**
  5. *"35.2% calibration skill gain"* $\to$ **"+0.3517 Brier Skill Score (probabilistic accuracy gain over naive baseline)"**
  6. *"Full explainability via TreeSHAP"* $\to$ **"Surrogate explainability via TreeSHAP"** (with explicit note that it explains the surrogate approximation of the ensemble)
  7. *"Actionable shortlist"* $\to$ **"Candidate triage queue (pending qualitative review)"**

---

### Fix 18: Add Comprehensive "Methodological Limitations" Section to README
- **What needs to be fixed:** [`README.md`](../README.md) currently lacks an explicit, prominent Limitations section.
- **Why it needs to be fixed:** Top-tier data science repositories display limitations prominently to demonstrate scientific integrity.
- **How to fix:** Add a dedicated `## Methodological Limitations & Responsible Use` section to [`README.md`](../README.md) covering:
  1. **Absence of Ground-Truth Labels:** Scores are investigative triage flags, not legal accusations.
  2. **Pilot Sample Scope:** Single-month cross-sectional cohort (June 2021, 10k tenders). Multi-year scaling required for temporal drift.
  3. **High Market Baseline:** 92.7% single-bidder rate is heavily structural (reporting categories). Peer normalization partly controls for this, but restricting competition modeling to competitive tenders is required.
  4. **Entity Resolution Coverage vs. Accuracy:** 99.6% linkage coverage; precision/recall on fuzzy merges audited on sample.
  5. **Concentration Metric Sparsity:** Valid strictly for the 519 buyers (12.8%) with $\ge 5$ tenders.
  6. **Within-Peer-Group Concordance:** Composite score and anomaly ensemble exhibit near-zero agreement ($\rho \approx 0.04$ within groups), functioning as independent triage queues.

---

# Part 6: Execution Roadmap

| Step | Action Item | Target Files | Estimated Runtime |
|:---:|---|---|:---:|
| **1** | Resolve README contradictions (Fixes 1–6, 15–18) | `README.md`, `docs/methods.md` | 15 mins |
| **2** | Filter competition model to competitive procedures, add ablation baseline, regenerate OOF metrics and residual queue (Fixes 8–11) | `pipeline/models/competition.py`, `docs/competition_eval.md` | 25 mins |
| **3** | Fix two-sided $p$-value calculation in threshold bunching (Fix 13) | `pipeline/indicators/threshold_bunching.py`, `docs/threshold_bunching.md` | 5 mins |
| **4** | Rename validation Test 4 and run ER audit + qualitative 40-contract sample review (Fixes 7, 12, 14) | `pipeline/models/validate.py`, `docs/validation.md` | 20 mins |
| **5** | Run automated tests (213+) and update wiki log/overview | `tests/`, `wiki/` | 10 mins |
