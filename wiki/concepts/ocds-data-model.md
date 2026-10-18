---
title: "Open Contracting Data Standard (OCDS) — Data Model"
type: concept
tags: [ocds, data-model, ingestion]
sources: []
last_updated: 2026-10-18
---

# OCDS Data Model

## What It Is

The Open Contracting Data Standard (OCDS) is an open data schema for government procurement. It organises information about a contracting process into a hierarchy of **releases** — snapshots of the process at a point in time — identified by an `ocid` (Open Contracting ID).

## Core Structure

```
contracting process (ocid)
  └── releases (one per event: planning, tender, award, contract, implementation)
        ├── parties[]         — buyers, suppliers, tenderers
        ├── planning          — budget, rationale
        ├── tender            — procedure, dates, estimated value, documents
        │     └── tenderers[] — list of firms that submitted bids
        ├── awards[]          — who won, at what value
        ├── contracts[]       — executed contracts
        │     └── implementation — actual spend, milestones
        └── amendments[]      — post-award changes
```

## Key Fields for This Project

| Field | OCDS path | Required for |
|-------|-----------|-------------|
| Number of tenderers | `tender.numberOfTenderers` | Competition indicators |
| Tender start | `tender.tenderPeriod.startDate` | Timing indicators |
| Tender end | `tender.tenderPeriod.endDate` | Timing indicators |
| Procurement method | `tender.procurementMethod` | Peer grouping |
| Estimated value | `tender.value.amount` | Value indicators, peer grouping |
| Award value | `awards[].value.amount` | Value indicators |
| Contract value | `contracts[].value.amount` | Value indicators |
| Buyer ID | `buyer.id` | Entity resolution |
| Supplier ID | `awards[].suppliers[].id` | Entity resolution |
| CPV code | `tender.items[].classification.id` | Peer grouping |
| Amendment values | `contracts[].amendments[].value` | Post-award increase |

## Why It Matters for This Project

All indicators depend on correct parsing of these fields. The field completeness audit (Week 1) determines which publishers have enough populated fields to compute the required indicators. If `tender.numberOfTenderers` is missing, competition indicators cannot be computed — a hard disqualifier.

## Innocent Explanations / Caveats

- Not all publishers implement all fields — schema is aspirational
- Multiple releases per `ocid` require deduplication (keep the latest, or compile)
- Currency field (`value.currency`) may change within a dataset
- `procurementMethod` values vary by publisher despite the standard's enum

## Related Concepts

- [[concepts/peer-normalization]]
- [[concepts/entity-resolution]]
- [[concepts/bronze-silver-gold]]
