---
title: "Value Threshold Bunching"
type: concept
tags: [threshold-bunching, contract-splitting, mccrary-test, econometrics]
sources: []
last_updated: 2026-10-18
---

# Value Threshold Bunching

## What It Is
Value threshold bunching is an econometric phenomenon where the frequency distribution of contract values exhibits an abnormal spike or cluster immediately *below* a statutory legal threshold, followed by an immediate sharp drop immediately *above* it. In public procurement, it is the primary empirical indicator of **contract splitting / contract fragmentation** — intentionally dividing a large purchase into smaller sub-threshold contracts to avoid mandatory open tenders, competitive e-auctions, or higher reporting requirements.

## Why It Matters for This Project
Contract splitting is one of the most pervasive procurement manipulation techniques globally. Unlike subjective indicators, bunching can be proven with objective statistical rigor using density discontinuity tests (McCrary, 2008). 

In Phase 4 of this project (`pipeline/indicators/threshold_bunching.py`), our empirical test on Ukraine ProZorro data identified **statistically significant threshold bunching ($p < 0.0001$) at the EUR 5,000 threshold**:
- Contracts just below (EUR 3,000–5,000): 73
- Contracts just above (EUR 5,000–7,000): 22
- Below/Above Ratio: **3.32x** ($\chi^2 = 27.38$, $p = 0.0000$)

## Technical Details

### 1. ProZorro Legal Thresholds (in EUR equivalent)
1. **EUR 5,000 (~UAH 200,000)**: Statutory threshold under the Ukrainian Public Procurement Law below which simplified direct contracting without mandatory electronic auction was historically permitted for goods and services.
2. **EUR 12,500 (~UAH 500,000)**: Wartime simplified purchase threshold under CMU Resolution 1178.
3. **EUR 37,500 (~UAH 1.5 million)**: Works/infrastructure simplified threshold.

### 2. Bandwidth & Discontinuity Test
Let $T$ be the statutory threshold and $h$ be a narrow bandwidth (e.g., $h = \text{EUR } 2{,}000$).
- $N_{\text{below}} = \text{Count}(V \in [T - h, T))$
- $N_{\text{above}} = \text{Count}(V \in [T, T + h))$

Under the null hypothesis of smooth continuous pricing without regulatory avoidance, values in a small window $[T - h, T + h)$ are uniformly distributed, yielding expected counts $E = (N_{\text{below}} + N_{\text{above}}) / 2$.

The Pearson Chi-Squared goodness-of-fit test evaluates:
$$\chi^2 = \frac{(N_{\text{below}} - E)^2}{E} + \frac{(N_{\text{above}} - E)^2}{E}$$
A ratio $N_{\text{below}} / N_{\text{above}} > 1.5$ with $p < 0.01$ strongly indicates systematic avoidance behavior.

## Innocent Explanations / Caveats
- **Standard Catalog / Pack Pricing**: Standard vendor products (e.g. computer bundles, annual software licenses) may naturally cost round numbers near regulatory thresholds.
- **Budget Allotment Ceilings**: Agency departmental budgets may have statutory expenditure limits that align with government procurement thresholds.
- **Sample Size Dependency**: At higher thresholds (EUR 12.5k and EUR 37.5k), small samples yield wide confidence intervals; larger multi-month datasets are necessary to achieve statistical power at high-value thresholds.

## Sources
- [[sources/fazekas-corruption-risk-indicators]]
- [[sources/ocp-red-flags-guidance]]

## Related Concepts
- [[concepts/risk-indicators]]
- [[concepts/validation-without-labels]]
- [[concepts/bronze-silver-gold]]
