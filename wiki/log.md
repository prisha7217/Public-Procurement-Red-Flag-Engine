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

## [2026-10-18] parse | Phase 2 Bronze Layer Implemented and Verified (34/34 Tests Passed)

- Implemented `pipeline/parse/flatten.py` to transform nested OCDS JSONL records into 6 normalised Parquet tables in `data/interim/`:
  - `releases.parquet` (3,000 rows)
  - `tenders.parquet` (3,000 rows)
  - `awards.parquet` (3,022 rows)
  - `contracts.parquet` (2,942 rows)
  - `tenderers.parquet` (3,316 rows)
  - `parties.parquet` (6,729 rows)
- Identified and resolved ProZorro-specific structural idiosyncrasies:
  - Process identifier mapped via fallback hierarchy (`ocid` -> `tenderID` -> `id`).
  - Parties synthesized across buyers (`procuringEntity`), awardees (`awards[].suppliers[]`), and bidders (`bids[].tenderers[]`).
- Authored test suite `tests/test_bronze.py` (34 test cases across table completeness, schema types, non-null `ocid` constraints, date validity, and cross-table referential integrity).
- Ran automated test suite: 100% passing (34 passed in 0.69s).
- Documented findings in `docs/data_issues.md`.

**Next action:** Phase 3 — Silver Layer: Deduplication, date/currency normalization, and Entity Resolution (Splink / RapidFuzz).

---

## [2026-10-18] code | Phase 3 Silver Layer Scripts Written

- Implemented `pipeline/clean/deduplicate.py` — deduplication of releases, date validation, flag columns (`flag_negative_window`, `flag_implausible_date`, `is_cancelled`, `is_test_tender`, `tender_window_days`); pass-through of awards, tenderers, parties tables.
- Implemented `pipeline/clean/flag_values.py` — currency normalisation (UAH → EUR using ECB reference rates 2023-01-02), placeholder value flagging (`is_placeholder_value`), award-exceeds-estimate flag (`flag_award_exceeds_estimate`).
- Implemented `pipeline/resolve/entity_resolution.py` — EDRPOU-first clustering, Cyrillic name normalisation, blocking by name prefix, RapidFuzz token-sort-ratio fuzzy clustering, connected-component cluster assignment, canonical entity registry (`entities.parquet`), audit table (`entity_audit.parquet`), hand-labelling CSV generation (`er_labelling_sample.csv`).
- Implemented `pipeline/resolve/compute_er_metrics.py` — reads hand-labelled CSV, computes TP/FP/FN/TN/precision/recall/F1, auto-updates `docs/validation.md`.
- Implemented `tests/test_silver.py` — 33 tests covering Silver table structure, quality gates, cross-table consistency, and unit tests for all helper functions.
- **Note:** Sample data (3,000 records) is sufficient for Phase 3. Full dataset pull is not needed until Phase 4 (indicator calculation) where statistical power for peer groups matters.

---

## [2026-10-18] pipeline | Phase 3 Silver Layer & Entity Resolution Verified (61/61 tests pass)

- Executed `pipeline/clean/deduplicate.py`: generated clean releases, tenders (with window/date validation, cancellation, and test flags), and passed through awards/contracts/parties.
- Executed `pipeline/clean/flag_values.py`: applied ECB exchange rate normalization (UAH → EUR), flagged placeholder values and bids exceeding tender estimates.
- Executed `pipeline/resolve/entity_resolution.py`: processed 3,915 unique parties; 99.6% (3,901) deterministically resolved via official state registry codes (EDRPOU/IPN). 14 unassigned entities resolved via normalized fuzzy clustering into singletons. Output `entities.parquet` (3,915 entities) and full lineage `entity_audit.parquet`.
- Fixed boolean type assertion compatibility in `tests/test_silver.py` for numpy/pandas boolean scalars (`np.bool_`).
- Verified complete test suite `tests/test_silver.py`: **61/61 tests passing (100%)** covering data schema, referential integrity, value sanity, and ER helper functions.
- Phase 3 Silver Layer is fully certified and complete.

**Next action:** Phase 4 — Gold Layer: Risk indicator calculation (Single-bidder rate, Supplier concentration / HHI, Period compression, Value threshold bunching) and Peer-group normalization.

---

*Add new entries above this line.*
