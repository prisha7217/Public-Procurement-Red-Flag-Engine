---
title: "Publisher Field Completeness Audit (October 2026)"
type: data
publisher: Ukraine ProZorro
sample_size: 3000
date_run: 2026-10-18
status: passed
---

# OCDS Field Completeness Audit — Ukraine ProZorro (2021 Sample)

## Audit Metadata
- **Source File:** `data/raw/prozorro_sample_2021.jsonl`
- **Audit Script:** `pipeline/ingest/audit_fields.py`
- **Fetch Script:** `pipeline/ingest/quick_fetch.py`
- **Sampling Window:** 2021-06-01 (Peacetime mid-year operational data)
- **Total Records:** 3,000
- **Competitive Procedures:** 405 (13.5% of total; remaining 86.5% are direct contracts/reporting)
- **Hard Requirement Threshold:** `tender.numberOfTenderers` ≥ 50% on competitive procedures

## Completeness Results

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

## Methodological Findings

1. **Avoid Year-End Batch Artifacts:** Sampling around `2021-01-01T00:00:00` captures an automated queue sweep of expired tenders that failed with zero bids. Sampling mid-year (June 2021) captures genuine, representative procurement activity (96.9% complete procedures).
2. **Competitive vs Direct Reporting Denominators:** Under Ukrainian law, all direct off-the-shelf purchases must be reported on ProZorro as `reporting` notices. Because direct purchases structurally have no bidding period (`tenderPeriod`) and no competing bidders, competition metrics must be evaluated on the competitive subset (`is_competitive()`) to avoid false-negative pipeline disqualification.
3. **Identifier Quality:** Buyer tax identifiers (`UA-EDR` / EDRPOU) and supplier identifiers are populated in 100% of awards, providing strong foundations for entity resolution.
