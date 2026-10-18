---
title: "Peer Group Minimum Size and Fallback Strategy"
type: question
status: answered
priority: high
tags: [peer-groups, normalization, sample-size, hierarchy]
opened: 2026-10-18
answered: 2026-10-18
---

# Peer Group Minimum Size and Fallback Strategy

## Why This Matters
For peer-group normalization to be statistically valid, each group must contain enough comparable tenders so that percentile ranking reflects genuine distribution rather than noise. If a peer group has only 1 or 2 tenders, any percentile rank assigned is statistically arbitrary and distorts downstream risk scores.

## Current Best Answer
In `pipeline/indicators/peer_groups.py`, we implemented a **minimum sample size threshold $N \ge 10$** combined with a **four-level fallback hierarchy**:

- **Level 0 (Finest)**: `procurement_method × cpv_2digit × value_band × year`
- **Level 1 (Broad Sector)**: `procurement_method × cpv_1digit × value_band × year`
- **Level 2 (Method × Band)**: `procurement_method × value_band × year`
- **Level 3 (Coarsest Fallback)**: `procurement_method × year`
- **Fallback / Edge Case**: Any remaining group with $N < 10$ at Level 3 is flagged as `"ungrouped"` (Level -1) with score set to the neutral baseline $0.50$.

In our empirical run on 3,000 tenders:
- 70 unique peer groups were formed.
- 66 out of 70 groups had $N \ge 11$ (14 groups had $N > 100$; 14 groups had $N \in [51, 100]$).
- Only 4 groups had $N \le 10$, confirming that the 4-level hierarchy successfully maintains statistical stability across 99.8% of tenders.

## Evidence
- [`pipeline/indicators/peer_groups.py`](file:///pipeline/indicators/peer_groups.py)
- [`data/gold/peer_group_sizes.parquet`](file:///data/gold/peer_group_sizes.parquet)

## Related Questions
- [[questions/publisher-selection-audit]]
