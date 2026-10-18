---
title: "Procurement Risk Indicators"
type: concept
tags: [indicators, red-flags, fazekas, risk-scoring]
sources: []
last_updated: 2026-10-18
---

# Procurement Risk Indicators

## What It Is
Procurement risk indicators (often called "red flags") are observable, quantitative or categorical features extracted from public procurement records that statistically correlate with corruption risks, anti-competitive market distortions, or procedural favoritism. Rather than serving as definitive legal proof of illicit activity, indicators act as automated diagnostic tripwires for internal oversight and investigative auditing.

## Why It Matters for This Project
In the Public Procurement Red-Flag Engine, indicators form the **Gold Layer** (`indicators_raw.parquet` and `indicators_normalised.parquet`). They bridge raw relational OCDS contracting records and downstream anomaly detection models. Rather than feeding raw unnormalized fields into machine learning models, structured indicators transform procedural metadata into standardized risk dimensions.

## Technical Details

The engine computes 6 core indicators per tender ($ocid$):

1. **Single-Bidder Rate (`ind_single_bidder`)**:
   - $\text{True}$ if `number_of_tenderers == 1`.
   - Core proxy for lack of market contestability.
2. **Non-Open Procedure (`ind_non_open`)**:
   - $\text{True}$ if `procurement_method` is not `open` or `selective` (e.g., direct award, limited procedure, negotiated without prior publication).
   - Measures circumvention of open competitive bidding.
3. **Short Submission Window (`ind_short_window` & `ind_window_days`)**:
   - Window = `tender_period_end` - `tender_period_start` (in calendar days).
   - Flagged if valid window is $< 15$ days (ProZorro statutory baseline is 15–30 days depending on procedure).
   - Short windows favor pre-selected insiders who drafted bids in advance.
4. **Award Overrun (`ind_award_overrun`)**:
   - $\text{True}$ if any awarded contract value exceeds the initial tender estimated value by $> 10\%$.
   - Captures lowball bidding followed by post-award contract value inflation.
5. **Supplier Concentration / HHI (`ind_supplier_hhi`)**:
   - Herfindahl-Hirschman Index computed per $(buyer\_id \times year)$.
   - $HHI = \sum_{i=1}^{K} s_i^2 \times 10{,}000$, where $s_i$ is supplier $i$'s share of contracts awarded by that buyer. Range: 0 to 10,000.
6. **Repeat Winner (`ind_repeat_winner`)**:
   - $\text{True}$ if the winning supplier has already won at least one other contract with the same buyer within the same calendar year.
   - Measures vendor capture and repeated bilateral contracting.

## Innocent Explanations / Caveats
- **Emergency and War Conditions**: Under martial law (e.g., Ukraine CMU Resolution 1178), direct single-bidder procurement was legally authorized for critical energy infrastructure, medical supplies, and municipal defense.
- **Natural Monopoly & Specialized Goods**: Proprietary software maintenance, railway spare parts, and municipal utilities only have one supplier.
- **Missing Bidding Windows in Direct Awards**: Direct non-competitive awards do not have a bidding period (`tender_period_start` is null); this is procedural design, not manipulation.
- **Peer Normalization Required**: Raw indicators cannot be judged in isolation. A single bidder in open IT procurement is highly suspicious; a single bidder for pipeline repairs during an emergency is standard. See [[concepts/peer-normalization]].

## Sources
- [[sources/fazekas-corruption-risk-indicators]]
- [[sources/ocp-red-flags-guidance]]

## Related Concepts
- [[concepts/peer-normalization]]
- [[concepts/composite-score]]
- [[concepts/herfindahl-hirschman-index]]
- [[concepts/threshold-bunching]]
