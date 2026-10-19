---
title: "Composite Risk Score"
type: concept
tags: [composite-score, scoring, fazekas, risk-tiers]
sources: []
last_updated: 2026-10-18
---

# Composite Risk Score

## What It Is
A composite risk score synthesizes multiple distinct procurement indicators into a single, calibrated metric (0.0 to 1.0, or 0 to 100). It ranks tenders relative to the broader contracting universe, enabling oversight bodies, auditors, and civil society monitors to prioritize high-risk contracts without manually cross-referencing dozens of separate flags.

## Why It Matters for This Project
Individual red flags frequently trigger on innocuous administrative realities (e.g., sole-source utility contracts). The composite score combines multiple weak signals into a strong compound signal. In this project, `scores.parquet` produces `composite_raw`, `composite_pctile`, and categorized `risk_tier` labels (`Low`, `Medium`, `High`, `Critical`).

## Technical Details

### 1. Weighted Linear Aggregation
Following the conceptual framework of the empirical procurement literature (Fazekas et al., 2016), each peer-normalized indicator $s_j \in [0, 1]$ is assigned an importance weight $w_j$. (Note: whereas Fazekas et al. estimate weights via econometric regressions against external price-savings or single-bidding outcomes, these static weights represent expert heuristic triage allocations, whose structural stability is verified via 500 Dirichlet weight perturbation draws):

| Indicator | Weight ($w_j$) | Justification |
|-----------|----------------|---------------|
| `score_single_bidder` | 0.25 | Primary empirical proxy for uncompetitive market outcomes |
| `score_non_open` | 0.20 | Direct circumvention of competitive procedure |
| `score_supplier_hhi` | 0.20 | Concentration of public funds within single vendor |
| `score_award_overrun` | 0.15 | Post-award opportunistic value capture |
| `score_short_window` | 0.10 | Procedural compression to favor pre-selected bidder |
| `score_repeat_winner` | 0.10 | Persistent bilateral buyer-supplier relationships |

### 2. Handling Missing Indicators
When indicator values are missing (e.g. `score_short_window` is NaN on direct awards because no bidding period exists; or `score_supplier_hhi` is NaN for the 3,541 buyers [87.2%] with $<5$ tenders, leaving concentration active for 519 buyers [12.8%] covering 4,079 contracts [40.8%]; Fix 15), weights are dynamically renormalized across available indicators:
$$C_{\text{raw}} = \frac{\sum_{j \in \text{Observed}} w_j s_j}{\sum_{j \in \text{Observed}} w_j}$$


### 3. Percentile Ranking & Risk Tier Calibration
To avoid arbitrary absolute score cutoffs, the engine converts $C_{\text{raw}}$ to an empirical cumulative distribution percentile ($C_{\text{pctile}} \in [0, 1]$) across the dataset:

| Risk Tier | Percentile Range | Target Allocation |
|-----------|------------------|-------------------|
| **Low** | $C_{\text{pctile}} \le 0.50$ | Bottom 50% (baseline low-risk procurement) |
| **Medium** | $0.50 < C_{\text{pctile}} \le 0.75$ | Moderate irregularities or single weak flags |
| **High** | $0.75 < C_{\text{pctile}} \le 0.90$ | Multiple compound red flags |
| **Critical**| $C_{\text{pctile}} > 0.90$ | Top 10% extreme compound risk contracts |

## Innocent Explanations / Caveats
- **Compounding Weighting Bias**: Equal or subjective weighting schemes risk over-penalizing administrative technicalities. Weights must be grounded in empirical literature or calibrated against external audit findings.
- **Not a Verdict of Guilt**: A "Critical" contract is an extreme outlier in multiple peer-normalized dimensions simultaneously; it warrants human investigative triage, not automated sanction.
- **Circularity Caveat with Competition Model**: Single-bidding (`score_single_bidder`, weight 0.25) serves as a core input indicator in the composite score, while simultaneously serving as the prediction target $y \in \{0, 1\}$ for the competition-expectation model ([[concepts/competition-expectation-model]]). These two scoring mechanisms are kept strictly separate: the competition model uses only pre-outcome structural features to predict expected competition, flagging large positive residuals as unexpectedly uncompetitive contracts rather than acting as a redundant duplicate of the composite score.

## Sources
- [[sources/fazekas-corruption-risk-indicators]]
- [[sources/digiwhist-report]]

## Related Concepts
- [[concepts/risk-indicators]]
- [[concepts/peer-normalization]]
- [[concepts/validation-without-labels]]
