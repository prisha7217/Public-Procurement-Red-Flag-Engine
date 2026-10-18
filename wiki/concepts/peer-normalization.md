---
title: "Peer Normalization — Comparing Like with Like"
type: concept
tags: [peer-normalization, peer-groups, risk-scoring, fairness]
sources: []
last_updated: 2026-10-18
---

# Peer Normalization

## What It Is

Peer normalization means comparing a procurement record not against all contracts in the dataset, but against a group of genuinely comparable contracts — same procedure type, same sector, similar value band, same year. The risk score is a percentile *within* this peer group, not across the whole dataset.

## Why It Matters for This Project

Without peer normalization:
- A small rural buyer with 3 contracts looks catastrophically risky (every metric is noisy at small n)
- A direct award (by definition, one bidder) looks more risky than an open tender with 2 bidders, even though that open tender may be the anomaly
- Emergency procurement looks like systemic risk

With peer normalization, we compare: **this open-procedure construction contract with an estimated value of €500k–€1M in 2023** against all other such contracts. Now the percentile reflects genuine deviation from the norm for that type of procurement.

## Peer Group Construction

**Primary definition:**
`procurement_method × sector_1digit_cpv × value_band × calendar_year`

**Value bands (example — calibrate to the actual distribution):**
- Micro: < €10,000
- Small: €10,000 – €50,000
- Medium: €50,000 – €250,000
- Large: €250,000 – €1,000,000
- Major: > €1,000,000

**Minimum group size:** N = 30 (provisional — adjust based on distribution)

**Fallback hierarchy when a group is too small ($N < 10$):**
- **Level 0 (Primary):** `method × cpv_2digit × value_band × year` (finest granularity)
- **Level 1:** `method × cpv_1digit × value_band × year` (broad sector aggregation)
- **Level 2:** `method × value_band × year` (cross-sector value peer)
- **Level 3 (Coarsest):** `method × year` (procedure-level fallback)

**Automated Fallback Frequency Audit (June 2021 ProZorro Sample, 10,000 tenders):**
- **Level 0:** 9,697 tenders (**97.0%**) — finest CPV 2-digit normalization maintained
- **Level 1:** 201 tenders (**2.0%**)
- **Level 2:** 88 tenders (**0.9%**)
- **Level 3:** 14 tenders (**0.1%**)
- **Ungrouped:** 0 tenders (**0.0%**)
- *Integrity guard:* An automated warning logs if Level 0 coverage drops below 50.0%, flagging when peer segmentation has become overly fine-grained for the available data volume.

All assignments and levels are recorded in `tenders_gold.parquet`.

## Technical Details

For each indicator, the peer-normalized score is the within-group percentile rank:

```python
df['score_pctile'] = df.groupby(['method', 'sector_1d', 'value_band', 'year'])['raw_score'].rank(pct=True)
```

The composite score is a weighted average of indicator percentiles, then re-ranked within the peer group.

## Innocent Explanations / Caveats

- Small peer groups are inherently noisy. Always show `n_peer_group` alongside any score.
- Some sectors structurally have low competition (defence, specialized infrastructure). The group absorbs this — but the group itself may be flagged if competition is lower than the average of its own type.
- Regional differences may persist even after method × sector × value normalization.

## Fairness Considerations

Small local suppliers and remote regions may still be disadvantaged if:
- Their CPV codes are not granular enough to form meaningful peer groups
- Value band thresholds don't reflect regional price levels

This must be checked and reported in `docs/methods.md §10`.

## Related Concepts

- [[concepts/composite-score]]
- [[concepts/risk-indicators]]
- [[connections/peer-groups-and-fairness]]
