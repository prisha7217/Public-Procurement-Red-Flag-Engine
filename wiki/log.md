# Wiki Log — Chronological Record

> Append-only. Every ingest, query, lint pass, and structural change is recorded here.

---

## [2026-10-18] init | Wiki created

- Wiki scaffolded from project brief
- Directory structure created: `wiki/sources/`, `wiki/concepts/`, `wiki/entities/`, `wiki/questions/`, `wiki/data/`, `wiki/connections/`
- Index, overview, and log initialized
- AGENTS.md and CLAUDE.md schema written
- 0 sources ingested; ready for Phase 8 (first ingest)

**Next action:** Ingest the OCDS standard documentation and the Fazekas et al. paper on procurement risk indicators.

---

## [2026-10-18] audit | Publisher Selection Completed (Ukraine ProZorro 2021)

- Downloaded 3,000 OCDS releases from Ukraine ProZorro peacetime window (June 1, 2021) using `pipeline/ingest/quick_fetch.py`.
- Conducted field completeness audit via `pipeline/ingest/audit_fields.py`:
  - `tender.numberOfTenderers`: 89.1% in competitive procedures (hard threshold ≥ 50% PASSED).
  - `tenderPeriod.startDate` / `endDate`: 100.0% in competitive procedures (threshold ≥ 60% PASSED).
  - `procurementMethod`, `value.amount`, `buyer.id`, `buyer.name`, `status`: 100.0% PASSED.
  - `awards[].suppliers[].id` / `name`: 97.5% across all records, 86.4% in competitive procedures (threshold ≥ 70% PASSED).
- Key methodological findings documented:
  - Avoided midnight New Year cron batch of failed zero-bid tender expirations (`2021-01-01T00:00:00`) by switching to mid-year peacetime sampling.
  - Separated competitive procedures from direct reporting (`reporting`, `negotiation`) in indicator denominators.
- Question [[questions/publisher-selection-audit]] marked as `answered`.
- Data audit report created at [[data/publisher-audit-2026-10]].

**Next action:** Step 2 — Bronze → Silver relational schema parsing (`releases` → `tenders`, `buyers`, `bids`, `awards` Parquet tables).

---

*Add new entries above this line.*
