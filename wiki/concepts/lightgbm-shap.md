---
title: "LightGBM Surrogate and SHAP Explainability"
type: concept
tags: [explainability, shap, lightgbm, tree-explainer, interpretability, phase-5]
sources: []
last_updated: 2026-10-18
---

# LightGBM Surrogate and SHAP Explainability

## What It Is

Unsupervised anomaly detection ensembles (like Isolation Forest + LOF) operate as "black boxes" — they produce a scalar anomaly score without attributing why a specific tender was flagged. 

**SHAP (SHapley Additive exPlanations)** solves this by computing Shapley values from cooperative game theory, allocating the delta between a base prediction and a tender's actual predicted anomaly probability across all input features.

Because exact TreeExplainer SHAP calculations require tree structure models, we fit an interpretable **LightGBM gradient boosting surrogate model** to predict the unsupervised anomaly flag ($y \in \{0, 1\}$). Once the surrogate achieves high fidelity ($\ge 95\%$ agreement), we run TreeExplainer over the surrogate to yield exact, additive feature attributions for every contract.

## Why It Matters for This Project

1. **Investigative Actionability:** Procurement auditors, journalists, and oversight bodies cannot act on an unexplained probability score. They need concrete reasons (e.g., *"Flagged because the submission window was 3 days below peer average, and the buyer awards 86% of tenders to repeat suppliers"*).
2. **Dashboard Explanation Cards:** Per-contract top-$k$ SHAP drivers (`driver_1`, `driver_2`, `driver_3`) directly populate the drill-down cards in the Streamlit application.
3. **Model Debugging & Auditing:** Global SHAP importance (mean $|\text{SHAP}|$) verifies whether models are learning meaningful structural patterns rather than spurious noise or data artifacts.

## Technical Details

### 1. LightGBM Surrogate Formulation
- **Target:** $y_i = \mathbb{I}(S_{\text{ensemble}, i} \ge \tau_{p90})$.
- **Hyperparameters:**
  - `n_estimators`: 200
  - `learning_rate`: 0.05
  - `max_depth`: 5
  - `num_leaves`: 31
  - `min_child_samples`: 20
- **Out-of-Sample Fidelity Evaluation:**
  - To prevent in-sample memorisation and inflated fidelity claims, the surrogate is fitted strictly on an **80% training partition** using stratified splitting.
  - Fidelity is evaluated on the **20% held-out test partition** using both agreement rate and the **Brier score** ($N^{-1}\sum(\hat{p}_i - y_i)^2$).
  - **Empirical test results (June 2021 ProZorro sample):**
    - Out-of-sample agreement: **99.9%** on held-out test set
    - Test Brier score: **0.0025** (vs. naive baseline of **0.0900**, representing a 97.2% reduction in probability error)
  - SHAP values are subsequently evaluated across all contracts using the trained surrogate for dashboard drill-down cards.

### 2. Additive Attribution Property
For each tender $x$, the surrogate's margin prediction $f(x)$ decomposes into:
$$f(x) = \phi_0 + \sum_{j=1}^{M} \phi_j(x)$$
where $\phi_0 = \mathbb{E}[f(X)]$ is the expected baseline, and $\phi_j(x)$ is the SHAP value for feature $j$.

### 3. Per-Tender Top Drivers
For each row, features are ranked by $|\phi_j(x)|$. The top 3 positive contributors (features pushing the prediction toward anomalous) are extracted and saved to `shap_summary.parquet`.

## Innocent Explanations / Caveats

1. **Surrogate Fidelity Gap:** The explanations explain the surrogate's decision boundary, not the exact internal mathematics of LOF or Isolation Forest. A high fidelity rate ($\ge 95\%$) is required to minimize attribution divergence.
2. **Feature Correlation:** When features are correlated (e.g., raw non-open indicator vs. buyer-level non-open fraction), TreeExplainer credits both features proportionally according to conditional expectations.
3. **Explanation $\ne$ Guilt:** A positive SHAP contribution for `feat_buyer_noopen_frac` indicates that the buyer frequently uses non-open procedures, which statistically elevated the contract's anomaly score; it does not prove procurement fraud or irregularity.

## Sources
- [[sources/ocp-red-flags-guidance]]

## Related Concepts
- [[concepts/isolation-forest]]
- [[concepts/composite-score]]
- [[concepts/validation-without-labels]]
