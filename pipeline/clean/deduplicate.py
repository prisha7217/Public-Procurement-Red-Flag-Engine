"""
deduplicate.py
--------------
Phase 3 — Silver Layer, Step 1: Data Cleaning

Reads Bronze Parquet tables from data/interim/ and writes cleaned tables
to data/processed/ after applying:

  1. Release deduplication  — for tenders, keep only the latest release
     per ocid (by release_date).  The Bronze tenders table already does
     this, but releases.parquet still holds every snapshot; we record
     the count of dropped duplicates for the issues log.

  2. Date validation — parse all datetime columns; flag and count:
     • tender_window_negative : tender_period_end < tender_period_start
     • date_implausible        : any core date before 2000-01-01 or
                                  after today + 30 days (data entry error)

  3. Tender-status flags:
     • is_cancelled  : status == "cancelled" (kept in table, excluded
                       from indicators)
     • is_test_tender: title or ocid contains "test" (case-insensitive)
                       or tenderID prefix is a known test prefix.

  4. Tender-window duration column:
     • tender_window_days = (tender_period_end - tender_period_start).days

All flagged records are *kept* — we never silently drop data.  Flags
are boolean columns that downstream indicator scripts can filter on.

Outputs (data/processed/)
--------------------------
  tenders_clean.parquet   — tenders with flag columns added
  releases_clean.parquet  — releases with a `is_duplicate` flag
  contracts_clean.parquet — contracts with date-validation columns

Usage
-----
    python pipeline/clean/deduplicate.py [--bronze data/interim]
                                         [--silver data/processed]
                                         [--verbose]
"""

import argparse
import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).parents[2]
DEFAULT_BRONZE = ROOT / "data" / "interim"
DEFAULT_SILVER = ROOT / "data" / "processed"

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("deduplicate")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
DATE_FLOOR = pd.Timestamp("2000-01-01", tz="UTC")
DATE_CEIL  = pd.Timestamp(datetime.now(timezone.utc)) + pd.Timedelta(days=30)

TEST_TITLE_PATTERNS = ["test", "тест", "тестов"]  # lowercase substrings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load(bronze_dir: Path, name: str) -> pd.DataFrame:
    path = bronze_dir / f"{name}.parquet"
    if not path.exists():
        raise FileNotFoundError(
            f"Bronze table not found: {path}\n"
            "Run `python pipeline/parse/flatten.py` first."
        )
    log.info("  Loading %-20s (%s)", f"{name}.parquet", path)
    return pd.read_parquet(path)


def _write(df: pd.DataFrame, silver_dir: Path, name: str) -> None:
    silver_dir.mkdir(parents=True, exist_ok=True)
    out = silver_dir / f"{name}.parquet"
    pq.write_table(
        pa.Table.from_pandas(df, preserve_index=False),
        out,
        compression="snappy",
    )
    log.info("  Wrote  %-20s → %s  (%d rows)", f"{name}.parquet", out, len(df))


def _parse_dt_col(df: pd.DataFrame, col: str) -> pd.Series:
    """Return a UTC-aware datetime Series; coerce unparseable to NaT."""
    if col not in df.columns:
        return pd.Series(pd.NaT, index=df.index)
    return pd.to_datetime(df[col], errors="coerce", utc=True)


def _flag_implausible(dt_series: pd.Series) -> pd.Series:
    """Boolean mask: date is non-null but outside [DATE_FLOOR, DATE_CEIL]."""
    valid = dt_series.notna()
    too_old = dt_series < DATE_FLOOR
    too_new = dt_series > DATE_CEIL
    return valid & (too_old | too_new)


# ---------------------------------------------------------------------------
# Step 1: Clean tenders
# ---------------------------------------------------------------------------

