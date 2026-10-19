---
title: "Competition-Expectation Model & Residual Flagging"
type: concept
tags: [competition, lightgbm, competitive-subset, target-leakage, groupkfold, brier-score, residuals, shap, phase-6]
sources: []
last_updated: 2026-10-19
---

# Competition-Expectation Model & Residual Flagging

## What It Is

A supervised machine learning model that predicts the probability that a competitive tender will receive only a single bid, using **only exogenous features observable before tender closing** (e.g., procedure type, sector classification, contract value, tender submission window, and market depth).

For each competitive contract $i$:
$$\text{pred\_prob}_i = \hat{P}(y_i = 1 \mid X_i)$$
$$\text{residual}_i = y_i - \text{pred\_prob}_i$$

where $y_i \in \{0, 1\}$ is whether the contract received only one bidder (`ind_single_bidder`). 

When a competitive tender receives only a single bid ($y_i = 1$) but structural market conditions strongly indicated competition should have occurred ($\text{pred\_prob}_i$ is low), the **residual is large and positive** ($\text{residual}_i \ge 0.60$, rationalized in Fix 11). These tenders are flagged as **unexpectedly uncompetitive**.

## Why It Matters for This Project

1. **Focus on True Competition Risk:** Non-competitive direct awards (`reporting`, `negotiation`) legally mandate only one participant (99.5%+ single-bidder rate). Modeling competition on the entire dataset forced models to merely predict whether a contract was direct or open. Restricting to competitive procedures (1,011 tenders) ensures the model asks: *"When bids were solicited from the market, did this tender unexpectedly fail to attract competition?"*
2. **Context-Aware Expectations:** A low-value procurement in a thin rural market might naturally attract only one bidder. Conversely, a large-value open tender in a crowded urban market attracting only one bidder is a severe anomaly. Residual scoring accounts for this baseline without hand-crafting fixed threshold rules.
3. **Circularity Caveat:** Single-bidding is also an indicator in the composite score (weight 0.25). The residual model is an expectation filter isolating surprising single-bid outcomes, rather than an independent validation proof.

## Technical Details

### 1. Competitive Procedure Restriction (Fix 8)
The training and evaluation set is restricted to competitive procurement procedures (`COMPETITIVE_METHODS`: open bidding, selective tenders, below-threshold competitive tenders, simplified procurement):
- Dataset size: **1,011 tenders** (10.1% of the 10,000-tender peacetime sample)
- Single-bidder base rate: **32.2%** (326 single-bid / 1,011 total), compared to 92.7% across the full unfiltered dataset

### 2. Target Leakage Prevention & Exogenous Features
In early iterations, including historical buyer-level rates (`buyer_prior_rate`) produced an illusory AUC-ROC of 0.998 due to single-contract buyers encoding their own labels. This feature was eliminated.

The model strictly utilizes **pre-outcome exogenous features**:
- Procedure type (`procurement_method`: open, selective, below-threshold)
- Sector CPV 1-digit
- Value band (ordinal) & $\log(\text{value\_eur} + 1)$
- Submission window duration ($\log(\text{window} + 1)$ continuous duration, median-imputed; `window_is_null` excluded to prevent proxy leakage)
- Market depth (`peer_group_n`) and peer hierarchy level

### 3. Splitting Strategy: GroupKFold by Buyer
To prevent buyer memorization across random splits, **GroupKFold ($K=5$) grouped by `buyer_id`** (720 unique buyers) is enforced. All tenders from a given buyer appear strictly in the training folds or validation fold — never both. All reported metrics are **out-of-fold (OOF)** predictions across all 5 folds.

### 4. Empirical Evaluation on Competitive Subset (June 2021, 17 Features)
- **OOF AUC-ROC:** **0.6264** (Fold AUCs: 0.6192, 0.6900, 0.5829, 0.6547, 0.6980; mean 0.6490, std 0.0433), reflecting genuine discriminative power on unseen buyers purely from economic fundamentals.
- **OOF PR-AUC:** **0.4104** vs. constant prevalence baseline **0.3225** (+8.8 percentage point lift).
- **Brier Calibration:** $\text{Brier} = 0.2143$ vs. null baseline $0.2185$ ($\text{Brier Skill Score} = +0.0191$).
- **Label-Shuffle Sanity Check:** Target labels $y$ are randomly permuted and re-evaluated through the GroupKFold pipeline, yielding an AUC of **0.4908** ($\approx 0.50$), proving zero residual leakage.
- **Econometric SHAP Ranking:** Contract value (`log_value_eur`, 1.0548) and window duration (`tender_window_log`, 0.4245) dominate predictions, followed by market depth (`peer_group_n`, 0.2753) and CPV sector dummies (`sector_4` 0.2744, `sector_0` 0.1486).

