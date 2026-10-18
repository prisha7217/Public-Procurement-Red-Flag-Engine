# Model Card: Public Procurement Red-Flag Engine

> **Version:** 0.1.0 · **Date:** 2026-10-18 · **Author:** Prisha Gupta

---

## Model Details

| Field | Value |
|-------|-------|
| Name | Public Procurement Red-Flag Engine |
| Type | Rule-based composite score + unsupervised anomaly detection + gradient boosting |
| Primary output | Contract-level and buyer-level risk percentiles within peer groups |
| Input data | Open Contracting Data Standard (OCDS) records |
| Language | Python |

---

## Intended Use

**What this is for:**
- Supporting human investigation and prioritization by journalists, auditors, and researchers
- Providing a ranked, filterable view of procurement anomalies for further scrutiny
- Demonstrating transparent, documented risk indicator methodology

**What this is NOT for:**
- Legal or enforcement action of any kind
- Automated decision-making about individuals or organizations
- Definitive identification of corruption or fraud
- Real-time risk scoring without human review

---

## ⚠️ Critical Limitations

1. **A flag is not an accusation.** Every high-risk score has plausible innocent explanations — genuine emergencies, specialized goods with few suppliers, small remote buyers, framework agreements, data entry practices. These are documented for each indicator in `docs/methods.md`.

2. **No ground-truth labels.** This system has not been trained on verified fraud cases. The validation strategy is multi-pronged but indirect. Results must be interpreted with this in mind.

3. **Coverage gaps.** The OCDS data reflects only what was published. Below-threshold contracts, informal procurement, and poorly-reporting buyers are under-represented. High scores may reflect poor data quality rather than bad procurement.

4. **Entity resolution errors.** Merging company records is imperfect. ER quality is reported in `docs/validation.md`. Errors can distort concentration metrics.

5. **Peer group construction.** The validity of peer normalization depends on the quality of sector classification (e.g., CPV codes) and the volume of comparable contracts. Small peer groups are unreliable. Sample sizes are shown throughout.

6. **Temporal context.** Patterns change with policy, wartime conditions, economic shocks. The pipeline records the time period of each score.

7. **Fairness.** Some indicators may systematically disadvantage small or remote buyers, rural suppliers, or sectors with structurally low competition. This is analysed and reported in `docs/methods.md`.

---

## Responsible Use Guidelines

- Always display sample sizes alongside risk scores
- Do not name or highlight individual suppliers without extensive manual review
- Show the "Methodology and Limitations" page to any audience viewing the dashboard
- Do not publish specific scores without the accompanying caveats
- If using results in journalism or policy, commission independent legal review

---

## Performance

See [`docs/validation.md`](validation.md) for all metrics including ER precision/recall, convergent validity, stability analysis, and model metrics.

---

## Data Provenance

Data source: Open Contracting Partnership Data Registry  
Publisher: Ukraine ProZorro (Prozorro.gov.ua) — OCDS publisher code `UA`  
Licence: Open data — Creative Commons Attribution 4.0 (CC-BY 4.0)  
Coverage: 10,000 tender releases · June 2021 peacetime window · 4,060 unique buyers · 46 CPV 2-digit sectors  
File: `data/raw/prozorro_sample_2021.jsonl` (137.4 MB)

---

## Contact

Prisha Gupta · [github.com/prisha7217](https://github.com/prisha7217)
