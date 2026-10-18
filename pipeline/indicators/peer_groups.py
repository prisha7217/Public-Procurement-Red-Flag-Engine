"""
peer_groups.py
--------------
Phase 4 — Gold Layer, Step 1: Peer Group Assignment

Assigns every tender a peer_group_id based on:
    procurement_method × cpv_2digit × value_band × year

When a resulting group has fewer than MIN_GROUP_SIZE members, a three-level
fallback collapses the grouping progressively until the group is large enough
or the coarsest level is reached.

Fallback hierarchy
------------------
  Level 0 (primary):   method × cpv_2digit × value_band × year
  Level 1:             method × cpv_1digit × value_band × year
  Level 2:             method × value_band × year
  Level 3 (coarsest):  method × year

Outputs
-------
  data/gold/tenders_gold.parquet
    All columns from tenders_clean.parquet PLUS:
      value_band          : str   (Micro / Small / Medium / Large / Major)
      cpv_2digit          : str   (first 2 chars of CPV code, e.g. "45")
      cpv_1digit          : str   (first char of CPV code, e.g. "4")
      year                : int
      peer_group_id       : str   (human-readable, e.g. "limited|45|Medium|2023")
      peer_group_level    : int   (0–3 — which fallback level was used)
      peer_group_n        : int   (size of the assigned peer group)

Usage
-----
    python pipeline/indicators/peer_groups.py [--silver data/processed] [--gold data/gold]
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[2]
DEFAULT_SILVER = ROOT / "data" / "processed"
DEFAULT_GOLD   = ROOT / "data" / "gold"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("peer_groups")

# ── Peer group parameters ────────────────────────────────────────────────────

MIN_GROUP_SIZE = 10   # minimum N to use a peer group at a given level
                      # (lowered from 30 for 3,000-record sample; revisit with full dataset)

# Value band edges in EUR (exclusive upper bound)
VALUE_BANDS: list[tuple[str, float, float]] = [
    ("Micro",  0,        10_000),
    ("Small",  10_000,   50_000),
    ("Medium", 50_000,  250_000),
    ("Large",  250_000, 1_000_000),
    ("Major",  1_000_000, float("inf")),
]


# ── Helper functions ─────────────────────────────────────────────────────────

def assign_value_band(eur: float | None) -> str:
    """Return the value band label for a EUR amount."""
    if eur is None or pd.isna(eur) or eur < 0:
        return "Unknown"
    for label, lo, hi in VALUE_BANDS:
        if lo <= eur < hi:
            return label
    return "Major"


def cpv_2digit(cpv: str | None) -> str:
    """Return the first 2 digits of a CPV code (e.g. '45670000-3' → '45')."""
    if not cpv or pd.isna(cpv):
        return "XX"
    digits = str(cpv).replace("-", "").replace(" ", "")
    return digits[:2] if len(digits) >= 2 else "XX"


def cpv_1digit(cpv: str | None) -> str:
    """Return the first digit of a CPV code (broad sector)."""
    if not cpv or pd.isna(cpv):
        return "X"
    digits = str(cpv).replace("-", "").replace(" ", "")
    return digits[:1] if digits else "X"


def assign_peer_groups(df: pd.DataFrame, min_size: int = MIN_GROUP_SIZE) -> pd.DataFrame:
    """
    Given a tenders DataFrame with columns:
        procurement_method, cpv_id, value_amount_eur, release_date

    Returns the same DataFrame extended with:
        value_band, cpv_2digit, cpv_1digit, year,
        peer_group_id, peer_group_level, peer_group_n

    The fallback hierarchy tries four progressively coarser groupings.
    """
    df = df.copy()

    # ── Derived columns ──────────────────────────────────────────────────────
    df["value_band"]  = df["value_amount_eur"].apply(assign_value_band)
    df["cpv_2digit"]  = df["cpv_id"].apply(cpv_2digit)
    df["cpv_1digit"]  = df["cpv_id"].apply(cpv_1digit)
    df["year"]        = pd.to_datetime(df["release_date"], errors="coerce").dt.year.fillna(0).astype(int)
    df["method_norm"] = df["procurement_method"].fillna("unknown").str.lower().str.strip()

    # ── Build group-size lookup for each fallback level ──────────────────────
    levels = [
        ["method_norm", "cpv_2digit", "value_band", "year"],   # Level 0
        ["method_norm", "cpv_1digit", "value_band", "year"],   # Level 1
        ["method_norm", "value_band", "year"],                  # Level 2
        ["method_norm", "year"],                                # Level 3
    ]

    # Pre-compute group sizes for all levels
    size_maps: list[pd.Series] = []
    for cols in levels:
        sizes = df.groupby(cols, dropna=False)["ocid"].transform("count")
        size_maps.append(sizes)

    # ── Assign each row to the finest level that meets MIN_GROUP_SIZE ────────
    peer_group_ids    = []
    peer_group_levels = []
    peer_group_ns     = []

    for idx, row in df.iterrows():
        assigned = False
        for lvl, (cols, sizes) in enumerate(zip(levels, size_maps)):
            n = sizes.loc[idx]
            if n >= min_size or lvl == len(levels) - 1:
                # Build a human-readable group ID
                parts = [str(row[c]) for c in cols]
                gid = "|".join(parts)
                peer_group_ids.append(gid)
                peer_group_levels.append(lvl)
                peer_group_ns.append(int(n))
                assigned = True
                break
        if not assigned:
            peer_group_ids.append("ungrouped")
            peer_group_levels.append(-1)
            peer_group_ns.append(0)

    df["peer_group_id"]    = peer_group_ids
    df["peer_group_level"] = peer_group_levels
    df["peer_group_n"]     = peer_group_ns

    # ── Clean up temp column ─────────────────────────────────────────────────
    df = df.drop(columns=["method_norm"])

    return df


# ── Main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 4 Step 1: Peer Group Assignment")
    parser.add_argument("--silver", type=Path, default=DEFAULT_SILVER)
    parser.add_argument("--gold",   type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--min-group-size", type=int, default=MIN_GROUP_SIZE)
    args = parser.parse_args()

    args.gold.mkdir(parents=True, exist_ok=True)

    log.info("=== Phase 4 — Step 1: Peer Group Assignment ===")
    log.info("Silver dir : %s", args.silver)
    log.info("Gold dir   : %s", args.gold)
    log.info("Min group N: %d", args.min_group_size)

    tenders = pd.read_parquet(args.silver / "tenders_clean.parquet")
    log.info("Loaded tenders_clean.parquet (%d rows)", len(tenders))

    tenders_gold = assign_peer_groups(tenders, min_size=args.min_group_size)

    # ── Summary statistics ───────────────────────────────────────────────────
    log.info("")
    log.info("=== Peer group summary ===")
    level_counts = tenders_gold["peer_group_level"].value_counts().sort_index()
    level_labels = {
        0: "method×cpv2×band×year",
        1: "method×cpv1×band×year",
        2: "method×band×year",
        3: "method×year",
        -1: "ungrouped",
    }
    for lvl, count in level_counts.items():
        label = level_labels.get(lvl, str(lvl))
        log.info("  Level %s (%s): %d tenders", lvl, label, count)

    log.info("")
    log.info("  Unique peer groups      : %d", tenders_gold["peer_group_id"].nunique())
    log.info("  Median peer group size  : %.0f", tenders_gold["peer_group_n"].median())
    log.info("  Groups with N < %d       : %d",
             args.min_group_size,
             (tenders_gold["peer_group_n"] < args.min_group_size).sum())

    log.info("")
    log.info("  Value band distribution:")
    for band, cnt in tenders_gold["value_band"].value_counts().items():
        log.info("    %-10s %d", band, cnt)

    # ── Fallback Frequency Audit ─────────────────────────────────────────────────────────
    # Report what fraction of tenders end up at each fallback level.
    # If Level 0 (finest granularity) covers < 50% of the dataset, the peer-group
    # taxonomy may be too fine for the available data and normalization will be
    # less meaningful at finer levels.
    log.info("")
    log.info("=== Peer-Group Fallback Frequency Audit ===")
    total_n = len(tenders_gold)
    level_labels_audit = {
        0:  "Level 0 — method × cpv2 × band × year  (finest)",
        1:  "Level 1 — method × cpv1 × band × year",
        2:  "Level 2 — method × band × year",
        3:  "Level 3 — method × year             (coarsest)",
        -1: "Ungrouped (fallback exhausted)",
    }
    level_counts_audit = tenders_gold["peer_group_level"].value_counts().sort_index()
    for lvl in sorted(level_labels_audit):
        cnt = level_counts_audit.get(lvl, 0)
        pct = 100 * cnt / total_n if total_n else 0
        flag = "  ⚠️  <‣50%" if (lvl == 0 and pct < 50) else ""
        log.info("  %s: %d tenders (%.1f%%)%s",
                 level_labels_audit[lvl], cnt, pct, flag)

    lvl0_pct = 100 * level_counts_audit.get(0, 0) / total_n if total_n else 0
    if lvl0_pct < 50:
        log.warning(
            "Fallback audit: only %.1f%% of tenders resolved at Level 0 (finest). "
            "Consider relaxing MIN_GROUP_SIZE or expanding the dataset before relying "
            "on fine-grained CPV peer normalization.",
            lvl0_pct,
        )
    else:
        log.info("  Fallback audit: %.1f%% at finest level — peer taxonomy is well-supported.",
                 lvl0_pct)

    out = args.gold / "tenders_gold.parquet"
    tenders_gold.to_parquet(out, index=False)
    log.info("")
    log.info("Wrote tenders_gold.parquet (%d rows, %d cols)", len(tenders_gold), len(tenders_gold.columns))


if __name__ == "__main__":
    main()
