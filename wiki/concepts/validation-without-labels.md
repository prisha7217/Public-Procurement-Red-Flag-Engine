---
title: "Validation Without Ground-Truth Labels"
type: concept
tags: [validation, unsupervised, evaluation, methodology, label-free]
sources: []
last_updated: 2026-10-18
---

# Validation Without Ground-Truth Labels

## What It Is

In supervised machine learning, models are validated by comparing predictions against held-out ground-truth target labels. In public procurement integrity analytics, **no credible ground-truth labels exist**: no comprehensive registry labels contracts as "fraudulent" or "clean." Judicial convictions and audit findings suffer from extreme survival bias, selective enforcement, and multi-year reporting lags.

This necessitates a **multi-pronged label-free validation strategy**. Rather than claiming definitive fraud detection accuracy, validation establishes statistical stability, layer concordance, proxy convergence, and explicit methodological boundaries for investigative triage.

---

## Why It Matters for This Project

Without a rigorous validation strategy, a procurement risk engine is merely an arbitrary scoring function. The validity of the engine rests upon demonstrating that:
1. Rankings are structurally stable under specification uncertainty.
2. The model learns genuine behavioral signals rather than memorizing noise or artifactual correlations.
3. Scoring layers provide distinct, complementary operational signals rather than redundant noise.
4. Methodological gaps are disclosed transparently rather than obscured by marketing claims.

---

## The Four Empirical Validation Tests (Phase 5 Step 4)

In `pipeline/models/validate.py`, four label-free tests were executed on the full 10,000-tender production dataset (Ukraine ProZorro, June 2021):

| Test | Empirical Metric | p-value | Rigorous Interpretation |
|------|-----------------|---------|-------------------------|
| **TEST 1: Rank Correlation Between Layers** | Spearman $\rho = -0.0801$ | $1.06 \times 10^{-15}$ | **Low concordance / complementary triage:** Scoring layers isolate structurally distinct contract subsets. |
| **TEST 2: Weight Perturbation Stability** | Spearman $\rho = 0.9261$ (min 0.4914) | — | **Weight-insensitivity:** Rank ordering is structurally robust to heuristic weight variation. |
| **TEST 3: Cross-Layer Correlation with Award Overruns (D1)** | Spearman $\rho = 0.0307$ | $2.17 \times 10^{-3}$ | **Statistically uninformative:** D1 has only 8 positives (0.08%) in sample; not a held-out proxy. |
| **TEST 4: Within-Peer-Group Composite vs Anomaly Concordance** | Mean Spearman $\rho = 0.0402$ | — | **Expected baseline:** Near-zero intra-group concordance confirms that scoring layer divergence holds conditionally within peer cohorts as well as globally. |

### 1. Test 1: Layer Concordance & Orthogonality
- **Design:** Measures rank correlation between the Phase 4 rule-based composite score and the Phase 5 unsupervised ML anomaly ensemble (Isolation Forest + LOF).
- **Epistemic Framing:** The near-zero correlation ($\rho = -0.080$) indicates that the two systems isolate different contract profiles:
  - *Composite score* captures known, directional red flags (single bidding, short window, supplier concentration).
  - *ML anomaly ensemble* isolates multi-attribute geometric outliers in 21-dimensional feature space, regardless of whether individual indicator flags are raised.
- **Caveat:** Low concordance means the two scores must be treated as **independent, complementary triage queues** for human auditors. It does not constitute mutual proof of accuracy, as either layer may capture idiosyncratic noise.

### 2. Test 2: Weight Perturbation Stability
- **Design:** Recomputes composite risk rankings across 500 Dirichlet weight draws centered around baseline heuristic weights.
- **Epistemic Framing:** A mean rank correlation of $\rho = 0.9261$ demonstrates **structural weight-insensitivity**: ranking order is not an artifact of arbitrary static weight choices.
- **Caveat:** Stability is a mathematical consequence of positively correlated indicators in the dataset; it demonstrates that the ranking does not collapse under perturbation, but **does not prove external construct validity** against real-world fraud.

### 3. Test 3: Cross-Layer Correlation with Award Overruns (D1)
- **Design:** Correlates unsupervised anomaly scores with `ind_award_overrun` (post-award cost increases exceeding 10%).
- **Status & Statistical Power Limitation:** D1 is an explicit indicator in the composite score (15% weight) and is included in the anomaly feature matrix; it was previously mischaracterized as a "held-out" proxy. Furthermore, in the ProZorro peacetime dataset, award overruns occur in only 8 out of 10,000 contracts (0.08% prevalence). Linear rank correlation has minimal statistical power against an indicator that is 99.92% zero. This test is reported transparently as a known limitation of low-prevalence administrative signals rather than an independent validation proof.

### 4. Test 4: Within-Peer-Group Composite vs Anomaly Concordance
- **Design:** Computes within-group rank correlation between composite percentile and anomaly score across 91 peer groups with $N \ge 5$ contracts.
- **Epistemic Framing:** Near-zero within-group correlation ($\rho = 0.0402$) confirms that within-group anomaly rankings do not simply duplicate within-group composite ranks. Divergence between the two scoring paradigms is structural and persists within homogeneous cohorts.
- **Naming Note:** This test evaluates within-cohort cross-layer concordance, distinguishing it from global indicator weight perturbation stability (Test 2).

---

## Model Validation Safeguards (Phase 6 Competition Model)

To validate the LightGBM competition-expectation model without target leakage:
1. **Restricted to Competitive Procedures:** Evaluated strictly on tenders soliciting market competition (`COMPETITIVE_METHODS`, 1,011 tenders; 32.2% single-bidder base rate), eliminating non-competitive direct award distortion.
2. **GroupKFold by Buyer:** Enforced 5-fold cross-validation grouped by `buyer_id` (720 buyers). All metrics are strictly out-of-fold (OOF):
   - OOF AUC-ROC: **0.6914**
   - OOF PR-AUC: **0.4545** (vs. 0.3225 prevalence baseline)
   - OOF Brier Score: **0.2014** vs null baseline **0.2185** (Brier Skill Score: **+0.0780**)
3. **Label-Shuffle Sanity Check:** Target labels were randomly permuted and re-evaluated through the full GroupKFold pipeline, yielding an AUC of **0.5020** ($\approx 0.50$), proving zero residual leakage.

---

## Documented Validation Gaps & Honest Limitations

1. **Absence of Ground-Truth Labels:**
   All outputs represent risk indicators for investigative prioritization, not proof of wrongdoing or automated sanctions.
2. **Entity Resolution Validation Coverage vs. Precision/Recall:**
   The deterministic state registry pass achieved **99.6% linkage coverage**. However, precision and recall against a hand-labeled ground-truth sample have not been evaluated; undetected merge errors could bias concentration metrics (Supplier HHI and repeat-winner rates).
3. **Absence of Qualitative Ground-Truth Review (False-Positive Rate):**
   The top 30–50 flagged contracts have not yet undergone manual qualitative review against procurement notices, tender dossiers, or audit records. Therefore, no formal empirical false-positive rate is claimed.
4. **Single-Month Scope:**
   Covers June 2021 (10,000 tenders). Multi-year longitudinal data is required to evaluate temporal stability and model drift across regulatory regimes.

---

## Sources
- [[sources/fazekas-corruption-risk-indicators]]
- [[sources/ocp-red-flags-guidance]]

## Related Concepts
- [[concepts/composite-score]]
- [[concepts/entity-resolution]]
- [[concepts/isolation-forest]]
- [[concepts/competition-expectation-model]]
- [[concepts/responsible-use-of-risk-scores]]
