---
title: "Entity Resolution — Probabilistic Record Linkage"
type: concept
tags: [entity-resolution, splink, rapidfuzz, deduplication]
sources: []
last_updated: 2026-10-18
---

# Entity Resolution

## What It Is

Entity resolution (ER) — also called record linkage or deduplication — is the task of deciding whether two records in a dataset refer to the same real-world entity. In procurement data, the same company may appear under dozens of name variants: "Acme Ltd", "ACME LIMITED", "Acme Ltd.", "Акме ТОВ". Without resolution, concentration metrics (HHI, repeat-winner rate) are drastically underestimated.

## Why It Matters for This Project

Concentration indicators are only meaningful if buyer and supplier records are correctly unified. ER quality directly controls metric quality. Errors propagate in both directions: false merges inflate concentration; missed merges deflate it. We must measure and report precision and recall.

## Technical Details

### Step 1: Use official identifiers first

Where a tax number, company registration number, or EDRPOU (Ukraine) is present, use it directly. Only apply string matching to records without a stable identifier.

### Step 2: Name normalization

```python
import re
def normalize_name(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r'[^\w\s]', ' ', s)   # strip punctuation
    # Expand common legal suffixes
    for full, abbr in [('limited', 'ltd'), ('товариство з обмеженою', 'тов'), ...]:
        s = s.replace(full, abbr)
    return ' '.join(s.split())       # collapse whitespace
```

### Step 3: Blocking

Blocking reduces the O(n²) comparison space to tractable candidate pairs:
- Shared 3-gram tokens in the name
- Same region/locality prefix
- Same EDRPOU prefix (first 4 digits)

### Step 4: Similarity scoring

- **RapidFuzz:** token sort ratio, token set ratio — fast, good for name variants
- **Splink:** Fellegi-Sunter probabilistic model — combines multiple fields (name, address, ID) with EM-estimated weights. More principled than a single similarity score.

### Step 5: Clustering

Connected-component clustering of all pairs above the match threshold. Every cluster becomes one canonical entity.

### Step 6: Audit table

Every merge is recorded:

| cluster_id | raw_id | raw_name | canonical_name | evidence | match_probability |
|------------|--------|----------|----------------|----------|------------------|

### Measuring quality

Hand-label a random sample of 300–500 candidate pairs (positive and negative). Compute:
- **Precision:** TP / (TP + FP) — of pairs we linked, how many are truly the same entity?
- **Recall:** TP / (TP + FN) — of truly-same pairs, how many did we find?
- **F1:** harmonic mean

## Innocent Explanations / Caveats

- Some name variation is deliberate (subsidiaries, joint ventures)
- Cross-language transliteration adds noise (Cyrillic ↔ Latin)
- Company registration dates matter: the same name may be reused by different companies

## Related Concepts

- [[concepts/herfindahl-hirschman-index]]
- [[concepts/validation-without-labels]]
- [[connections/er-and-concentration-metrics]]
