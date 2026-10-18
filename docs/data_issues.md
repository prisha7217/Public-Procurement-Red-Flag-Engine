# Data Issues Log

> Running record of every data quality problem encountered, how it was detected, and what was decided. This becomes a key section of the methods write-up.

---

## Format

Each entry follows this structure:

```
### [YYYY-MM-DD] Issue title
- **Detected by:** (manual inspection / data test / visualisation)
- **Description:** What the problem is
- **Scale:** How many rows / what share of the dataset is affected
- **Decision:** What was done (drop, flag, impute, keep with note)
- **Justification:** Why this decision is defensible
- **Impact on indicators:** Which indicators are affected and how
```

---

## Log

### [2026-10-18] Log initialized
- **Detected by:** Project initialization
- **Description:** Log created. No data loaded yet.
- **Decision:** Awaiting publisher selection (Week 1 audit)

### [2026-10-18] ProZorro Native Export Schema: Missing top-level ocid and flat party representations
- **Detected by:** Automated data tests (`tests/test_bronze.py`) in Phase 2
- **Description:** ProZorro's native API dump omits the standard OCDS top-level `ocid` key, using `tenderID` (e.g. `UA-2021-06-01-000012-a`) and `id` instead. Furthermore, ProZorro does not supply a separate OCDS `parties[]` array; organizations are dispersed across `procuringEntity`, `awards[].suppliers[]`, and `bids[].tenderers[]`.
- **Scale:** 100% of records (3,000 raw releases).
- **Decision:** Updated `pipeline/parse/flatten.py` to extract `ocid` via prioritized fallback (`ocid -> tenderID -> tender.tenderID -> id`). Synthesized the `parties` table by aggregating distinct entities and roles from `procuringEntity` (role: buyer), `awards[].suppliers[]` (role: supplier), and `bids[].tenderers[]` (role: tenderer). For single-source direct reporting procedures, supplier awardees are linked as tenderers.
- **Justification:** Preserves relational integrity across all downstream tables without losing contracting linkage or distorting deduplication logic.
- **Impact on indicators:** Crucial for all indicators: without `ocid`, deduplication collapsed the entire dataset to a single record. With this fix, all 3,000 tenders, 3,022 awards, 2,942 contracts, 3,316 tenderers, and 6,729 parties are cleanly relational and ready for Silver cleaning and Entity Resolution.

---

*Add new entries above this line as you work through the data.*
