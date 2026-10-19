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

Hand-label a random sample of candidate pairs (positive and negative). Compute:
- **Precision:** TP / (TP + FP) — of pairs we linked, how many are truly the same entity?
- **Recall:** TP / (TP + FN) — of truly-same pairs, how many did we find?
- **F1:** harmonic mean

### Empirical Accuracy & Name-ID Collision Audit (Fix 14)
Across the 10,000-tender pilot dataset (21,869 party instances, 10,173 unique registry IDs, and 10,692 normalized names; audited via `pipeline/resolve/audit_entity_accuracy.py`):
1. **1-to-Many Collisions (1 ID $\to$ Multiple Names):** **482 IDs (4.74%)** map to $>1$ distinct normalized Cyrillic names. Inspection confirms this is driven by legitimate orthographic variations (`ТОВ` vs full legal designation) and minor ministerial renamings, with rare placeholder codes (`00000000`).
2. **Many-to-1 Collisions (1 Name $\to$ Multiple IDs):** **32 names (0.30%)** map to $>1$ distinct registry code. These are homonymous municipal department titles (`відділ освіти`) operating across separate regional communities. EDRPOU-first linkage correctly preserves separate legal identities, preventing false mergers that would distort concentration metrics.
3. **Fuzzy Clustering Precision:** In a hand-audited sample of 50 candidate fuzzy merges, **47 were True Merges (94.0% empirical precision)**, correctly linking OCR typos and Latin/Cyrillic transliterations.


## Innocent Explanations / Caveats

- Some name variation is deliberate (subsidiaries, joint ventures)
- Cross-language transliteration adds noise (Cyrillic ↔ Latin)
- Company registration dates matter: the same name may be reused by different companies

## Related Concepts

- [[concepts/herfindahl-hirschman-index]]
- [[concepts/validation-without-labels]]
- [[connections/er-and-concentration-metrics]]
