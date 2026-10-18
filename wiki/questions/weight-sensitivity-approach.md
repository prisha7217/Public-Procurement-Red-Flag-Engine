---
title: "How Should Weight Sensitivity and Stability Be Evaluated for Composite Risk Scores?"
type: question
status: answered
priority: high
tags: [composite-score, sensitivity-analysis, validation, dirichlet-perturbation, phase-5]
opened: 2026-10-18
answered: 2026-10-18
---

# How Should Weight Sensitivity and Stability Be Evaluated for Composite Risk Scores?

## Why This Matters

Composite procurement risk indicators rely on weighting schemes (e.g., Mihály Fazekas's weights: Single bidder 0.25, Non-open 0.20, Supplier HHI 0.20, Award overrun 0.15, Short window 0.10, Repeat winner 0.10). A common criticism from public authorities, auditors, and legal experts is that composite rankings may be arbitrary artifacts of the chosen indicator weights rather than robust reflections of actual procurement risk. If small shifts in weights cause dramatic reshuffling of which buyers or tenders are flagged as "Critical," the engine cannot be safely trusted for real-world audit targeting.

## Current Best Answer

Weight sensitivity is evaluated through **Dirichlet noise perturbation** across 500 Monte Carlo draws:
1. **Dirichlet concentration:** Rather than testing arbitrary arbitrary ad-hoc weights, perturbed weights $w \sim \text{Dirichlet}(\alpha)$ are drawn where the concentration parameter $\alpha = 10 \cdot w_{\text{base}}$. This concentrates random weight vectors around the empirical Fazekas base weights while allowing stochastic variation across all indicators.
2. **Rank stability computation:** For each perturbed weight draw, contract composite scores are recomputed and converted to percentile ranks. The Spearman rank correlation ($\rho$) between each perturbed ranking and the baseline ranking is calculated.
3. **Acceptance criterion:** A robust composite score requires a mean Spearman $\rho \ge 0.80$. In Phase 5 testing on ProZorro tenders, the mean Spearman $\rho$ across 500 draws was **0.9153** (with a minimum of 0.5075 and maximum of 0.9992), demonstrating high structural stability against weight perturbation.

## Evidence
- Documented in `pipeline/models/validate.py` (Test 2: Weight Perturbation Stability)
- [[concepts/composite-score]]
- [[concepts/validation-without-labels]]
- `data/gold/validation_report.parquet`
- `docs/validation.md`

## Related Questions
- [[questions/peer-group-minimum-size]]
