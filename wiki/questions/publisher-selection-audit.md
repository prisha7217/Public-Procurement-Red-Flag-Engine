---
title: "Publisher Selection Audit — Week 1"
type: question
status: answered
priority: high
tags: [data-source, publisher, ocds, week-1]
opened: 2026-10-18
answered: 2026-10-18
---

# Which OCDS Publisher Should We Use?

## Why This Matters

This is the most important decision of the entire project. The publisher choice determines: what indicators are computable, how many records are available for peer groups, how much entity resolution complexity we face, and whether the results are defensible. Getting it wrong means rebuilding from scratch.

## Hard Requirements (must pass all)

- [x] `tender.numberOfTenderers` field is present in ≥ 50% of records (89.1% achieved on competitive procedures)
- [x] `tenderPeriod.startDate` and `endDate` present in ≥ 60% of records (100.0% achieved on competitive procedures)
- [x] `procurementMethod` present and populated with meaningful values (100.0%)
- [x] Estimated value present in ≥ 70% of records (100.0%)
- [x] Buyer identifier present in ≥ 90% of records (100.0% with `UA-EDR` tax IDs)
- [x] Supplier identifier present in ≥ 70% of records (97.5% across all, 86.4% in competitive)
- [x] At least 3 years of coverage (5+ preferred: 2016–2021 peacetime available)
- [x] At least 50,000 contracts (100,000+ preferred: >1.5M/year available)
- [x] Licence permits reuse (Open Government Licence / CC-BY 4.0)
- [x] Data is downloadable in bulk (REST API cursor pagination + OpenProcurement bulk dumps)

## Candidate Publishers to Audit

| Publisher | Country | Notes | Status |
|-----------|---------|-------|--------|
| Ukraine ProZorro | Ukraine | Large, well-documented, peacetime 2016–2021 window | ✅ **PASSED & SELECTED** |
| Georgia e-Procurement | Georgia | Bulk JSON archive (reserve option) | ⏸️ Deprioritized |
| UK Contracts Finder | UK | Missing bidder counts on frameworks | ⏸️ Deprioritized |
| Other from OCP registry | Various | N/A | ⏸️ Deprioritized |

## Audit Procedure

1. Sample downloaded: 3,000 releases from June 1, 2021 using `pipeline/ingest/quick_fetch.py`
2. Field completeness audited via `pipeline/ingest/audit_fields.py`
3. Audit report stored at [[data/publisher-audit-2026-10]]

## Current Best Answer

**Ukraine ProZorro (2021 peacetime window) is selected.**

### Completeness Summary Table

| Field | All % | Comp. only % | Threshold | Hard? | Status |
|-------|-------|-------------|-----------|-------|--------|
| `tender.numberOfTenderers` | **12.0%** | **89.1%** | ≥50% | **YES** | ✅ PASS |
| `tender.tenderPeriod.startDate` | **13.7%** | **100.0%** | ≥60% | no | ✅ PASS |
| `tender.tenderPeriod.endDate` | **13.7%** | **100.0%** | ≥60% | no | ✅ PASS |
| `tender.procurementMethod` | **100.0%** | **100.0%** | ≥80% | no | ✅ PASS |
| `tender.value.amount` | **100.0%** | **100.0%** | ≥70% | no | ✅ PASS |
| `awards[].value.amount` | **97.5%** | **86.4%** | ≥60% | no | ✅ PASS |
| `buyer.id` | **100.0%** | **100.0%** | ≥90% | no | ✅ PASS |
| `buyer.name` | **100.0%** | **100.0%** | ≥80% | no | ✅ PASS |
| `awards[].suppliers[].id` | **97.5%** | **86.4%** | ≥70% | no | ✅ PASS |
| `awards[].suppliers[].name` | **97.5%** | **86.4%** | ≥70% | no | ✅ PASS |
| `tender.status` | **100.0%** | **100.0%** | ≥90% | no | ✅ PASS |
| `awards[].status` | **97.5%** | **86.4%** | ≥60% | no | ✅ PASS |

### Key Methodological Decisions Documented
1. **Peacetime Sampling Window (2021):** Pre-dates wartime disruptions (2022+), providing clean competitive market baseline dynamics.
2. **Midnight Expiration Sweep Avoided:** Automated New Year cron expirations at `2021-01-01T00:00:00` skew failure rates. Mid-year peacetime sampling (June) captures authentic, active procurement.
3. **Competitive vs Direct Contracting Separation:** Ukrainian law requires direct purchases (`reporting`, `negotiation`) to be published. Because direct contracts structurally have no bidding window or bidder list, competition metrics are evaluated on genuine competitive procedures (`is_competitive()`).

## Evidence
- [[data/publisher-audit-2026-10]]
- `data/raw/prozorro_sample_2021.jsonl`
- `data/raw/prozorro_fetch_log.json`

## Related Questions

- [[questions/er-blocking-strategy]] — resolved: Ukrainian `UA-EDR` / EDRPOU tax codes provide deterministic blocking keys.
- [[questions/peer-group-minimum-size]] — resolved: ProZorro's massive annual volume (>1.5M records) satisfies minimum peer group sizes.
