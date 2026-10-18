---
title: "Validation Without Ground-Truth Labels"
type: concept
tags: [validation, unsupervised, evaluation, methodology]
sources: []
last_updated: 2026-10-18
---

# Validation Without Ground-Truth Labels

## What It Is

In supervised ML, you validate a model by checking predictions against held-out true labels. In procurement risk scoring, there are no reliable true labels — no dataset credibly labels contracts as "corrupt" or "clean." This is the core methodological challenge of the project.

## Why It Matters for This Project

Without a validation strategy, the project is just a scoring function with no evidence that the scores mean anything. This section is what separates this project from a tutorial exercise.

## The Multi-Pronged Strategy

### 1. Entity Resolution Quality (objective)

This one *can* be measured directly:
- Hand-label 300–500 candidate pairs
- Compute precision, recall, F1
- Report thresholds tested and the chosen operating point

### 2. Convergent Validity (indirect)

Do high-risk scores correlate with proxies that were *held out* of the score?

**Held-out proxy:** post-award value increases (amendments). If a contract was flagged by the composite score before the amendments were known, and it later had a large value increase, that is supporting evidence — though not proof — that the score captures something real.

Compute Spearman ρ between composite risk score and (amendment magnitude / award value), within peer groups.

### 3. Known-Case Check (qualitative, illustrative)

- Compile publicly reported procurement cases from the country (from news archives, anti-corruption agency reports)
- Look up where they rank in our scoring
- Report: what percentile were they in? Which flags fired?
- Frame honestly: small sample, selected by availability, not a performance figure

### 4. Stability (robustness)

A score that changes dramatically under minor perturbations is unreliable:
- Change indicator weights (equal → literature-informed → random within plausible range)
- Bootstrap peer-group membership (resample with replacement)
- Compare year-N ranking with year-N-1 ranking for the same buyers

Report Spearman rank correlation for each perturbation. High ρ = stable = trustworthy.

### 5. Manual Review of Top Flags

Read the top 25–50 flagged contracts individually. Categorize:
- Plausible innocent explanation (document it)
- Genuinely anomalous (describe why)
- Insufficient information

The share with plausible innocent explanations is your honest false-positive estimate. Report it.

### 6. Temporal Back-Test of Competition Model

The LightGBM model is trained on years 1–N-1 and tested on year N. This is a proper temporal validation — it checks whether the patterns learned in the past predict competition outcomes in the future.

### 7. Baseline Comparison

What does the composite score add over a naive ranking?
- Rank by single-bidder rate alone
- Rank by composite score
- Compare overlap in top-50, precision against the known-case check, and stability

## Innocent Explanations / Caveats

No validation strategy here constitutes proof. The honest position: the score is *consistent with* tracking elevated risk; it is not *proven* to do so. State this clearly in the methods write-up and model card.

## Related Concepts

- [[concepts/composite-score]]
- [[concepts/entity-resolution]]
- [[concepts/isolation-forest]]
