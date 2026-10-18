---
title: "What Blocking and Matching Strategy Minimizes Entity Resolution Errors in Ukrainian Procurement?"
type: question
status: answered
priority: high
tags: [entity-resolution, blocking, splink, rapidfuzz, edrpou, phase-3]
opened: 2026-10-18
answered: 2026-10-18
---

# What Blocking and Matching Strategy Minimizes Entity Resolution Errors in Ukrainian Procurement?

## Why This Matters

Public procurement records in Ukraine contain thousands of supplier and procuring entity names with spelling variants, legal form abbreviations (ТОВ, ПП, КП, ТОВАРУ), whitespace discrepancies, and branch office notations. Failing to resolve entities fractures supplier win counts and distorts concentration metrics like the Herfindahl-Hirschman Index ([[concepts/herfindahl-hirschman-index]]). However, quadratic pairwise comparison ($O(N^2)$) across hundreds of thousands of party records is computationally intractable without an efficient, high-precision blocking scheme.

## Current Best Answer

A two-tiered **registry-first deterministic blocking + fuzzy fallback** strategy:

1. **Deterministic Primary Pass (State Identifier):**
   - Ukrainian public procurement mandates state registry codes: **EDRPOU** (8 digits for legal entities) or **IPN** (10–12 digits for individual entrepreneurs).
   - In ProZorro, 99.6% (3,901 of 3,915 unique parties in the Phase 3 sample) possessed a clean identifier. These resolve deterministically with ~100% precision with zero pairwise comparisons required.

2. **Fuzzy Fallback Pass (Unassigned Parties):**
   - For records without valid registry codes, text normalisation removes legal entity prefixes (ТОВ, ПП, КП, ФОП, АТ), strips punctuation, and standardizes Cyrillic characters.
   - **Blocking Key:** First 6 characters of the normalized legal name.
   - **Pairwise Metric:** RapidFuzz `token_sort_ratio` $\ge 88$.
   - **Clustering:** Connected components build canonical clusters, ensuring all variants map to a consistent `entity_id`.

## Evidence
- Implemented in `pipeline/resolve/entity_resolution.py`
- [[concepts/entity-resolution]]
- `data/processed/entities.parquet` (3,915 resolved entities)
- Lineage audit log: `data/processed/entity_audit.parquet`

## Related Questions
- [[questions/publisher-selection-audit]]
