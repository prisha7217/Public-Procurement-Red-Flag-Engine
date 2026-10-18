---
title: "Competition-Expectation Model & Residual Flagging"
type: concept
tags: [competition, lightgbm, target-leakage, groupkfold, brier-score, residuals, shap, phase-6]
sources: []
last_updated: 2026-10-18
---

# Competition-Expectation Model & Residual Flagging

## What It Is

A supervised machine learning model that predicts the probability that a tender will receive only a single bid, using **only exogenous features observable before tender closing** (e.g., procedure type, sector classification, contract value, tender submission window, and market depth).

For each contract $i$:
$$\text{pred\_prob}_i = \hat{P}(y_i = 1 \mid X_i)$$
$$\text{residual}_i = y_i - \text{pred\_prob}_i$$

where $y_i \in \{0, 1\}$ is whether the contract received only one bidder (`ind_single_bidder`). 

When a tender receives only a single bid ($y_i = 1$) but structural market conditions strongly indicated competition should have occurred ($\text{pred\_prob}_i$ is low), the **residual is large and positive** ($\text{residual}_i \ge 0.40$). These tenders are flagged as **unexpectedly uncompetitive**.

## Why It Matters for This Project

1. **Independent, Complementary Signal:** Unlike the Fazekas composite score (which aggregates rule-based threshold flags), the residual model asks: *"Given the market conditions, size, and procedure, did this tender behave unusually?"*
2. **Context-Aware Expectations:** A low-value procurement in a remote sector might naturally attract only one bidder. Conversely, a large-value open tender in a crowded urban market attracting only one bidder is a severe anomaly. Residual scoring accounts for this baseline without hand-crafting fixed threshold rules.

## Technical Details

### 1. Target Leakage Prevention & Exogenous Features
In early iterations, including historical buyer-level rates (`buyer_prior_rate`) produced an illusory AUC-ROC of 0.998. In single-month or small samples ($N \approx 2.5$ contracts per buyer), calculating buyer rates before splitting inadvertently passes the contract's own target as a feature for all single-contract buyers (57% of buyers).

The model strictly utilizes **pre-outcome exogenous features**:
- Procedure type (`procurement_method`: open, limited, selective)
- Sector CPV 1-digit
- Value band (ordinal) & $\log(\text{value\_eur} + 1)$
- Submission window duration ($\log(\text{window} + 1)$) and missingness indicator
- Market depth (`peer_group_n`) and peer hierarchy level

### 2. Splitting Strategy: GroupKFold by Buyer
To prevent buyer memorization across random splits, **GroupKFold ($K=5$) grouped by `buyer_id`** is enforced. All tenders from a given buyer appear strictly in the training folds or validation fold — never both. All reported metrics are **out-of-fold (OOF)** predictions across all 5 folds.

### 3. Metric Evaluation & Calibration
- **ROC-AUC & PR-AUC:** Measures ranking and discriminative ability. Evaluated on out-of-fold predictions.
- **Brier Score Calibration:**
  $$\text{Brier} = \frac{1}{N} \sum_{i=1}^{N} (y_i - \hat{p}_i)^2$$
  $$\text{Brier}_{\text{null}} = \bar{y}(1 - \bar{y})$$
  $$\text{BSS} = 1 - \frac{\text{Brier}}{\text{Brier}_{\text{null}}}$$
  When the positive class base rate is high (e.g. 92.7% single-bidding), setting `class_weight="balanced"` distorts predicted probabilities toward ~0.68, destroying probability calibration ($\text{BSS} < 0$). Leaving `class_weight=None` preserves natural probability scale ($\text{BSS} = +0.3517$, $\text{Brier} = 0.0438$ vs null $0.0675$).
- **Label-Shuffle Sanity Check:** Target labels $y$ are randomly permuted and re-evaluated through the GroupKFold pipeline. A leak-free pipeline must collapse to $\text{AUC} \approx 0.50$ (observed: $0.5207$).

## Innocent Explanations / Caveats

1. **Statutory Non-Competitive Procedures:** In Ukraine Prozorro, procedures designated as `limited` (`negotiation`, `reporting`) are by statutory design direct awards with 1 participant (99.5% single-bidder rate). The model correctly assigns them $\hat{p} \approx 0.99$, resulting in near-zero residuals ($1.0 - 0.99 = 0.01$).
2. **Niche Specialization:** High-value tenders for specialized equipment (e.g. medical devices or rail infrastructure) may legitimately have only one licensed domestic distributor, generating an elevated residual without improper collusion.
3. **Threshold Sensitivity:** The cutoff $\tau = 0.40$ identifies the top ~1.2% most unexpectedly uncompetitive contracts (125 / 10,000). Adjusting $\tau$ tunes the sensitivity and workload for investigative teams.

## Sources
- [[sources/ocp-red-flags-guidance]]
- [[sources/fazekas-corruption-risk-indicators]]

## Related Concepts
- [[concepts/risk-indicators]]
- [[concepts/composite-score]]
- [[concepts/lightgbm-shap]]
- [[concepts/validation-without-labels]]
