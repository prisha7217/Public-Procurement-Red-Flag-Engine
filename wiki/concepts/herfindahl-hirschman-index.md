---
title: "Herfindahl-Hirschman Index in Procurement"
type: concept
tags: [hhi, concentration, supplier-capture, market-competition]
sources: []
last_updated: 2026-10-18
---

# Herfindahl-Hirschman Index in Procurement

## What It Is
The Herfindahl-Hirschman Index (HHI) is a standard economic metric measuring market concentration, traditionally used by antitrust authorities (such as the US Department of Justice and the European Commission) to assess monopoly power and merger risks. In public procurement analytics, HHI is inverted: rather than measuring general industry concentration, it measures **buyer-level vendor concentration** — the extent to which a specific public authority channels its budget to a single favored vendor or narrow cartel.

## Why It Matters for This Project
High supplier concentration by a procuring entity over an extended period is a key indicator of **vendor lock-in, state capture, or single-source dependency**. In the engine's Gold Layer (`compute_indicators.py`), `ind_supplier_hhi` computes the concentration of awards per $(buyer\_id \times year)$, providing an objective measure of institutional purchasing capture.

## Technical Details

### Mathematical Definition
For a procuring authority $B$ in year $Y$, let $K$ be the number of unique winning suppliers, and let $s_i$ be supplier $i$'s share of total awarded contracts:
$$s_i = \frac{n_i}{\sum_{k=1}^K n_k}$$

The HHI is defined as:
$$\text{HHI} = \sum_{i=1}^K (s_i)^2 \times 10{,}000$$

- **Range**:
  - Minimum: Approaching $0$ (infinitely many suppliers with infinitesimal shares; perfect competition).
  - Maximum: $10{,}000$ (a single supplier wins 100% of contracts; complete monopoly).
- **Standard Regulatory Benchmarks**:
  - $\text{HHI} < 1{,}500$: Competitive market / diversified procurement.
  - $1{,}500 \le \text{HHI} \le 2{,}500$: Moderately concentrated.
  - $\text{HHI} > 2{,}500$: Highly concentrated.
  - $\text{HHI} = 10{,}000$: Exclusive sole-source supplier.

### Small-Sample Guardrail ($N \ge 5$) & Empirical Eligibility (Fix 15)
In empirical procurement data, thousands of small procuring authorities award only 1–4 contracts within a monthly sampling window. For an entity awarding exactly 1 contract, the single supplier inevitably holds $s_1 = 1.0$, resulting in $\text{HHI} = 1.0^2 \times 10{,}000 = 10{,}000$. Without a sample size filter, thousands of benign municipal entities (e.g. rural schools buying milk) are falsely classified as exhibiting maximum monopolistic vendor capture.

To prevent this degeneracy, `compute_supplier_hhi` enforces `MIN_BUYER_TENDERS_FOR_CONCENTRATION = 5`. The empirical breakdown across the 10,000-tender peacetime dataset is:
- **Total Unique Buyers:** **4,060**
- **Eligible Buyers ($N \ge 5$ tenders):** **519 (12.8%)**
- **Contracts Covered by Eligible Buyers:** **4,079 (40.8%)** of all contracts
- **Ineligible Buyers ($N < 5$ tenders):** **3,541 (87.2%)** — receive `NaN` for HHI and `False` for repeat winner.

In downstream percentile normalization and composite scoring, contracts from ineligible buyers dynamically renormalize remaining indicator weights (spreading the 20% concentration weight across single bidding, non-open method, and submission window duration), ensuring small entities are never penalized for sample sparsity.


## Innocent Explanations / Caveats
- **Small Sample / Few Awards Artifact**: In small datasets or for small municipal buyers that only execute 1 or 2 purchases annually, the HHI mathematically spikes to $10{,}000$ ($1.0^2 \times 10{,}000$). Enforcing the $N \ge 5$ threshold explicitly resolves this artifact.
- **Specialized / Regional Monopolies**: Procurement of district heating, water utility maintenance, or specialized proprietary medical equipment leaves buyers with only one legally available provider.
- **Entity Resolution Sensitivity**: HHI accuracy is strictly dependent on high-quality entity resolution ([[concepts/entity-resolution]]). If one supplier operates under 4 spelling variations and ER fails, the apparent HHI will be artificially deflated.

## Sources
- [[sources/fazekas-corruption-risk-indicators]]
- [[sources/digiwhist-report]]

## Related Concepts
- [[concepts/risk-indicators]]
- [[concepts/entity-resolution]]
- [[concepts/peer-normalization]]
