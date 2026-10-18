---
title: "Bronze, Silver, Gold Lakehouse Pattern"
type: concept
tags: [data-engineering, bronze-layer, schema, parquet, pipeline]
sources: []
last_updated: 2026-10-18
---

# Bronze, Silver, Gold Lakehouse Pattern

## What It Is
The **Medallion Architecture** (Bronze → Silver → Gold) is a data engineering design pattern that structures data into progressively refined layers:
- **Bronze (Raw / Relational Extraction):** Unmodified, typed relational extractions of source records. Retains all history and lineage with no lossy filtering.
- **Silver (Cleaned & Conformed):** Deduplicated, validated, type-coerced, currency-standardized, and entity-resolved tables.
- **Gold (Feature & Analytics Store):** Aggregated metrics, peer-normalized risk indicators, anomaly flags, and dashboard-ready league tables.

## Why It Matters for This Project
OCDS procurement data from publishers like Ukraine ProZorro is deeply nested JSON containing arrays of releases, tender documents, milestones, awards, contracts, and bidders. 
Attempting to calculate indicators directly on nested JSON leads to fragile scripts, impossible debugging, and poor performance. The Bronze layer decouples OCDS parsing from statistical and machine learning logic, providing strict schema enforcement, 100% relational integrity, and blazing fast columnar Parquet queries.

## Technical Details
In this pipeline, Phase 2 implements the Bronze Layer via `pipeline/parse/flatten.py`:
1. **Input:** Raw JSON Lines releases (`data/raw/prozorro_sample_2021.jsonl`).
2. **Schema Output (in `data/interim/`):**
   - `releases.parquet`: Provenance table (one row per raw release with `ocid`, `release_id`, `date`, `tag`, `source_line`).
   - `tenders.parquet`: Process-level table (one row per contracting process, deduplicated keeping latest release per `ocid`).
   - `awards.parquet`: Individual award decisions (`award_id`, `value_amount`, supplier arrays).
   - `contracts.parquet`: Concluded contracts (`contract_id`, `date_signed`, value, implementation).
   - `tenderers.parquet`: Bidder link table (`ocid` → `party_id`).
   - `parties.parquet`: Normalized master organization table with associated roles (`buyer`, `supplier`, `tenderer`).
3. **Idempotency & Defense:**
   - Implements hierarchical process identification fallback (`ocid` → `tenderID` → `id`).
   - All dates coerced to ISO-8601 UTC timestamps in Parquet.
   - Comprehensive automated test suite (`tests/test_bronze.py`) validating non-null `ocid`, foreign key integrity, and column presence.

## Innocent Explanations / Caveats
- Bronze data contains duplicates, incomplete tenders, cancelled procedures, and direct non-competitive purchases. **No filtering must occur in Bronze**; filtering must strictly be deferred to Silver and Gold with documented audit trails.
- Different OCDS publishers structure identifier keys differently (e.g. ProZorro uses `tenderID` at root rather than standard OCDS `ocid`). The ingestion parser must accommodate publisher dialect without corrupting the canonical schema.

## Sources
- [[concepts/ocds-data-model]]
- [[data/publisher-audit-2026-10]]

## Related Concepts
- [[concepts/entity-resolution]]
- [[concepts/peer-normalization]]
