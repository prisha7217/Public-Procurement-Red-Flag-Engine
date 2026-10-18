"""
features.py
-----------
Phase 5 — ML Layer, Step 1: Feature Matrix Construction

Reads:
  data/gold/scores.parquet       (produced by composite_score.py)

Builds a clean ML feature matrix per tender ocid:

  -- Raw indicator signals (bool→int, nullable float) --
  feat_single_bidder      int     0/1
  feat_non_open           int     0/1
  feat_short_window       int     0/1
  feat_award_overrun      int     0/1
  feat_repeat_winner      int     0/1
  feat_window_days        float   log1p-transformed; NaN → −1 sentinel
  feat_supplier_hhi       float   HHI/10000 (0–1); NaN → median

  -- Peer-normalised scores --
  feat_score_single_bidder  float   0–1; NaN → 0.5
  feat_score_non_open       float   0–1
  feat_score_short_window   float   0–1
  feat_score_window_days    float   0–1; NaN → 0.5
  feat_score_award_overrun  float   0–1
  feat_score_supplier_hhi   float   0–1; NaN → 0.5
  feat_score_repeat_winner  float   0–1

  -- Buyer-level aggregate features (computed within the sample) --
  feat_buyer_n_tenders      int     total tenders this buyer appears in
  feat_buyer_repeat_frac    float   fraction of buyer's tenders with repeat winner
  feat_buyer_single_frac    float   fraction of buyer's tenders that are single-bidder
  feat_buyer_noopen_frac    float   fraction of buyer's tenders that are non-open

  -- Contract-level meta features --
  feat_log_value            float   log1p(value_amount_eur)
  feat_peer_group_n         int     size of assigned peer group (depth of comparison)
  feat_peer_group_level     int     fallback level (0=finest, 3=coarsest, −1=ungrouped)

Writes:
  data/gold/features.parquet
    columns: ocid + all feat_* columns (no metadata columns)

Usage
-----
    python pipeline/models/features.py
"""

from __future__ import annotations

import argparse
import logging
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT        = Path(__file__).parents[2]
DEFAULT_GOLD = ROOT / "data" / "gold"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("features")


# ── Feature engineering helpers ───────────────────────────────────────────────

def build_raw_indicator_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert raw indicator columns to clean numeric features.
    Booleans → 0/1 int.
    Nullable floats → imputed.
    """
    out = pd.DataFrame(index=df.index)

    # Boolean indicators → int
    for col in ["ind_single_bidder", "ind_non_open", "ind_short_window",
                "ind_award_overrun", "ind_repeat_winner"]:
        feat = col.replace("ind_", "feat_")
        out[feat] = df[col].astype(int)

    # Window days: NaN (direct awards have no window) → sentinel −1
    # Apply log1p to valid values so distribution is less right-skewed
    window = df["ind_window_days"].astype(float)
    out["feat_window_days"] = np.where(
        window.isna(),
        -1.0,
        np.log1p(window.clip(lower=0)),
    )

    # Supplier HHI: scale to 0–1; NaN → median of observed values
    hhi_raw = df["ind_supplier_hhi"].astype(float) / 10_000.0
    hhi_median = hhi_raw.median()
    out["feat_supplier_hhi"] = hhi_raw.fillna(hhi_median)

    return out


def build_score_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Peer-normalised score columns, with NaN imputed to neutral 0.5.
    """
    out = pd.DataFrame(index=df.index)
    score_cols = [c for c in df.columns if c.startswith("score_")]
    for col in score_cols:
        feat = col.replace("score_", "feat_score_")
        out[feat] = df[col].fillna(0.5).astype(float)
    return out


def build_buyer_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute per-buyer aggregate features, then broadcast back to tender rows.
    This captures the systemic profile of the contracting authority.
    """
    buyer_agg = df.groupby("buyer_id").agg(
        buyer_n_tenders     = ("ocid",               "count"),
        buyer_repeat_frac   = ("ind_repeat_winner",  "mean"),
        buyer_single_frac   = ("ind_single_bidder",  "mean"),
        buyer_noopen_frac   = ("ind_non_open",        "mean"),
    ).reset_index()

    merged = df[["ocid", "buyer_id"]].merge(buyer_agg, on="buyer_id", how="left")
    out = merged[["buyer_n_tenders", "buyer_repeat_frac",
                  "buyer_single_frac", "buyer_noopen_frac"]].copy()
    out.columns = ["feat_buyer_n_tenders", "feat_buyer_repeat_frac",
                   "feat_buyer_single_frac", "feat_buyer_noopen_frac"]
    out.index = df.index
    return out


def build_meta_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Contract-level meta features: log-value, peer group depth.
    """
    out = pd.DataFrame(index=df.index)
    out["feat_log_value"]        = np.log1p(df["value_amount_eur"].clip(lower=0))
    out["feat_peer_group_n"]     = df["peer_group_n"].astype(int)
    out["feat_peer_group_level"] = df["peer_group_level"].astype(int)
    return out


def build_feature_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """
    Full feature matrix assembly. Returns a DataFrame with columns:
      ocid + all feat_* columns
    """
    parts = [
        df[["ocid"]].reset_index(drop=True),
        build_raw_indicator_features(df.reset_index(drop=True)),
        build_score_features(df.reset_index(drop=True)),
        build_buyer_features(df.reset_index(drop=True)),
        build_meta_features(df.reset_index(drop=True)),
    ]
    features = pd.concat(parts, axis=1)

    # Sanity: no inf values
    feat_cols = [c for c in features.columns if c != "ocid"]
    inf_mask = np.isinf(features[feat_cols].values).any(axis=1)
    if inf_mask.any():
        log.warning("Found %d rows with inf values — replacing with NaN then 0",
                    inf_mask.sum())
        features[feat_cols] = features[feat_cols].replace([np.inf, -np.inf], np.nan)
        features[feat_cols] = features[feat_cols].fillna(0.0)

    return features


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 5 Step 1: Feature Matrix")
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    args = parser.parse_args()

    log.info("=== Phase 5 — Step 1: Feature Matrix Construction ===")
    log.info("Gold dir: %s", args.gold)

    scores_path = args.gold / "scores.parquet"
    if not scores_path.exists():
        log.error("scores.parquet not found — run Phase 4 first")
        raise SystemExit(1)

    df = pd.read_parquet(scores_path)
    log.info("Loaded scores.parquet (%d rows, %d cols)", len(df), len(df.columns))

    features = build_feature_matrix(df)
    feat_cols = [c for c in features.columns if c != "ocid"]

    log.info("")
    log.info("=== Feature summary ===")
    log.info("  Total features built: %d", len(feat_cols))
    log.info("")
    for col in feat_cols:
        s = features[col]
        log.info("  %-35s  mean=%6.3f  std=%5.3f  null=%d",
                 col, s.mean(), s.std(), s.isna().sum())

    out_path = args.gold / "features.parquet"
    features.to_parquet(out_path, index=False)
    log.info("")
    log.info("Wrote features.parquet (%d rows, %d feat columns)",
             len(features), len(feat_cols))


if __name__ == "__main__":
    main()