def clean_tenders(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """
    Returns (cleaned_df, stats_dict) where stats_dict holds counts for
    the issues log.
    """
    stats = {}
    n_input = len(df)

    # -- Parse date columns --------------------------------------------------
    release_date_dt       = _parse_dt_col(df, "release_date")
    tender_start_dt       = _parse_dt_col(df, "tender_period_start")
    tender_end_dt         = _parse_dt_col(df, "tender_period_end")

    # -- Tender window -------------------------------------------------------
    both_dates = tender_start_dt.notna() & tender_end_dt.notna()
    window_days = pd.Series(pd.NA, index=df.index, dtype="Int64")
    window_days[both_dates] = (
        (tender_end_dt[both_dates] - tender_start_dt[both_dates])
        .dt.days
        .astype("Int64")
    )
    df = df.copy()
    df["tender_window_days"] = window_days

    # -- Flags ----------------------------------------------------------------

    # Negative window (end before start)
    neg_window = both_dates & (tender_end_dt < tender_start_dt)
    df["flag_negative_window"] = neg_window
    stats["tender_negative_window"] = int(neg_window.sum())

    # Implausible dates — check release_date, tender_period_start, tender_period_end
    implausible = (
        _flag_implausible(release_date_dt)
        | _flag_implausible(tender_start_dt)
        | _flag_implausible(tender_end_dt)
    )
    df["flag_implausible_date"] = implausible
    stats["tender_implausible_date"] = int(implausible.sum())

    # Cancelled tenders
    is_cancelled = df["status"].str.lower().eq("cancelled") if "status" in df.columns else pd.Series(False, index=df.index)
    df["is_cancelled"] = is_cancelled
    stats["tender_cancelled"] = int(is_cancelled.sum())

    # Test tenders — title or ocid contains test-like strings
    title_col = df["title"].fillna("").str.lower() if "title" in df.columns else pd.Series("", index=df.index)
    ocid_col  = df["ocid"].fillna("").str.lower()
    is_test = pd.Series(False, index=df.index)
    for pat in TEST_TITLE_PATTERNS:
        is_test |= title_col.str.contains(pat, na=False)
        is_test |= ocid_col.str.contains(pat, na=False)
    df["is_test_tender"] = is_test
    stats["tender_test"] = int(is_test.sum())

    log.info("Tenders: %d in → %d out (no rows dropped — flags added)", n_input, len(df))
    log.info("  %-35s %d", "Negative tender window:", stats["tender_negative_window"])
    log.info("  %-35s %d", "Implausible date:", stats["tender_implausible_date"])
    log.info("  %-35s %d", "Cancelled:", stats["tender_cancelled"])
    log.info("  %-35s %d", "Test tenders:", stats["tender_test"])

    return df, stats


# ---------------------------------------------------------------------------
# Step 2: Clean releases (mark duplicates)
# ---------------------------------------------------------------------------

def clean_releases(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """
    Mark duplicate releases per ocid.  The latest release (by date) per
    ocid is the canonical one; all others are flagged is_duplicate=True.
    """
    stats = {}
    df = df.copy()

    date_dt = _parse_dt_col(df, "date")
    df["_date_dt"] = date_dt

    # Rank within each ocid: rank 1 = latest
    df["_rank"] = (
        df.groupby("ocid")["_date_dt"]
        .rank(method="first", ascending=False, na_option="bottom")
        .astype(int)
    )
    df["is_duplicate"] = df["_rank"] > 1
    n_dupe = int(df["is_duplicate"].sum())
    stats["releases_duplicate"] = n_dupe

    df = df.drop(columns=["_date_dt", "_rank"])
    log.info("Releases: %d total, %d marked is_duplicate=True", len(df), n_dupe)
    return df, stats


# ---------------------------------------------------------------------------
# Step 3: Clean contracts (date validation)
# ---------------------------------------------------------------------------

def clean_contracts(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    stats = {}
    df = df.copy()

    signed_dt   = _parse_dt_col(df, "date_signed")
    period_s_dt = _parse_dt_col(df, "period_start")
    period_e_dt = _parse_dt_col(df, "period_end")

    # Negative contract period
    both = period_s_dt.notna() & period_e_dt.notna()
    neg = both & (period_e_dt < period_s_dt)
    df["flag_negative_period"] = neg
    stats["contract_negative_period"] = int(neg.sum())

    # Implausible date
    imp = (
        _flag_implausible(signed_dt)
        | _flag_implausible(period_s_dt)
        | _flag_implausible(period_e_dt)
    )
    df["flag_implausible_date"] = imp
    stats["contract_implausible_date"] = int(imp.sum())

    log.info("Contracts: %d total", len(df))
    log.info("  %-35s %d", "Negative period:", stats["contract_negative_period"])
    log.info("  %-35s %d", "Implausible date:", stats["contract_implausible_date"])

    return df, stats


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(bronze_dir: Path, silver_dir: Path, verbose: bool = False) -> dict:
    if verbose:
        log.setLevel(logging.DEBUG)

    log.info("=== Phase 3 — Step 1: Data Cleaning (deduplicate.py) ===")
    log.info("Bronze dir: %s", bronze_dir)
    log.info("Silver dir: %s", silver_dir)

    all_stats = {}

    # ---- Tenders -----------------------------------------------------------
    log.info("--- Tenders ---")
    tenders = _load(bronze_dir, "tenders")
    tenders_clean, stats = clean_tenders(tenders)
    all_stats.update(stats)
    _write(tenders_clean, silver_dir, "tenders_clean")

    # ---- Releases ----------------------------------------------------------
    log.info("--- Releases ---")
    releases = _load(bronze_dir, "releases")
    releases_clean, stats = clean_releases(releases)
    all_stats.update(stats)
    _write(releases_clean, silver_dir, "releases_clean")

    # ---- Contracts ---------------------------------------------------------
    log.info("--- Contracts ---")
    contracts = _load(bronze_dir, "contracts")
    contracts_clean, stats = clean_contracts(contracts)
    all_stats.update(stats)
    _write(contracts_clean, silver_dir, "contracts_clean")

    # ---- Pass-through tables (awards, tenderers, parties) ------------------
    # These tables have no cleaning at this step; they pass through unchanged
    # to avoid downstream scripts having to switch between bronze/silver dirs.
    for name in ("awards", "tenderers", "parties"):
        log.info("--- %s (pass-through) ---", name)
        df = _load(bronze_dir, name)
        _write(df, silver_dir, f"{name}_clean")

    log.info("")
    log.info("=== Cleaning complete ===")
    log.info("All stats (for docs/data_issues.md):")
    for k, v in all_stats.items():
        log.info("  %-40s %d", k, v)

    return all_stats


def main():
    parser = argparse.ArgumentParser(
        description="Phase 3 Step 1 — Clean Bronze → Silver (dedup + date flags)"
    )
    parser.add_argument("--bronze", type=Path, default=DEFAULT_BRONZE,
                        help="Bronze Parquet dir (default: data/interim/)")
    parser.add_argument("--silver", type=Path, default=DEFAULT_SILVER,
                        help="Silver output dir  (default: data/processed/)")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()
    run(args.bronze, args.silver, verbose=args.verbose)


if __name__ == "__main__":
    main()
