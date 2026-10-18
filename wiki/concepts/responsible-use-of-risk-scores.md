---
title: "Responsible Use of Risk Scores"
type: concept
tags: [ethics, governance, triage, model-card, explainability]
sources: [sources/ocp-red-flags-guidance, docs/model_card]
last_updated: 2026-10-18
---

# Responsible Use of Risk Scores

## What It Is
Responsible use of risk scores refers to the operational and ethical boundaries governing how algorithmic red flags, percentile rankings, and anomaly scores are communicated, interpreted, and acted upon in public procurement oversight. The primary ethical principle is: **a red flag is an audit triage heuristic, never an accusation of fraud or illegality.**

## Why It Matters for This Project
In public procurement data science, falsely labelling an honest public servant or business as corrupt carries severe reputational, legal, and operational consequences. Because fraud is concealed and no ground-truth labels exist, algorithms detect statistical non-conformity, not criminal intent. Responsible use guarantees:
1. Decision support is strictly assistive: algorithms prioritize human investigatory effort, never triggering automated sanctions.
2. Innocent operational explanations are presented alongside every risk indicator.
3. Model limitations and uncertainty are surfaced prominently in user-facing dashboards.

## Technical Details
The engine embeds responsible use directly into system design and presentation architecture:
1. **Model Card Integration:** Formal documentation following Mitchell et al. (2019) integrated directly into the dashboard (`app/pages/4_Methodology_&_Validation.py`), declaring intended applications, out-of-scope uses, and known data constraints.
2. **Transparent Explainability:** Local feature attributions via TreeExplainer SHAP values break down every model score into understandable directional pushes (+/-) rather than presenting opaque numbers.
3. **Peer Group Context:** Rather than calculating global raw indicator scores, all indicators are calibrated strictly within peer groups (CPV sector, value band, procedure, year) to avoid penalizing specialized industries or small rural buyers.
4. **Sample Size Disclosures:** Every statistical calculation explicitly displays underlying tender and peer group counts ($N$).
5. **Operational Triage Quotas vs. Empirical Findings:** Risk tier cutoffs (e.g. Critical = top 10%, High = 75th–90th percentile) and anomaly detection budgets (e.g. top 10% contamination rate) are explicitly documented as **pre-configured operational triage allocations** calibrated to available auditor bandwidth. The system explicitly avoids tautological claims presenting these hyperparameter thresholds as empirical discoveries of fraud prevalence.
6. **Data Privacy & Sole Proprietor (FOP/IPN) Redaction:** In jurisdictions like Ukraine, sole proprietors (*Фізична особа-підприємець* / FOP) are identified by 10-digit Individual Taxpayer Numbers (IPN / ІПН), which directly encode the natural person's date of birth and biological sex. To uphold GDPR and Ukrainian data privacy laws when publishing triage lists, the system sanitizes all 10-digit IPNs via regex masking (`303****512`), while leaving corporate 8-digit EDRPOU entity codes intact.

## Innocent Explanations / Caveats
Every single red-flag indicator possesses legitimate administrative, economic, or logistical justifications:
- **Single Bidder:** Intellectual property or patent exclusivity; severe geographical remoteness; specialized technical goods.
- **Non-Open Procedure:** Regulated state of emergency, wartime disaster recovery (e.g. CMU Resolution 1178), utility network monopolies.
- **Short Submission Window:** Off-the-shelf commodity reorders with pre-qualified rosters; legally expedited emergency frameworks.
- **Award Value Overrun:** Macroeconomic inflation, foreign currency devaluation on imported equipment, unforeseen soil conditions in civil works.
- **High Supplier Concentration (HHI):** Natural monopolies (district heating, water grid), single operational supplier in rural districts.
- **Repeat Winner:** Proven supplier reliability, economies of scale, superior logistics under competitive multi-year framework agreements.

## Sources
- [[sources/ocp-red-flags-guidance]]
- `docs/model_card.md`
- `docs/methods.md`

## Related Concepts
- [[concepts/risk-indicators]]
- [[concepts/peer-normalization]]
- [[concepts/composite-score]]
- [[concepts/lightgbm-shap]]
- [[concepts/validation-without-labels]]
