"""
normalize.py
------------
Phase 4 — Gold Layer, Step 3: Peer-Group Percentile Normalization

Reads:
  data/gold/indicators_raw.parquet

For each numeric or boolean indicator, computes the within-peer-group
percentile rank (0.0 – 1.0). Boolean indicators are ranked as 0 or 1.

Output columns (one per indicator):
  score_single_bidder      float  0.0–1.0
  score_non_open           float
  score_short_window       float
  score_window_days        float  (inverted: shorter = higher score)
  score_award_overrun      float
  score_supplier_hhi       float
  score_repeat_winner      float

Writes:
  data/gold/indicators_normalised.parquet
    All columns from indicators_raw.parquet PLUS the score_* columns above.

Also writes:
  data/gold/peer_group_sizes.parquet
    peer_group_id, peer_group_n — for diagnosing thin groups.

Usage
-----
    python pipeline/indicators/normalize.py
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[2]
DEFAULT_GOLD = ROOT / "data" / "gold"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("normalize")

# Indicator → normalization direction
#   "higher_worse" : higher raw value → higher risk score (most indicators)
#   "lower_worse"  : lower raw value  → higher risk score (window_days: short window = risky)
INDICATOR_DIRECTIONS: dict[str, str] = {
    "ind_single_bidder":  "higher_worse",
    "ind_non_open":       "higher_worse",
    "ind_short_window":   "higher_worse",
    "ind_window_days":    "lower_worse",    # short window = risky → invert
    "ind_award_overrun":  "higher_worse",
    "ind_supplier_hhi":   "higher_worse",
    "ind_repeat_winner":  "higher_worse",
}


def peer_percentile(series: pd.Series, direction: str) -> pd.Series:
    """
    Compute within-group percentile rank (pct=True → 0.0 – 1.0).

    For 'lower_worse', we invert: score = 1 - rank so that a
    short window (low day count) gets a HIGH risk score.

    Groups with a single member get score 0.5 (no comparison possible).
    """
    if series.isna().all():
        return pd.Series(np.nan, index=series.index)

    ranked = series.rank(method="average", pct=True, na_option="keep")

    if direction == "lower_worse":
        ranked = 1.0 - ranked

    return ranked


def normalize_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    For every indicator in INDICATOR_DIRECTIONS, compute the
    within-peer-group percentile and store as score_<name>.
    """
    df = df.copy()

    for ind_col, direction in INDICATOR_DIRECTIONS.items():
        if ind_col not in df.columns:
            log.warning("Column %s not found — skipping", ind_col)
            continue

        score_col = ind_col.replace("ind_", "score_")

        # Rank within each peer_group_id
        df[score_col] = (
            df.groupby("peer_group_id", group_keys=False)[ind_col]
            .transform(lambda s: peer_percentile(s.astype(float), direction))
        )

        # For boolean indicators where all values in a group are identical
        # (e.g. all 1 or all 0), pandas ranks to 1.0 or NaN.
        # Set single-value groups to 0.5 (neutral).
        group_nunique = df.groupby("peer_group_id")[ind_col].transform("nunique")
        df.loc[group_nunique == 1, score_col] = 0.5

    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 4 Step 3: Peer-Group Normalization")
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    args = parser.parse_args()

    log.info("=== Phase 4 — Step 3: Peer-Group Percentile Normalization ===")
    log.info("Gold dir: %s", args.gold)

    raw_path = args.gold / "indicators_raw.parquet"
    if not raw_path.exists():
        log.error("indicators_raw.parquet not found — run compute_indicators.py first")
        raise SystemExit(1)

    df = pd.read_parquet(raw_path)
    log.info("Loaded indicators_raw.parquet (%d rows)", len(df))

    df = normalize_indicators(df)

    score_cols = [c for c in df.columns if c.startswith("score_")]

    # ── Summary ──────────────────────────────────────────────────────────────
    log.info("")
    log.info("=== Normalised score summary ===")
    for col in score_cols:
        s = df[col].dropna()
        if len(s) == 0:
            log.info("  %-30s  no data", col)
        else:
            log.info("  %-30s  mean=%.3f  p90=%.3f  n_nan=%d",
                     col, s.mean(), s.quantile(0.90), df[col].isna().sum())

    # ── Peer group size distribution ─────────────────────────────────────────
    pg_sizes = (
        df.groupby("peer_group_id")["peer_group_n"].first()
        .reset_index()
        .rename(columns={"peer_group_n": "n"})
    )
    log.info("")
    log.info("=== Peer group size distribution ===")
    bins = [0, 5, 10, 20, 50, 100, float("inf")]
    labels = ["1–5", "6–10", "11–20", "21–50", "51–100", ">100"]
    pg_sizes["size_band"] = pd.cut(pg_sizes["n"], bins=bins, labels=labels)
    for band, cnt in pg_sizes["size_band"].value_counts().sort_index().items():
        log.info("  %10s : %d peer groups", band, cnt)
    log.info("  Total unique peer groups: %d", len(pg_sizes))

    # ── Write outputs ─────────────────────────────────────────────────────────
    out = args.gold / "indicators_normalised.parquet"
    df.to_parquet(out, index=False)
    log.info("")
    log.info("Wrote indicators_normalised.parquet (%d rows, %d cols)",
             len(df), len(df.columns))

    pg_out = args.gold / "peer_group_sizes.parquet"
    pg_sizes.to_parquet(pg_out, index=False)
    log.info("Wrote peer_group_sizes.parquet (%d peer groups)", len(pg_sizes))


if __name__ == "__main__":
    main()
