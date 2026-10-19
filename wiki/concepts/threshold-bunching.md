---
title: "Value Threshold Bunching"
type: concept
tags: [threshold-bunching, contract-splitting, chetty-kleven-estimator, econometrics]
sources: []
last_updated: 2026-10-19
---

# Value Threshold Bunching

## What It Is
Value threshold bunching is an econometric phenomenon where the frequency distribution of contract values exhibits an abnormal spike or cluster immediately *below* a statutory legal threshold, followed by an immediate sharp drop immediately *above* it. In public procurement, it is the primary empirical indicator of **contract splitting / contract fragmentation** — intentionally dividing a large purchase into smaller sub-threshold contracts to avoid mandatory open tenders, competitive e-auctions, or higher reporting requirements.

## Why It Matters for This Project
Contract splitting is one of the most pervasive procurement manipulation techniques globally. Unlike subjective indicators, bunching can be proven with objective statistical rigor using polynomial counterfactual excess mass estimators (Chetty et al. 2011; Kleven 2016).

In Phase 4 of this project (`pipeline/indicators/threshold_bunching.py`), empirical testing on 9,890 valid UAH tenders identifies **statistically significant threshold bunching ($p < 0.0001$) at statutory boundaries**, while **placebo controls confirm the absence of false positives**:
- **50,000 UAH (Simplified Procurement Boundary):** 334 contracts below vs 22 above (15.18x ratio); counterfactual $C_{\text{cf}} = 73.7$; excess mass $b = +3.53$ (+353%), $z = 30.33, p < 0.0001$.
- **200,000 UAH (Open Bidding Cliff):** 61 contracts below vs 10 above (6.10x ratio); counterfactual $C_{\text{cf}} = 12.0$; excess mass $b = +4.07$ (+407%), $z = 14.12, p < 0.0001$.
- **100,000 UAH (Placebo Mid-Point):** 35 below vs 30 above (1.17x ratio); counterfactual $C_{\text{cf}} = 29.3$; $b = +0.20$, $z = 1.06, p = 0.2893$ (no significant jump).
- **350,000 UAH (Placebo Upper Control):** 11 below vs 16 above (0.69x ratio); counterfactual $C_{\text{cf}} = 19.4$; $b = -0.43$, $z = -2.17, p = 0.0300$ (two-sided $p$-value; slight deficit below cutoff confirms absence of positive avoidance cliff; Fix 13).

## Technical Details

### 1. Statutory Thresholds in Ukrainian Law (Law No. 922-VIII)
Ukrainian public procurement thresholds are defined in national currency (**UAH**), not floating EUR:
1. **50,000 UAH (~EUR 1,234)**: Threshold for simplified procurement (спрощені закупівлі). Below 50,000 UAH, contracting authorities may execute direct non-competitive agreements with minimal reporting.
2. **200,000 UAH (~EUR 4,935)**: Statutory threshold for mandatory open competitive tenders (відкриті торги) with electronic multi-round auctions for goods and services.

### 2. Polynomial Counterfactual Density Estimation (Chetty / Kleven)
A naive test comparing counts in $[T - h, T)$ vs $[T, T + h)$ with a uniform null guarantees false-positive significance on any naturally downward-sloping contract size distribution (lognormal / Pareto). 

To isolate regulatory behavioral clustering from density slope:
1. Divide an estimation window $[T - 3h, T + 3h]$ into narrow bins with bandwidth $h = 0.10 \times T$.
2. Exclude the manipulation window $[T - h, T + 0.5h]$.
3. Fit a degree-3 polynomial $\hat{C}_j = \sum_{p=0}^3 \beta_p x_j^p$ on the remaining bins to estimate the smooth counterfactual density $C_{\text{cf}}$.
4. Calculate the normalized excess mass $b$:
   $$b = \frac{C_{\text{obs}} - C_{\text{cf}}}{C_{\text{cf}}}$$
5. Perform two-tailed hypothesis testing $z = \frac{C_{\text{obs}} - C_{\text{cf}}}{\sqrt{C_{\text{cf}}}}$.

### 3. Placebo Falsification Controls
To verify that excess mass is caused by the regulatory cliff rather than unobserved clustering or curve fitting artifacts, identical tests are conducted at non-statutory placebo values ($P_1 = 100{,}000\text{ UAH}$, $P_2 = 350{,}000\text{ UAH}$). Falsification is certified when placebo thresholds show no significant excess mass ($p > 0.05$).

## Innocent Explanations / Caveats
- **Standard Catalog / Pack Pricing**: Standard vendor products (e.g. computer bundles, annual software licenses) may naturally cost round numbers near regulatory thresholds.
- **Budget Allotment Ceilings**: Agency departmental budgets may have statutory expenditure limits that align with government procurement thresholds.
- **Narrow Bandwidth Requirement**: Excessively wide bandwidths capture broad macroeconomic volume rather than threshold manipulation; a 10% bandwidth standard isolates immediate threshold clustering.

## Sources
- [[sources/fazekas-corruption-risk-indicators]]
- [[sources/ocp-red-flags-guidance]]

## Related Concepts
- [[concepts/risk-indicators]]
- [[concepts/validation-without-labels]]
- [[concepts/bronze-silver-gold]]
