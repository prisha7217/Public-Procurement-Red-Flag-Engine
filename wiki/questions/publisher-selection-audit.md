---
title: "Publisher Selection Audit — Week 1"
type: question
status: open
priority: high
tags: [data-source, publisher, ocds, week-1]
opened: 2026-10-18
answered:
---

# Which OCDS Publisher Should We Use?

## Why This Matters

This is the most important decision of the entire project. The publisher choice determines: what indicators are computable, how many records are available for peer groups, how much entity resolution complexity we face, and whether the results are defensible. Getting it wrong means rebuilding from scratch.

## Hard Requirements (must pass all)

- [ ] `tender.numberOfTenderers` field is present in ≥ 50% of records
- [ ] `tenderPeriod.startDate` and `endDate` present in ≥ 60% of records
- [ ] `procurementMethod` present and populated with meaningful values
- [ ] Estimated value present in ≥ 70% of records
- [ ] Buyer identifier present in ≥ 90% of records
- [ ] Supplier identifier present in ≥ 70% of records
- [ ] At least 3 years of coverage (5+ preferred)
- [ ] At least 50,000 contracts (100,000+ preferred)
- [ ] Licence permits reuse
- [ ] Data is downloadable in bulk (not page-by-page only)

## Candidate Publishers to Audit

| Publisher | Country | Notes | Status |
|-----------|---------|-------|--------|
| Ukraine ProZorro | Ukraine | Large, well-documented, but wartime disruption 2022+ | 🔲 To audit |
| Georgia e-Procurement | Georgia | Bulk JSON archive | 🔲 To audit |
| UK Contracts Finder | UK | OCDS API + bulk; check bidder count coverage | 🔲 To audit |
| Other from OCP registry | Various | Check registry for other OCDS-compliant publishers | 🔲 To audit |

## Audit Procedure

For each candidate:
1. Download a sample (e.g., 1 month of data)
2. Run `pipeline/ingest/field_audit.py` to compute field completeness
3. Check licence at data.open-contracting.org
4. Read the publisher's known data quality notes
5. Note any schema version changes or interruptions in coverage

## Current Best Answer

*(Not yet answered — complete Week 1 audit)*

## Decision Criteria Hierarchy

1. `numberOfTenderers` completeness — if < 50%, drop the publisher
2. Volume (records × years)
3. Identifier quality (tax numbers present? → entity resolution much easier)
4. Licence permissiveness

## Related Questions

- [[questions/er-blocking-strategy]] — depends on identifier quality of chosen publisher
- [[questions/peer-group-minimum-size]] — depends on volume of chosen publisher
