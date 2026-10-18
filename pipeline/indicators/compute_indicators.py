"""
compute_indicators.py
---------------------
Phase 4 — Gold Layer, Step 2: Raw Indicator Calculation

Reads:
  data/gold/tenders_gold.parquet   (produced by peer_groups.py)
  data/processed/awards_clean.parquet
  data/processed/contracts_clean.parquet
  data/processed/entity_audit.parquet

Computes 5 raw (un-normalised) risk indicators per tender:

  ind_single_bidder        bool    True if number_of_tenderers == 1
  ind_non_open             bool    True if procedure is not open/selective
  ind_short_window         bool    True if tender_window_days < SHORT_WINDOW_DAYS threshold
  ind_window_days          float   raw tender_window_days (NaN if unknown)
  ind_award_overrun        bool    True if any award exceeds tender estimate by >10%
  ind_supplier_hhi         float   Herfindahl-Hirschman Index of supplier concentration
                                   for (buyer_id × year) — range 0–10000
  ind_repeat_winner        bool    True if the winning supplier previously won from the
                                   same buyer in the same year

Writes:
  data/gold/indicators_raw.parquet
    one row per tender ocid, containing all Silver columns from tenders_gold
    PLUS the indicator columns above.

Usage
-----
    python pipeline/indicators/compute_indicators.py
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[2]
DEFAULT_SILVER = ROOT / "data" / "processed"
DEFAULT_GOLD   = ROOT / "data" / "gold"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("compute_indicators")

# ── Thresholds ────────────────────────────────────────────────────────────────

# A window shorter than this (calendar days) is flagged as suspiciously short.
# ProZorro open tenders are legally required to have ≥ 30 days for most procedures.
# We use 15 as a conservative flag to catch only genuine outliers.
SHORT_WINDOW_DAYS = 15

# Award overrun threshold above the tender estimate
AWARD_OVERRUN_THRESHOLD = 0.10   # 10%


# ── Indicator helpers ─────────────────────────────────────────────────────────

def compute_single_bidder(tenders: pd.DataFrame) -> pd.Series:
    """
    Returns a boolean Series: True if number_of_tenderers == 1.
    NaN (missing bidder count) is treated as unknown → False.
    """
    col = tenders["number_of_tenderers"]
    return (col.fillna(0) == 1).astype(bool)


def compute_non_open(tenders: pd.DataFrame) -> pd.Series:
    """
    Returns True if the procedure type is NOT 'open' or 'selective'.
    'limited' (direct award / restricted) is the main non-open type in ProZorro.
    """
    open_types = {"open", "selective"}
    return (~tenders["procurement_method"].str.lower().isin(open_types)).astype(bool)


def compute_short_window(tenders: pd.DataFrame,
                         threshold: int = SHORT_WINDOW_DAYS) -> pd.Series:
    """
    True if tender_window_days < threshold AND window is valid (not flagged as negative/implausible).
    """
    valid = (
        ~tenders["flag_negative_window"] &
        ~tenders["flag_implausible_date"] &
        tenders["tender_window_days"].notna()
    )
    return (valid & (tenders["tender_window_days"] < threshold)).astype(bool)


def compute_award_overrun(tenders: pd.DataFrame,
                          awards: pd.DataFrame,
                          threshold: float = AWARD_OVERRUN_THRESHOLD) -> pd.Series:
    """
    True if any award for this ocid has flag_award_exceeds_estimate == True
    (defined in flag_values.py as award > tender estimate × 1.05).
    Returns a Series indexed on tenders.index, aligned by ocid.
    """
    # Aggregate per ocid: True if any award for that ocid exceeded estimate
    overrun = (
        awards.groupby("ocid")["flag_award_exceeds_estimate"]
        .any()
        .reset_index()
        .rename(columns={"flag_award_exceeds_estimate": "ind_award_overrun"})
    )
    merged = tenders[["ocid"]].merge(overrun, on="ocid", how="left")
    return merged["ind_award_overrun"].fillna(False).astype(bool).values


MIN_BUYER_TENDERS_FOR_CONCENTRATION: int = 5


def compute_supplier_hhi(tenders: pd.DataFrame,
                          awards: pd.DataFrame,
                          min_buyer_tenders: int = MIN_BUYER_TENDERS_FOR_CONCENTRATION) -> pd.Series:
    """
    Herfindahl-Hirschman Index of supplier concentration per (buyer_id × year).

    HHI = Σ s_i² where s_i is supplier i's share of awarded contract count.
    Range: 0 (perfect competition) to 10,000 (monopoly).

    Small Sample Guardrail:
    HHI is mathematically degenerate (HHI = 10,000) for buyers with only 1 award.
    To prevent false monopoly classification of small entities, HHI is only computed
    for buyers with at least `min_buyer_tenders` contracts (default: 5).
    Buyers with fewer awards receive NaN.

    Each tender gets the HHI of its (buyer_id × year) group.
    Tenders with no awards, unknown buyer, or insufficient history get NaN.
    """
    # Join buyer and year onto awards via tenders
    buyer_year = tenders[["ocid", "buyer_id", "year"]].copy()
    awards_with_buyer = awards.merge(buyer_year, on="ocid", how="left")
    awards_with_buyer = awards_with_buyer.dropna(subset=["buyer_id", "supplier_ids"])

    # Enforce minimum sample size filter
    buyer_counts = awards_with_buyer.groupby("buyer_id")["ocid"].nunique()
    valid_buyers = buyer_counts[buyer_counts >= min_buyer_tenders].index
    awards_valid = awards_with_buyer[awards_with_buyer["buyer_id"].isin(valid_buyers)]

    if awards_valid.empty:
        return pd.Series([np.nan] * len(tenders), index=tenders.index).values

    # Count contracts per (buyer × year × supplier)
    award_counts = (
        awards_valid
        .groupby(["buyer_id", "year", "supplier_ids"])
        .size()
        .reset_index(name="n_contracts")
    )

    # Compute HHI per (buyer × year)
    hhi_rows = []
    for (buyer, year), grp in award_counts.groupby(["buyer_id", "year"]):
        total = grp["n_contracts"].sum()
        shares = grp["n_contracts"] / total
        hhi = (shares ** 2).sum() * 10_000
        hhi_rows.append({"buyer_id": buyer, "year": year, "ind_supplier_hhi": hhi})

    if not hhi_rows:
        return pd.Series([np.nan] * len(tenders), index=tenders.index).values

    hhi_df = pd.DataFrame(hhi_rows)
    merged = tenders[["ocid", "buyer_id", "year"]].merge(hhi_df, on=["buyer_id", "year"], how="left")
    return merged["ind_supplier_hhi"].values


def compute_repeat_winner(tenders: pd.DataFrame,
                          awards: pd.DataFrame,
                          min_buyer_tenders: int = MIN_BUYER_TENDERS_FOR_CONCENTRATION) -> pd.Series:
    """
    True if the winning supplier for this tender has won at least one other
    contract from the SAME buyer in the SAME year (i.e. a repeat winner).

    Small Sample Guardrail:
    Repeat-winner status is only evaluated for buyers with at least `min_buyer_tenders`
    contracts (default: 5). Authorities below this threshold lack sufficient history
    to distinguish systemic favoritism from small-sample coincidence and default to False.

    Step:
      1. Join buyer/year from tenders onto awards.
      2. Filter to buyers with >= min_buyer_tenders.
      3. Count wins per (buyer × year × supplier).
      4. A supplier with count > 1 is a repeat winner.
      5. Map back to each tender via its ocid's award.
    """
    buyer_year = tenders[["ocid", "buyer_id", "year"]].copy()
    awards_with_buyer = awards.merge(buyer_year, on="ocid", how="left")
    awards_with_buyer = awards_with_buyer.dropna(subset=["buyer_id", "supplier_ids"])

    # Enforce minimum sample size filter
    buyer_counts = awards_with_buyer.groupby("buyer_id")["ocid"].nunique()
    valid_buyers = buyer_counts[buyer_counts >= min_buyer_tenders].index
    awards_valid = awards_with_buyer[awards_with_buyer["buyer_id"].isin(valid_buyers)]

    if awards_valid.empty:
        return pd.Series(False, index=tenders.index).values

    win_counts = (
        awards_valid
        .groupby(["buyer_id", "year", "supplier_ids"])
        .size()
        .reset_index(name="win_count")
    )
    win_counts["is_repeat"] = win_counts["win_count"] > 1

    # Which awards involve a repeat winner?
    awards_flagged = awards_with_buyer.merge(
        win_counts[["buyer_id", "year", "supplier_ids", "is_repeat"]],
        on=["buyer_id", "year", "supplier_ids"],
        how="left",
    )
    # Tender is repeat_winner if any of its awards has a repeat winner supplier
    tender_flag = (
        awards_flagged.groupby("ocid")["is_repeat"]
        .any()
        .reset_index()
        .rename(columns={"is_repeat": "ind_repeat_winner"})
    )
    merged = tenders[["ocid"]].merge(tender_flag, on="ocid", how="left")
    return merged["ind_repeat_winner"].fillna(False).astype(bool).values


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 4 Step 2: Raw Indicator Calculation")
    parser.add_argument("--silver", type=Path, default=DEFAULT_SILVER)
    parser.add_argument("--gold",   type=Path, default=DEFAULT_GOLD)
    args = parser.parse_args()

    log.info("=== Phase 4 — Step 2: Raw Indicator Calculation ===")
    log.info("Silver dir : %s", args.silver)
    log.info("Gold dir   : %s", args.gold)

    tenders_gold_path = args.gold / "tenders_gold.parquet"
    if not tenders_gold_path.exists():
        log.error("tenders_gold.parquet not found — run peer_groups.py first")
        raise SystemExit(1)

    tenders = pd.read_parquet(tenders_gold_path)
    awards  = pd.read_parquet(args.silver / "awards_clean.parquet")

    log.info("Loaded tenders_gold.parquet  (%d rows)", len(tenders))
    log.info("Loaded awards_clean.parquet  (%d rows)", len(awards))

    # ── Compute indicators ───────────────────────────────────────────────────
    log.info("")
    log.info("Computing indicators …")

    tenders["ind_single_bidder"] = compute_single_bidder(tenders)
    tenders["ind_non_open"]      = compute_non_open(tenders)
    tenders["ind_short_window"]  = compute_short_window(tenders)
    tenders["ind_window_days"]   = tenders["tender_window_days"]
    tenders["ind_award_overrun"] = compute_award_overrun(tenders, awards)
    tenders["ind_supplier_hhi"]  = compute_supplier_hhi(tenders, awards)
    tenders["ind_repeat_winner"] = compute_repeat_winner(tenders, awards)

    # ── Summary ──────────────────────────────────────────────────────────────
    indicator_cols = [c for c in tenders.columns if c.startswith("ind_")]
    log.info("")
    log.info("=== Indicator summary ===")
    for col in indicator_cols:
        s = tenders[col]
        if s.dtype == bool:
            log.info("  %-28s  flagged=%d (%.1f%%)",
                     col, s.sum(), 100 * s.mean())
        else:
            log.info("  %-28s  mean=%.1f  median=%.1f  max=%.1f",
                     col, s.mean(), s.median(), s.max() if s.notna().any() else float("nan"))

    out = args.gold / "indicators_raw.parquet"
    tenders.to_parquet(out, index=False)
    log.info("")
    log.info("Wrote indicators_raw.parquet (%d rows, %d cols)", len(tenders), len(tenders.columns))


if __name__ == "__main__":
    main()