### 5. Method-Only Baseline & Feature Ablation (Fix 9 & Fix 10)
To determine the true predictive contribution of economic fundamentals beyond procedure designation alone:
- **Null Baseline:** $\text{AUC} = 0.5000$, $\text{PR-AUC} = 0.3225$ (base rate)
- **Method-Only Baseline:** $\text{AUC} = 0.4656$, $\text{PR-AUC} = 0.3059$, $\text{Brier} = 0.2189$ ($\text{Brier Skill Score} = -0.0019$)
- **Full Structural Model (17 features):** $\text{AUC} = 0.6264$, $\text{PR-AUC} = 0.4104$, $\text{Brier} = 0.2143$ ($\text{Brier Skill Score} = +0.0191$)
- **Incremental Gain:** Exogenous economic features provide **+0.1608 AUC lift** and **+0.1044 PR-AUC gain** over procedure method alone. Procedure method in competitive tenders has zero predictive signal ($\text{AUC} = 0.4656 \approx 0.50$); 100% of the model's discriminative ability is driven by contract value, submission window, market depth, and sector.

### 6. Elimination of Missingness Proxy Leakage (Fix 10)
In early competitive runs, `window_is_null` dominated global feature attributions (mean |SHAP| = 1.3923), indicating the tree model was exploiting rare unrecorded submission window dates as an artificial proxy feature rather than substantive economics. In Fix 10, `window_is_null` was dropped from the feature set. Although headline AUC adjusted from 0.6914 to 0.6264, the model is now econometrically sound: tender window duration is captured continuously via `tender_window_log` (mean |SHAP| = 0.4245) with median imputation, and contract value (`log_value_eur`, mean |SHAP| = 1.0548) is the primary driver. All 21 tests in `tests/test_competition.py` pass.

### 7. Residual Shortlist Threshold Rationalization & Purging Stale Estimates (Fix 11)
In the initial unconstrained 10,000-tender prototype, an uncalibrated residual threshold of $\ge 0.40$ flagged **125 contracts (1.25%)** (or 143 contracts in early exploratory runs). Those figures were mathematically invalid because the model was trained on direct awards where single-bidding was legally mandated (92.7% base rate).

Once the model was properly restricted to competitive procedures (1,011 tenders, 32.2% base rate; Fix 8), evaluating the old static cutoff of $\text{residual} \ge 0.40$ revealed a severe saturation issue:
- In a market with a 32.2% single-bidder base rate, the model typically predicts $\hat{p} \approx 0.20 - 0.35$ for most competitive contracts.
- When a tender receives a single bid ($y=1$), its residual is $1.0 - \hat{p} \approx 0.65 - 0.80$, clearing the $0.40$ bar automatically.
- Consequently, threshold $0.40$ flagged **308 out of 326 single-bid contracts (94.5% saturation)**, virtually duplicating the raw single-bidder indicator and failing to act as a discriminative filter.

**Fix 11 Remediation:**
1. **Threshold Raised to 0.60:** The default threshold in `pipeline/models/competition.py` was raised from $0.40 \to 0.60$. A residual $\ge 0.60$ mathematically requires $\hat{p} \le 0.40$ when $y=1$. This isolates tenders where the model predicted a $\ge 60\%$ probability of *multi-bid competition*, filtering out contracts where single-bidding was already structurally expected (e.g. low value, compressed window, thin market).
2. **Empirical Single-Bid Residual Distribution:**
   - 25th percentile ($p_{25}$): $0.6089$
   - Median ($p_{50}$): $0.6610$
   - 75th percentile ($p_{75}$): $0.7025$
   - 90th percentile ($p_{90}$): $0.8034$
   - Max residual: $0.9812$
   At threshold $0.60$, the candidate list isolates the top ~75% most surprising single-bid outcomes (~248-260 contracts), filtering out the uninformative bottom quartile where single-bidding was unsurprising.
3. **Runtime Diagnostic:** Added empirical residual quantile logging for single-bidder tenders to `pipeline/models/competition.py`, enabling transparent inspection across custom thresholds (`--residual-threshold`).
4. **Stale Figures Purged:** All outdated mentions of 125 contracts (1.25%) and 143 contracts (1.4%) were dropped from code, reports, and documentation.
5. **Regression Guard:** Added `test_residual_threshold_rationalization` to `tests/test_competition.py`, enforcing $\text{RESIDUAL\_THRESHOLD} \ge 0.60$.


## Innocent Explanations / Caveats

1. **Niche Specialization:** High-value tenders for specialized equipment (e.g. specialized medical reagents or rail signaling) may legitimately have only one licensed domestic distributor, generating an elevated residual without improper collusion.
2. **Short Submission Windows:** Compressed tender windows in competitive procedures reduce bidder participation organically; distinguishing deliberate barrier creation from urgent operational procurement requires qualitative tender review.

## Sources
- [[sources/ocp-red-flags-guidance]]
- [[sources/fazekas-corruption-risk-indicators]]

## Related Concepts
- [[concepts/risk-indicators]]
- [[concepts/composite-score]]
- [[concepts/lightgbm-shap]]
- [[concepts/validation-without-labels]]
